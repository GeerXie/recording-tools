#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
磁盘空间监控 (disk-monitor)

独立的小程序，和"录制数据管理工具"互不依赖：
  - 实时显示录制数据所在硬盘（默认 ~/Data 所在的系统盘）的剩余空间
  - 根据最近 2 分钟的空间变化，估算写入速度和"预计多久写满"
  - 画出最近 30 分钟的剩余空间曲线
  - 空间低于阈值、或按当前速度很快会写满时：桌面通知 + 提示音 + 窗口变色
  - 顺带显示内存(RAM)占用，以及已插入移动硬盘的剩余空间

只读取空间信息，不会删除或移动任何文件。
依赖：Python3 + PyQt5；提醒使用 Ubuntu 自带的 notify-send / paplay。
"""

import collections
import json
import math
import os
import re
import signal
import sys
import threading
import time

from PyQt5 import QtCore, QtGui, QtNetwork, QtWidgets

APP_NAME = "disk-monitor"
APP_TITLE = "磁盘空间监控"
HOME = os.path.expanduser("~")
CONFIG_DIR = os.path.join(HOME, ".config", APP_NAME)
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")
AUTOSTART_FILE = os.path.join(HOME, ".config", "autostart", APP_NAME + ".desktop")
SCRIPT_PATH = os.path.abspath(__file__)

SAMPLE_MS = 2000             # 采样间隔（毫秒）
HISTORY_SECONDS = 30 * 60    # 曲线显示最近 30 分钟
RATE_WINDOW = 120            # 用最近 2 分钟的变化估算写入速度
MIN_RATE_SPAN = 20           # 至少积累 20 秒数据才开始估算
WRITING_BPS = 1024 ** 2      # 低于 1 MB/s 视为"没有在写入"
LEVEL_DROP_DELAY = 60        # 级别降低需持续 60 秒才算解除，避免在阈值附近反复提醒
EXT_POLL_SECONDS = 10        # 移动硬盘信息刷新间隔
GIB = 1024 ** 3

ICON_CANDIDATES = [
    os.path.join(HOME, ".local", "share", "recording-tools", "icons", "disk-monitor.png"),  # 录制工具合集自带
    "/usr/share/icons/Yaru/256x256/apps/org.gnome.baobab.png",
    "/usr/share/icons/Yaru/256x256/devices/drive-harddisk.png",
]
SOUND_WARN = "/usr/share/sounds/freedesktop/stereo/dialog-warning.oga"
SOUND_CRIT = "/usr/share/sounds/freedesktop/stereo/alarm-clock-elapsed.oga"

OK, WARN, CRIT = 0, 1, 2
FG = {OK: "#2e7d32", WARN: "#e65100", CRIT: "#c62828"}
BG = {OK: "#e8f5e9", WARN: "#fff3e0", CRIT: "#ffebee"}


# ---------------- 配置 ----------------
def default_watch_path():
    p = os.path.join(HOME, "Data")
    return p if os.path.isdir(p) else HOME


DEFAULTS = {
    "watch_path": default_watch_path(),
    "warn_gb": 50,         # 剩余少于此值 → 警告
    "crit_gb": 20,         # 剩余少于此值 → 紧急
    "warn_minutes": 60,    # 按当前速度预计这么多分钟内写满 → 警告
    "crit_minutes": 20,    # 按当前速度预计这么多分钟内写满 → 紧急
    "repeat_minutes": 3,   # 紧急状态且仍在写入时，每隔几分钟重复提醒
    "sound": True,
    "on_top": False,
}


def load_config():
    cfg = dict(DEFAULTS)
    try:
        with open(CONFIG_FILE, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            cfg.update({k: v for k, v in data.items() if k in DEFAULTS})
    except (OSError, ValueError):
        pass
    return cfg


def save_config(cfg):
    # 磁盘写满时保存可能失败，忽略即可，不影响监控
    try:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        tmp = CONFIG_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        os.replace(tmp, CONFIG_FILE)
    except OSError:
        pass


def autostart_enabled():
    return os.path.exists(AUTOSTART_FILE)


def set_autostart(enabled):
    try:
        if enabled:
            os.makedirs(os.path.dirname(AUTOSTART_FILE), exist_ok=True)
            with open(AUTOSTART_FILE, "w", encoding="utf-8") as f:
                f.write(
                    "[Desktop Entry]\n"
                    "Type=Application\n"
                    f"Name={APP_TITLE}\n"
                    f'Exec=python3 "{SCRIPT_PATH}"\n'
                    f"Icon={app_icon_path() or 'drive-harddisk'}\n"
                    "X-GNOME-Autostart-enabled=true\n"
                )
        elif os.path.exists(AUTOSTART_FILE):
            os.remove(AUTOSTART_FILE)
    except OSError:
        pass


def app_icon_path():
    for p in ICON_CANDIDATES:
        if os.path.exists(p):
            return p
    return None


# ---------------- 读取空间 / 内存 ----------------
def disk_usage(path):
    """返回 (总容量, 已用, 可用) 字节，口径与 df 一致（可用不含 root 保留空间）。"""
    st = os.statvfs(path)
    total = st.f_blocks * st.f_frsize
    used = (st.f_blocks - st.f_bfree) * st.f_frsize
    avail = st.f_bavail * st.f_frsize
    return total, used, avail


def mount_point(path):
    path = os.path.realpath(path)
    while not os.path.ismount(path):
        path = os.path.dirname(path)
    return path


def memory_info():
    """返回 (总内存, 已用内存) 字节；已用 = 总量 - 可用。"""
    info = {}
    try:
        with open("/proc/meminfo", encoding="ascii") as f:
            for line in f:
                key, val = line.split(":", 1)
                info[key] = int(val.split()[0]) * 1024
    except (OSError, ValueError):
        return None
    total, avail = info.get("MemTotal"), info.get("MemAvailable")
    if not total or avail is None:
        return None
    return total, total - avail


def _unescape_mount(s):
    return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), s)


def removable_mounts():
    """已挂载的 USB 移动硬盘: [(挂载点, 设备路径)]"""
    user = os.environ.get("USER") or os.path.basename(HOME)
    prefix = f"/media/{user}/"
    result, seen = [], set()
    try:
        with open("/proc/mounts", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
    except OSError:
        return result
    for line in lines:
        parts = line.split()
        if len(parts) < 2 or not parts[0].startswith("/dev/"):
            continue
        dev, mnt = parts[0], _unescape_mount(parts[1])
        if not mnt.startswith(prefix) or mnt in seen:
            continue
        name = os.path.basename(os.path.realpath(dev))
        if "/usb" not in os.path.realpath(f"/sys/class/block/{name}"):
            continue
        seen.add(mnt)
        result.append((mnt, os.path.realpath(dev)))
    return result


def device_label(dev):
    d = "/dev/disk/by-label"
    try:
        for lbl in os.listdir(d):
            if os.path.realpath(os.path.join(d, lbl)) == dev:
                return lbl.encode("latin-1", "ignore").decode("unicode_escape", "ignore")
    except OSError:
        pass
    return None


class ExternalDrivePoller(threading.Thread):
    """在后台线程读取移动硬盘信息：USB 设备异常时 statvfs 可能卡住，不能让它拖住界面。"""

    def __init__(self):
        super().__init__(daemon=True)
        self._lock = threading.Lock()
        self._latest = []

    def run(self):
        while True:
            items = []
            for mnt, dev in removable_mounts():
                try:
                    total, _used, avail = disk_usage(mnt)
                except OSError:
                    continue
                items.append((device_label(dev), total, avail))
            with self._lock:
                self._latest = items
            time.sleep(EXT_POLL_SECONDS)

    def get(self):
        with self._lock:
            return list(self._latest)


# ---------------- 格式化 ----------------
def human(n):
    """格式化容量，向下取整：剩余空间宁可少报，不能多报。"""
    gb = n / GIB

    def floor(v, d):
        return math.floor(v * 10 ** d) / 10 ** d

    if gb >= 1000:
        return f"{floor(gb / 1024, 2):.2f} TB"
    if gb >= 100:
        return f"{floor(gb, 0):.0f} GB"
    if gb >= 10:
        return f"{floor(gb, 1):.1f} GB"
    return f"{floor(gb, 2):.2f} GB"


def fmt_minutes(m):
    m = int(round(m))
    if m < 1:
        return "不到 1 分钟"
    if m < 90:
        return f"约 {m} 分钟"
    h, mm = divmod(m, 60)
    if h >= 48:
        return f"约 {h // 24} 天"
    return f"约 {h} 小时 {mm} 分钟" if mm else f"约 {h} 小时"


def short_path(p):
    return "~" + p[len(HOME):] if p == HOME or p.startswith(HOME + "/") else p


# ---------------- 曲线 ----------------
class TrendChart(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(150)
        self.points = []          # [(距现在的秒数, 剩余 GB)]
        self.warn_gb = 50
        self.crit_gb = 20
        self.color = QtGui.QColor(FG[OK])

    def set_data(self, points, warn_gb, crit_gb, color):
        self.points, self.warn_gb, self.crit_gb = points, warn_gb, crit_gb
        self.color = QtGui.QColor(color)
        self.update()

    def paintEvent(self, _event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        fm = p.fontMetrics()
        r = QtCore.QRectF(self.rect()).adjusted(fm.horizontalAdvance("0000 GB") + 6, 8, -8,
                                                -(fm.height() + 4))
        text = self.palette().color(QtGui.QPalette.WindowText)
        grid = QtGui.QColor(text)
        grid.setAlpha(45)

        vals = [v for _, v in self.points]
        top = max([self.warn_gb * 1.4] + vals) * 1.08
        step = 10 if top <= 100 else 50 if top <= 500 else 100
        top = max(step, (int(top) // step + 1) * step)

        def y(v):
            return r.bottom() - max(0.0, min(v, top)) / top * r.height()

        def x(age):
            return r.right() - min(age, HISTORY_SECONDS) / HISTORY_SECONDS * r.width()

        # 网格与刻度
        p.setPen(QtGui.QPen(grid, 1))
        for v in (0, top / 2, top):
            yy = y(v)
            p.drawLine(QtCore.QPointF(r.left(), yy), QtCore.QPointF(r.right(), yy))
        p.setPen(text)
        for v in (0, top / 2, top):
            p.drawText(QtCore.QRectF(0, y(v) - fm.height() / 2, r.left() - 6, fm.height()),
                       QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter, f"{v:.0f} GB")
        p.drawText(QtCore.QRectF(r.left(), r.bottom() + 2, r.width(), fm.height()),
                   QtCore.Qt.AlignLeft, "30 分钟前")
        p.drawText(QtCore.QRectF(r.left(), r.bottom() + 2, r.width(), fm.height()),
                   QtCore.Qt.AlignRight, "现在")

        # 阈值线
        for val, col, name in ((self.warn_gb, FG[WARN], "警告"), (self.crit_gb, FG[CRIT], "紧急")):
            if val < top:
                pen = QtGui.QPen(QtGui.QColor(col), 1, QtCore.Qt.DashLine)
                p.setPen(pen)
                p.drawLine(QtCore.QPointF(r.left(), y(val)), QtCore.QPointF(r.right(), y(val)))
                p.drawText(QtCore.QPointF(r.left() + 4, y(val) - 3), f"{name} {val} GB")

        # 剩余空间曲线
        if len(self.points) >= 2:
            line = QtGui.QPainterPath()
            line.moveTo(x(self.points[0][0]), y(self.points[0][1]))
            for age, v in self.points[1:]:
                line.lineTo(x(age), y(v))
            area = QtGui.QPainterPath(line)
            area.lineTo(x(self.points[-1][0]), r.bottom())
            area.lineTo(x(self.points[0][0]), r.bottom())
            area.closeSubpath()
            fill = QtGui.QColor(self.color)
            fill.setAlpha(40)
            p.fillPath(area, fill)
            p.setPen(QtGui.QPen(self.color, 2))
            p.drawPath(line)
        p.end()


# ---------------- 设置对话框 ----------------
class SettingsDialog(QtWidgets.QDialog):
    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.setWindowTitle("设置 - " + APP_TITLE)
        self.cfg = dict(cfg)
        form = QtWidgets.QFormLayout()

        self.path_edit = QtWidgets.QLineEdit(cfg["watch_path"])
        browse = QtWidgets.QPushButton("浏览…")
        browse.clicked.connect(self._browse)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.path_edit)
        row.addWidget(browse)
        form.addRow("监控的目录：", row)

        def spin(val, lo, hi, suffix):
            s = QtWidgets.QSpinBox()
            s.setRange(lo, hi)
            s.setValue(int(val))
            s.setSuffix(suffix)
            return s

        self.warn_gb = spin(cfg["warn_gb"], 1, 5000, " GB")
        self.crit_gb = spin(cfg["crit_gb"], 1, 5000, " GB")
        self.warn_min = spin(cfg["warn_minutes"], 1, 1440, " 分钟")
        self.crit_min = spin(cfg["crit_minutes"], 1, 1440, " 分钟")
        self.repeat = spin(cfg["repeat_minutes"], 1, 60, " 分钟")
        form.addRow("剩余少于此值 → 警告：", self.warn_gb)
        form.addRow("剩余少于此值 → 紧急：", self.crit_gb)
        form.addRow("预计这么久内写满 → 警告：", self.warn_min)
        form.addRow("预计这么久内写满 → 紧急：", self.crit_min)
        form.addRow("紧急时重复提醒间隔：", self.repeat)

        self.sound = QtWidgets.QCheckBox("提醒时播放提示音")
        self.sound.setChecked(bool(cfg["sound"]))
        self.autostart = QtWidgets.QCheckBox("开机登录后自动启动本程序")
        self.autostart.setChecked(autostart_enabled())
        form.addRow(self.sound)
        form.addRow(self.autostart)

        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok |
                                             QtWidgets.QDialogButtonBox.Cancel)
        buttons.button(QtWidgets.QDialogButtonBox.Ok).setText("保存")
        buttons.button(QtWidgets.QDialogButtonBox.Cancel).setText("取消")
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        lay = QtWidgets.QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(buttons)

    def _browse(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, "选择要监控的目录", self.path_edit.text())
        if d:
            self.path_edit.setText(d)

    def _accept(self):
        path = os.path.expanduser(self.path_edit.text().strip())
        if not os.path.isdir(path):
            QtWidgets.QMessageBox.warning(self, APP_TITLE, "目录不存在，请重新选择。")
            return
        if self.crit_gb.value() >= self.warn_gb.value():
            QtWidgets.QMessageBox.warning(self, APP_TITLE, "\"紧急\"的空间阈值要小于\"警告\"的阈值。")
            return
        if self.crit_min.value() >= self.warn_min.value():
            QtWidgets.QMessageBox.warning(self, APP_TITLE, "\"紧急\"的时间阈值要小于\"警告\"的阈值。")
            return
        self.cfg.update({
            "watch_path": path,
            "warn_gb": self.warn_gb.value(),
            "crit_gb": self.crit_gb.value(),
            "warn_minutes": self.warn_min.value(),
            "crit_minutes": self.crit_min.value(),
            "repeat_minutes": self.repeat.value(),
            "sound": self.sound.isChecked(),
        })
        set_autostart(self.autostart.isChecked())
        self.accept()


# ---------------- 主窗口 ----------------
class MonitorWindow(QtWidgets.QWidget):
    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self.samples = collections.deque(maxlen=HISTORY_SECONDS * 1000 // SAMPLE_MS + 5)
        self.level = OK
        self.alert_level = OK      # 已经提醒过的最高级别
        self.lower_since = None
        self.last_alert = 0.0
        self.snooze_until = 0.0
        self.ext = ExternalDrivePoller()
        self.ext.start()

        icon = app_icon_path()
        if icon:
            self.setWindowIcon(QtGui.QIcon(icon))
        self._build_ui()
        self._apply_on_top(bool(cfg["on_top"]), save=False)

        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(SAMPLE_MS)
        self.tick()

    # ---- 界面 ----
    def _build_ui(self):
        self.setWindowTitle(APP_TITLE)
        self.resize(480, 640)
        self.setMinimumSize(440, 600)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)

        self.where_lbl = QtWidgets.QLabel()
        self.where_lbl.setStyleSheet("color: palette(mid);")
        lay.addWidget(self.where_lbl)

        self.free_lbl = QtWidgets.QLabel("—")
        f = self.free_lbl.font()
        f.setPointSize(30)
        f.setBold(True)
        self.free_lbl.setFont(f)
        lay.addWidget(self.free_lbl)

        self.bar = QtWidgets.QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(14)
        lay.addWidget(self.bar)

        self.total_lbl = QtWidgets.QLabel()
        lay.addWidget(self.total_lbl)

        self.banner = QtWidgets.QLabel()
        self.banner.setWordWrap(True)
        bf = self.banner.font()
        bf.setPointSize(bf.pointSize() + 1)
        bf.setBold(True)
        self.banner.setFont(bf)
        lay.addWidget(self.banner)

        self.rate_lbl = QtWidgets.QLabel()
        self.rate_lbl.setWordWrap(True)
        lay.addWidget(self.rate_lbl)

        self.chart = TrendChart()
        lay.addWidget(self.chart, 1)

        line = QtWidgets.QFrame()
        line.setFrameShape(QtWidgets.QFrame.HLine)
        line.setFrameShadow(QtWidgets.QFrame.Sunken)
        lay.addWidget(line)

        self.mem_lbl = QtWidgets.QLabel()
        self.ext_lbl = QtWidgets.QLabel()
        self.ext_lbl.setWordWrap(True)
        lay.addWidget(self.mem_lbl)
        lay.addWidget(self.ext_lbl)

        row = QtWidgets.QHBoxLayout()
        self.snooze_btn = QtWidgets.QPushButton("10 分钟内不再重复提醒")
        self.snooze_btn.clicked.connect(self._snooze)
        self.snooze_btn.hide()
        self.top_chk = QtWidgets.QCheckBox("窗口置顶")
        self.top_chk.setChecked(bool(self.cfg["on_top"]))
        self.top_chk.toggled.connect(self._apply_on_top)
        settings_btn = QtWidgets.QPushButton("设置…")
        settings_btn.clicked.connect(self._open_settings)
        row.addWidget(self.snooze_btn)
        row.addStretch(1)
        row.addWidget(self.top_chk)
        row.addWidget(settings_btn)
        lay.addLayout(row)

    def _apply_on_top(self, on, save=True):
        visible = self.isVisible()
        self.setWindowFlag(QtCore.Qt.WindowStaysOnTopHint, on)
        if visible:
            self.show()
        if save:
            self.cfg["on_top"] = on
            save_config(self.cfg)

    def _open_settings(self):
        dlg = SettingsDialog(self.cfg, self)
        if dlg.exec_() == QtWidgets.QDialog.Accepted:
            path_changed = dlg.cfg["watch_path"] != self.cfg["watch_path"]
            self.cfg.update(dlg.cfg)
            save_config(self.cfg)
            if path_changed:
                self.samples.clear()
            self.alert_level = OK          # 阈值变了，重新评估是否需要提醒
            self.tick()

    def _snooze(self):
        self.snooze_until = time.monotonic() + 10 * 60
        self.snooze_btn.setText("已暂停重复提醒（10 分钟）")
        self.snooze_btn.setEnabled(False)

    def bring_to_front(self):
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()

    # ---- 计算 ----
    def write_rate(self):
        """最近约 2 分钟内的平均写入速度（字节/秒，正数 = 空间在减少）；数据不足返回 None。"""
        if len(self.samples) < 2:
            return None
        t_now, f_now = self.samples[-1]
        for t, f in self.samples:
            if t >= t_now - RATE_WINDOW:
                if t_now - t < MIN_RATE_SPAN:
                    return None
                return (f - f_now) / (t_now - t)
        return None

    def compute_level(self, avail, ttf_min):
        gb = avail / GIB
        lvl = CRIT if gb < self.cfg["crit_gb"] else WARN if gb < self.cfg["warn_gb"] else OK
        if ttf_min is not None:
            if ttf_min < self.cfg["crit_minutes"]:
                lvl = max(lvl, CRIT)
            elif ttf_min < self.cfg["warn_minutes"]:
                lvl = max(lvl, WARN)
        return lvl

    # ---- 定时刷新 ----
    def tick(self):
        now = time.monotonic()
        path = self.cfg["watch_path"]
        try:
            total, used, avail = disk_usage(path)
            mnt = mount_point(path)
        except OSError as e:
            self.where_lbl.setText(f"无法读取 {short_path(path)}：{e.strerror}")
            return
        self.samples.append((now, avail))

        rate = self.write_rate()
        writing = rate is not None and rate > WRITING_BPS
        ttf_min = avail / rate / 60 if writing else None
        self.level = self.compute_level(avail, ttf_min)

        self._update_ui(now, total, used, avail, mnt, rate, writing, ttf_min)
        self._handle_alerts(now, avail, writing, ttf_min)

    def _reason(self, avail, ttf_min):
        gb = avail / GIB
        if gb < self.cfg["crit_gb"]:
            return f"剩余已低于 {self.cfg['crit_gb']} GB"
        if ttf_min is not None and ttf_min < self.cfg["crit_minutes"]:
            return f"按当前写入速度，{fmt_minutes(ttf_min)}后写满"
        if gb < self.cfg["warn_gb"]:
            return f"剩余已低于 {self.cfg['warn_gb']} GB"
        if ttf_min is not None and ttf_min < self.cfg["warn_minutes"]:
            return f"按当前写入速度，{fmt_minutes(ttf_min)}后写满"
        return ""

    def _update_ui(self, now, total, used, avail, mnt, rate, writing, ttf_min):
        lvl = self.level
        disk_name = "系统盘" if mnt == "/" else "硬盘"
        self.where_lbl.setText(f"录制数据目录 {short_path(self.cfg['watch_path'])} 所在{disk_name}（{mnt}）剩余空间")
        self.free_lbl.setText(human(avail))
        self.free_lbl.setStyleSheet(f"color: {FG[lvl]};")

        pct = used / (used + avail) if used + avail else 0
        self.bar.setValue(int(pct * 1000))
        self.bar.setStyleSheet(
            "QProgressBar { border: 1px solid #b0b0b0; border-radius: 4px; background: #eeeeee; }"
            f"QProgressBar::chunk {{ background: {FG[lvl]}; border-radius: 3px; }}")
        self.total_lbl.setText(f"已用 {pct * 100:.0f}%　·　共 {human(total)}")

        reason = self._reason(avail, ttf_min)
        if lvl == CRIT:
            msg = "⛔ 空间即将写满：请立即停止录制，先备份并清理数据！"
        elif lvl == WARN:
            msg = "⚠ 剩余空间偏低：录完当前这段后，请尽快备份"
        else:
            msg = "✅ 空间充足"
        if reason:
            msg += f"\n（{reason}）"
        self.banner.setText(msg)
        self.banner.setStyleSheet(
            f"background: {BG[lvl]}; color: {FG[lvl]}; border: 1px solid {FG[lvl]};"
            "border-radius: 6px; padding: 8px 10px;")

        if rate is None:
            self.rate_lbl.setText("写入速度：正在测量…（约 20 秒后显示）")
        elif writing:
            gb_min = rate * 60 / GIB
            self.rate_lbl.setText(f"写入速度：{gb_min:.2f} GB/分钟（{rate / 1024 ** 2:.0f} MB/s）\n"
                                  f"按此速度，预计{fmt_minutes(ttf_min)}后写满")
        elif rate < -WRITING_BPS:
            self.rate_lbl.setText("写入速度：空间在增加（正在清理或移走数据）")
        else:
            self.rate_lbl.setText("写入速度：当前没有在写入")

        points = [(now - t, f / GIB) for t, f in self.samples]
        self.chart.set_data(points, self.cfg["warn_gb"], self.cfg["crit_gb"], FG[lvl])

        mem = memory_info()
        if mem:
            mt, mu = mem
            self.mem_lbl.setText(f"内存（RAM）：已用 {human(mu)} / {human(mt)}（{mu / mt * 100:.0f}%）")
        drives = self.ext.get()
        if drives:
            self.ext_lbl.setText("\n".join(
                f"移动硬盘{'（' + lbl + '）' if lbl else ''}：剩余 {human(a)} / {human(t)}"
                for lbl, t, a in drives))
        else:
            self.ext_lbl.setText("移动硬盘：未检测到")

        prefix = {CRIT: "⛔ ", WARN: "⚠ ", OK: ""}[lvl]
        self.setWindowTitle(f"{prefix}剩余 {human(avail)} - {APP_TITLE}")

        show_snooze = lvl == CRIT and writing
        if not show_snooze or now >= self.snooze_until:
            self.snooze_btn.setText("10 分钟内不再重复提醒")
            self.snooze_btn.setEnabled(True)
        self.snooze_btn.setVisible(show_snooze)

    # ---- 提醒 ----
    def _handle_alerts(self, now, avail, writing, ttf_min):
        lvl = self.level
        if lvl < self.alert_level:
            if self.lower_since is None:
                self.lower_since = now
            elif now - self.lower_since >= LEVEL_DROP_DELAY:
                self.alert_level = lvl
                self.lower_since = None
            return
        self.lower_since = None
        if lvl > self.alert_level:
            self.alert_level = lvl
            self._fire_alert(lvl, avail, ttf_min)
        elif (lvl == CRIT and writing and now >= self.snooze_until
              and now - self.last_alert >= self.cfg["repeat_minutes"] * 60):
            self._fire_alert(lvl, avail, ttf_min)

    def _fire_alert(self, lvl, avail, ttf_min):
        self.last_alert = time.monotonic()
        reason = self._reason(avail, ttf_min)
        if lvl == CRIT:
            title = "⛔ 系统盘空间即将写满"
            body = f"剩余 {human(avail)}（{reason}）。\n请立即停止录制，先备份并清理数据！"
            urgency, sound = "critical", SOUND_CRIT
        else:
            title = "⚠ 系统盘剩余空间偏低"
            body = f"剩余 {human(avail)}（{reason}）。\n录完当前这段后请尽快备份，避免写满导致系统无法启动。"
            urgency, sound = "normal", SOUND_WARN
        args = ["-u", urgency, "-a", APP_TITLE]
        icon = app_icon_path()
        if icon:
            args += ["-i", icon]
        QtCore.QProcess.startDetached("notify-send", args + [title, body])
        if self.cfg["sound"] and os.path.exists(sound):
            QtCore.QProcess.startDetached("paplay", [sound])
        self.bring_to_front()
        QtWidgets.QApplication.alert(self)

    def closeEvent(self, event):
        reply = QtWidgets.QMessageBox.question(
            self, APP_TITLE, "关闭后将不再监控磁盘空间，也不会再提醒。\n确定要关闭吗？",
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No, QtWidgets.QMessageBox.No)
        if reply == QtWidgets.QMessageBox.Yes:
            event.accept()
        else:
            event.ignore()


# ---------------- 入口 ----------------
def main():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    # Wayland 下 Qt5 无法"窗口置顶"，也无法把窗口调到最前面；
    # 改用 XWayland(xcb) 运行，这两个功能才有效
    if os.environ.get("XDG_SESSION_TYPE") == "wayland" and "QT_QPA_PLATFORM" not in os.environ:
        os.environ["QT_QPA_PLATFORM"] = "xcb"
    QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_EnableHighDpiScaling, True)
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    app.setDesktopFileName(APP_NAME)

    # 只允许运行一个：再次双击时把已打开的窗口调到前面
    server_name = f"{APP_NAME}-{os.getuid()}"
    sock = QtNetwork.QLocalSocket()
    sock.connectToServer(server_name)
    if sock.waitForConnected(300):
        sock.write(b"show")
        sock.flush()
        sock.waitForBytesWritten(300)
        return 0
    QtNetwork.QLocalServer.removeServer(server_name)
    server = QtNetwork.QLocalServer()
    server.listen(server_name)

    win = MonitorWindow(load_config())

    def on_connection():
        conn = server.nextPendingConnection()
        if conn:
            conn.disconnected.connect(conn.deleteLater)
            conn.close()
        win.bring_to_front()

    server.newConnection.connect(on_connection)
    win.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
