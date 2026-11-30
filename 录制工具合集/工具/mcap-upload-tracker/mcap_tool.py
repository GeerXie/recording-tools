#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
录制数据管理工具 (mcap-tool)

四个标签页：
  1. 整理   —— 把 Data 根目录里原始的 mcap / J3 数据，按高低速移动到当天文件夹
  2. 备份硬盘 —— 把某天的 mcap / J3 复制到移动硬盘并校验（不自动删除）
  3. 上传云端 —— 上传到 IBM COS 桶 aeb-replay-upload（选全部/部分，先显示总大小，去重提示）
  4. 设置   —— 数据目录、硬盘、COS 密钥等（给同事配置用）

依赖：Python3 + PyQt5 + rclone（rclone 仅"备份/上传"用到）
高低速无法从文件自动判断，用"分界时间 + 手动微调"。
全程无自动删除；删除永远是单独按钮 + 二次确认。
"""

import os
import re
import sys
import json
import time
import shutil
import datetime
from PyQt5 import QtWidgets, QtGui, QtCore

APP_NAME = "mcap-tool"
APP_TITLE = "录制数据管理工具"

# ---------------- 版本 ----------------
# 改了功能：把 VERSION 加一，并在 CHANGELOG 最上面加一条（同一个版本号）。
# 工具窗口标题和右下角显示版本；升级后第一次打开会弹出这次的更新内容。
# 打包.sh 会用  python3 mcap_tool.py --changelog  生成同目录的「更新记录.md」。
VERSION = "1.3.0"
CHANGELOG = [  # (版本, 日期, [更新内容])，新的在最上面
    ("1.3.0", "2026-11-30", [
        "「③ 上传云端」扫描时，除了本机数据目录，也会扫描插着的移动硬盘 / U 盘根目录里"
        "同名的当天文件夹（如 EU2-20261127Highspeed）。数据已经备份到硬盘、本机删掉了，"
        "也能直接从硬盘上传，不用再拷回电脑。",
        "上传列表新增「来源」列（本机 / 硬盘名）。本机和硬盘都有的同一段只传一份，优先用本机的。",
        "上传和校验只认当天文件夹第一层的录制，以及每段视频文件夹里直接放着的文件（camera.mp4），"
        "不会把套在文件夹里的其他录制副本一起传上去。",
        "上传用的是扫描时的日期和速度：扫描后再改日期/速度，会提示先重新扫描，避免传错文件夹。",
        "窗口标题和右下角显示版本号；点「更新记录」可查看历次更新；升级后第一次打开会提示更新内容。",
    ]),
    ("1.2.0", "2026-11-29", [
        "识别新版 XMT 文件名里的「_数字」后缀（如 mcapWriter_record_20261128-144622_2.mcap，"
        "视频文件夹同名也带后缀），整理、备份、上传都能认出来。「（复件）」等手动副本仍然不认。",
    ]),
    ("1.1.0", "2026-11-07", [
        "修复 12 处问题：判断文件是否还在录制更保守（宁可跳过也不误移）、整理按扫描时的结果执行、"
        "备份/上传任务不会重复启动、云端去重按整段（mcap + 视频）的所有文件比对等。",
    ]),
    ("1.0.0", "2026-11-06", [
        "第一个版本：① 整理（按高低速归入当天文件夹）② 备份硬盘（复制 + 校验）"
        "③ 上传云端（勾选、查重复、显示总大小）④ 设置。",
    ]),
]


def _vtuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")) or (0,)


def changelog_markdown():
    lines = [f"# {APP_TITLE} · 更新记录", "",
             f"当前版本：**v{VERSION}**。工具窗口标题和右下角会显示版本号，"
             "点右下角「更新记录」可以在工具里看到同样的内容。", "",
             "本文件由 `python3 mcap_tool.py --changelog` 生成（打包.sh 会自动更新），"
             "改更新记录请改 mcap_tool.py 开头的 CHANGELOG。", ""]
    for ver, date, items in CHANGELOG:
        lines.append(f"## v{ver}（{date}）")
        lines += [f"- {x}" for x in items]
        lines.append("")
    return "\n".join(lines)


# ---------------- 配置 ----------------
def _config_dir():
    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        base = os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, APP_NAME)


CONFIG_DIR = _config_dir()
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")

DEFAULT_CONFIG = {
    "data_dir": os.path.join(os.path.expanduser("~"), "Data"),
    "j3_subdir": "J3",
    "drive_dir": "",
    "day_prefix": "EU2",
    "last_seen_version": "",   # 上次打开时的版本，用来在升级后提示更新内容
    "rclone_path": os.path.join(os.path.expanduser("~"), ".local/bin/rclone"),
    "cos": {
        "remote": "cos",
        "bucket": "aeb-replay-upload",
        "endpoint": "s3.eu-de.cloud-object-storage.appdomain.cloud",
        "access_key_id": "",
        "secret_access_key": "",
    },
}


def load_config():
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))  # deep copy
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            saved = json.load(f)
        # 容错：配置文件可能被手改坏（顶层不是对象、字段类型不对）
        if isinstance(saved, dict):
            for k, v in saved.items():
                if k not in cfg:
                    continue  # 忽略未知键
                if isinstance(cfg[k], dict):
                    if isinstance(v, dict):
                        for kk, vv in v.items():
                            if kk in cfg[k] and not isinstance(vv, (dict, list)):
                                cfg[k][kk] = str(vv)  # 标量统一成字符串
                elif not isinstance(v, (dict, list)):
                    cfg[k] = str(v)
    except (OSError, ValueError, TypeError):
        pass
    return cfg


def save_config(cfg):
    try:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except OSError:
        pass


def rclone_bin(cfg):
    return os.path.expanduser(cfg.get("rclone_path") or "rclone")


# ---------------- 命名规则 ----------------
# 新版 XMT 会在时间后面加 _数字（如 mcapWriter_record_20261128-144622_2.mcap，
# 视频文件夹同名也带后缀），后缀算作录制名的一部分；「（复件）」等手动副本不认。
MCAP_RE = re.compile(r"^(mcapWriter_record_(\d{8})-(\d{6})(?:_\d+)?)\.mcap$")
J3_RE = re.compile(r"^(ADAS_(\d{8})-(\d{6})_\d+_\d+)\.pack$")
VIDEO_EXT = (".mp4", ".mkv", ".avi", ".mov")


def local_day_folder(cfg, date, speed):
    suff = "Highspeed" if speed == "high" else "Lowspeed"
    return os.path.join(cfg["data_dir"], f"{cfg['day_prefix']}-{date}{suff}")


def local_j3_day_folder(cfg, date, speed):
    suff = "Highspeed" if speed == "high" else "Lowspeed"
    return os.path.join(cfg["data_dir"], cfg["j3_subdir"],
                        f"{cfg['day_prefix']}-J3-{date}{suff}")


def cloud_prefix(cfg, date, speed):
    # 云端惯例：Highspeed 大写 H，lowspeed 小写 l
    suff = "Highspeed" if speed == "high" else "lowspeed"
    return f"{cfg['day_prefix']}-{date}{suff}"


def removable_roots(cfg):
    """现在插着的移动硬盘 / U 盘（挂载点），外加设置里填的「移动硬盘目录」。"""
    cands = []
    d = (cfg.get("drive_dir") or "").strip()
    if d:
        cands.append(os.path.expanduser(d))
    if os.name == "nt":
        sysdrive = (os.environ.get("SystemDrive") or "C:").upper()
        for letter in "DEFGHIJKLMNOPQRSTUVWXYZ":
            if f"{letter}:" != sysdrive and os.path.isdir(f"{letter}:\\"):
                cands.append(f"{letter}:\\")
    else:
        user = os.environ.get("USER") or os.path.basename(os.path.expanduser("~"))
        for base in (f"/media/{user}", f"/run/media/{user}"):
            try:
                names = sorted(os.listdir(base))
            except OSError:
                continue
            for x in names:
                p = os.path.join(base, x)
                if os.path.ismount(p):
                    cands.append(p)
    out, seen = [], set()
    for p in cands:
        rp = os.path.realpath(p)
        if rp not in seen and os.path.isdir(p):
            seen.add(rp)
            out.append(p)
    return out


def drive_label(root):
    name = os.path.basename(root.rstrip("/\\"))
    return name or root.rstrip("/\\")


def drive_day_folder(cfg, root, date, speed):
    """硬盘上的当天文件夹：和本机同名（如 EU2-20261127Highspeed），不区分大小写。没有返回 None。"""
    want = os.path.basename(local_day_folder(cfg, date, speed)).lower()
    try:
        for x in os.listdir(root):
            p = os.path.join(root, x)
            if x.lower() == want and os.path.isdir(p):
                return p
    except OSError:
        pass
    return None


def human(n):
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return f"{n:.1f}{u}"
        n /= 1024
    return f"{n:.1f}PB"


def today_str():
    return datetime.date.today().strftime("%Y%m%d")


# ---------------- 扫描 ----------------
def find_video(folder):
    try:
        for x in sorted(os.listdir(folder)):
            if x.lower().endswith(VIDEO_EXT):
                return os.path.join(folder, x)
    except OSError:
        pass
    return None


def scan_mcap(folder, date):
    """在 folder 里找当天的 mcap 录制（.mcap + 同名文件夹）。返回记录列表。"""
    out = []
    try:
        names = os.listdir(folder)
    except OSError:
        return out
    for fn in sorted(names):
        m = MCAP_RE.match(fn)
        if not m or m.group(2) != date:
            continue
        base, t = m.group(1), m.group(3)
        mcap_path = os.path.join(folder, fn)
        fold = os.path.join(folder, base)
        has_fold = os.path.isdir(fold)
        video = find_video(fold) if has_fold else None
        try:
            msz = os.path.getsize(mcap_path)
        except OSError:
            msz = 0
        vsz = os.path.getsize(video) if video and os.path.exists(video) else 0
        if not has_fold:
            status = "缺文件夹"
        elif not video:
            status = "缺视频"
        elif vsz == 0:
            status = "视频0字节"
        elif msz == 0:
            status = "mcap0字节"
        else:
            status = "完整"
        out.append({
            "kind": "mcap", "base": base, "time": f"{t[:2]}:{t[2:4]}:{t[4:]}",
            "tnum": int(t), "mcap": mcap_path, "folder": fold if has_fold else None,
            "video": video, "size": msz + vsz, "status": status,
        })
    return out


def scan_j3(folder, date):
    """在 folder 里找当天的 J3 .pack 文件。"""
    out = []
    try:
        names = os.listdir(folder)
    except OSError:
        return out
    for fn in sorted(names):
        m = J3_RE.match(fn)
        if not m or m.group(2) != date:
            continue
        base, t = m.group(1), m.group(3)
        p = os.path.join(folder, fn)
        try:
            sz = os.path.getsize(p)
        except OSError:
            sz = 0
        out.append({
            "kind": "j3", "base": base, "time": f"{t[:2]}:{t[2:4]}:{t[4:]}",
            "tnum": int(t), "pack": p, "size": sz,
            "status": "完整" if sz > 0 else "0字节",
        })
    return out


def open_files_set(paths, recent_seconds=120):
    """找出可能正在被写入（录制中）的文件。

    返回 (opened_set, authoritative)：
      - 有 lsof 时用 lsof（权威），authoritative=True；
      - 无 lsof / lsof 出错 / 超时时，退回“最近 recent_seconds 秒内被修改过”
        的保守判断，authoritative=False（调用方应提示用户自行确认）。
    原则：宁可多标记（跳过），绝不漏标记（误移正在写入的文件）。
    """
    if not paths:
        return set(), True

    def recent_set():
        # 跨平台兜底：最近修改过的文件很可能还在写入
        now = time.time()
        s = set()
        for p in paths:
            try:
                if now - os.path.getmtime(p) < recent_seconds:
                    s.add(p)
            except OSError:
                pass
        return s

    if shutil.which("lsof") is None:
        return recent_set(), False
    try:
        import subprocess
        res = subprocess.run(["lsof", "--"] + paths, capture_output=True,
                             text=True, timeout=20)
        opened = set()
        for line in res.stdout.splitlines()[1:]:
            parts = line.split()
            if parts:
                opened.add(parts[-1])
        return opened, True
    except Exception:
        # lsof 出错/超时：退回保守启发式，并标记为非权威
        return recent_set(), False


# ================= 通用：命令运行面板 =================
class Runner(QtWidgets.QGroupBox):
    """一个日志框 + 进度条，顺序执行若干外部命令（rclone 等），实时显示。"""
    finished_all = QtCore.pyqtSignal(bool)  # 全部成功=True

    def __init__(self, title="执行进度"):
        super().__init__(title)
        v = QtWidgets.QVBoxLayout(self)
        hb = QtWidgets.QHBoxLayout()
        self.bar = QtWidgets.QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        hb.addWidget(self.bar, 1)
        self.stop_btn = QtWidgets.QPushButton("⏹ 停止")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop)
        hb.addWidget(self.stop_btn)
        v.addLayout(hb)
        self.log = QtWidgets.QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(4000)
        self.log.setStyleSheet("font-family:Consolas,monospace;font-size:12px;")
        v.addWidget(self.log)
        self._queue = []
        self._proc = None
        self._ok = True
        self._stopped = False

    def run(self, cmds):
        """cmds: [(label, argv_list), ...]。已有任务在跑时忽略，返回 False。"""
        if self._proc is not None:
            self.append("⚠ 已有任务在执行，忽略本次请求。")
            return False
        self._queue = list(cmds)
        self._ok = True
        self._stopped = False
        self.bar.setValue(0)
        self.stop_btn.setEnabled(True)
        self._next()
        return True

    def busy(self):
        return self._proc is not None

    def stop(self):
        self._queue = []
        self._stopped = True
        self.append("\n⏹ 用户已停止")
        if self._proc:
            self._proc.kill()
        self.stop_btn.setEnabled(False)

    def _next(self):
        if not self._queue:
            self.bar.setValue(0 if self._stopped else 100)
            self.stop_btn.setEnabled(False)
            self.finished_all.emit(self._ok and not self._stopped)
            return
        label, argv = self._queue.pop(0)
        self.append(f"\n==== {label} ====")
        self.append("$ " + " ".join(argv))
        self._advanced = False
        self._proc = QtCore.QProcess(self)
        self._proc.setProcessChannelMode(QtCore.QProcess.MergedChannels)
        self._proc.readyRead.connect(self._on_output)
        self._proc.finished.connect(self._on_finished)
        self._proc.errorOccurred.connect(self._on_error)
        self._proc.start(argv[0], argv[1:])

    def _on_output(self):
        if not self._proc:
            return
        data = bytes(self._proc.readAll()).decode("utf-8", "replace")
        for line in data.splitlines():
            line = line.strip()
            if not line:
                continue
            self.append(line)
            m = re.search(r"(\d+)%", line)
            if m:
                try:
                    self.bar.setValue(int(m.group(1)))
                except ValueError:
                    pass

    def _advance(self):
        # 保证每个命令只推进一次（finished 与 errorOccurred 可能都触发）
        if getattr(self, "_advanced", True):
            return
        self._advanced = True
        self._proc = None
        self._next()

    def _on_error(self, err):
        if err == QtCore.QProcess.FailedToStart:
            self.append("❌ 无法启动命令：找不到或无法执行（请检查设置页的 rclone 路径/权限）。")
            self._ok = False
            self._advance()   # 启动失败不会触发 finished，这里手动收尾，避免卡死
        # 其它错误（Crashed 等）由 finished 收尾

    def _on_finished(self, code, _status):
        self.append(f"[退出码 {code}]")
        if code != 0:
            self._ok = False
        self._advance()

    def append(self, text):
        self.log.appendPlainText(text)
        self.log.verticalScrollBar().setValue(
            self.log.verticalScrollBar().maximum())


# ================= 标签1：整理 =================
class OrganizeTab(QtWidgets.QWidget):
    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self.records = []
        self._scan_date = None   # 扫描时的日期快照（执行整理用它，而非实时控件值）
        self._scan_kind = None   # 扫描时的类型快照
        self._build()

    def _build(self):
        v = QtWidgets.QVBoxLayout(self)

        top = QtWidgets.QHBoxLayout()
        top.addWidget(QtWidgets.QLabel("数据类型："))
        self.kind = QtWidgets.QComboBox()
        self.kind.addItems(["mcap", "J3"])
        top.addWidget(self.kind)
        top.addWidget(QtWidgets.QLabel("  日期："))
        self.date = QtWidgets.QLineEdit(today_str())
        self.date.setMaximumWidth(110)
        top.addWidget(self.date)
        top.addWidget(QtWidgets.QLabel("  归类："))
        self.mode = QtWidgets.QComboBox()
        self.mode.addItems(["按分界时间", "全天低速", "全天高速"])
        self.mode.setToolTip("某天只有一种速度时，直接选“全天低速”或“全天高速”")
        self.mode.currentIndexChanged.connect(self._mode_changed)
        top.addWidget(self.mode)
        self.cut = QtWidgets.QLineEdit("15:50")
        self.cut.setMaximumWidth(64)
        self.cut.setToolTip("分界时间：早于=一类，晚于=另一类（仅“按分界时间”时生效）")
        top.addWidget(self.cut)
        self.before_low = QtWidgets.QComboBox()
        self.before_low.addItems(["分界前=低速", "分界前=高速"])
        top.addWidget(self.before_low)
        scan_btn = QtWidgets.QPushButton("🔍 扫描")
        scan_btn.setObjectName("primary")
        scan_btn.clicked.connect(self.scan)
        top.addWidget(scan_btn)
        top.addStretch(1)
        v.addLayout(top)

        quick = QtWidgets.QHBoxLayout()
        b_all_low = QtWidgets.QPushButton("全部设为低速")
        b_all_high = QtWidgets.QPushButton("全部设为高速")
        b_apply_cut = QtWidgets.QPushButton("按归类方式重设")
        b_all_low.clicked.connect(lambda: self.set_all("low"))
        b_all_high.clicked.connect(lambda: self.set_all("high"))
        b_apply_cut.clicked.connect(self.apply_cut)
        for b in (b_apply_cut, b_all_low, b_all_high):
            quick.addWidget(b)
        quick.addStretch(1)
        v.addLayout(quick)
        self._mode_changed()

        self.hint = QtWidgets.QLabel("选类型/日期 → 扫描 → 核对每行归高速还是低速（可改）→ 预览 → 执行整理。正在录制的文件会自动跳过。")
        self.hint.setObjectName("hint")
        self.hint.setWordWrap(True)
        v.addWidget(self.hint)

        self.table = QtWidgets.QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["录制", "时间", "大小", "状态", "归类"])
        self.table.horizontalHeader().setSectionResizeMode(0, QtWidgets.QHeaderView.Stretch)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        v.addWidget(self.table, 1)

        bottom = QtWidgets.QHBoxLayout()
        self.stat = QtWidgets.QLabel("—")
        self.stat.setObjectName("pill")
        bottom.addWidget(self.stat)
        bottom.addStretch(1)
        prev = QtWidgets.QPushButton("👁 预览")
        prev.clicked.connect(self.preview)
        go = QtWidgets.QPushButton("✅ 执行整理")
        go.setObjectName("primary")
        go.clicked.connect(self.execute)
        bottom.addWidget(prev)
        bottom.addWidget(go)
        v.addLayout(bottom)

    def _cut_num(self):
        # 容错：全角冒号／点也当分隔符；校验 0-23:0-59
        raw = self.cut.text().strip().replace("：", ":").replace("．", ":").replace(".", ":")
        m = re.match(r"^(\d{1,2}):(\d{2})$", raw)
        if not m:
            return None
        h, mi = int(m.group(1)), int(m.group(2))
        if h > 23 or mi > 59:
            return None
        return h * 10000 + mi * 100

    def _mode_changed(self, *_):
        by_time = self.mode.currentText() == "按分界时间"
        self.cut.setEnabled(by_time)
        self.before_low.setEnabled(by_time)

    def _speed_by_cut(self, tnum):
        mode = self.mode.currentText()
        if mode == "全天低速":
            return "low"
        if mode == "全天高速":
            return "high"
        cut = self._cut_num()
        if cut is None:
            return "low"
        before = tnum < cut
        if self.before_low.currentIndex() == 0:   # 分界前=低速
            return "low" if before else "high"
        return "high" if before else "low"

    def scan(self):
        date = self.date.text().strip()
        if not re.fullmatch(r"\d{8}", date):
            QtWidgets.QMessageBox.warning(self, "日期错误", "请输入 8 位日期，例如 20261106")
            return
        if self.mode.currentText() == "按分界时间" and self._cut_num() is None:
            QtWidgets.QMessageBox.warning(self, "分界时间无效",
                "请输入有效的分界时间，格式 HH:MM（时 0-23，分 0-59），例如 15:50。")
            return
        kind = self.kind.currentText()
        if kind == "mcap":
            recs = scan_mcap(self.cfg["data_dir"], date)
            paths = [r["mcap"] for r in recs]
        else:
            recs = scan_j3(os.path.join(self.cfg["data_dir"], self.cfg["j3_subdir"]), date)
            paths = [r["pack"] for r in recs]
        opened, authoritative = open_files_set(paths)
        for r in recs:
            key = r.get("mcap") or r.get("pack")
            r["recording"] = key in opened
            r["speed"] = self._speed_by_cut(r["tnum"])
        self.records = recs
        self._scan_date = date          # 快照：执行整理以此为准，不读实时控件
        self._scan_kind = kind
        self._fill()
        if not recs:
            QtWidgets.QMessageBox.information(self, "无数据",
                f"{date} 当天在源目录没有找到{kind}数据。")
        elif not authoritative:
            QtWidgets.QMessageBox.warning(self, "无法精确检测录制中文件",
                "本机没有 lsof（或检测失败），已改用“最近修改时间”粗略判断：\n"
                "最近约 2 分钟内被修改过的文件会被当作“可能录制中”而跳过。\n\n"
                "⚠ 请自行确认当天录制已经停止，再执行整理，以免移动正在写入的文件。")

    def _fill(self):
        self.table.setRowCount(len(self.records))
        for i, r in enumerate(self.records):
            self._set(i, 0, r["base"])
            self._set(i, 1, r["time"] + (" ⏺录制中" if r.get("recording") else ""))
            self._set(i, 2, human(r["size"]))
            st = r["status"]
            self._set(i, 3, st)
            combo = QtWidgets.QComboBox()
            combo.addItems(["低速 low", "高速 high"])
            combo.setCurrentIndex(0 if r["speed"] == "low" else 1)
            combo.currentIndexChanged.connect(lambda idx, rr=r: rr.update(speed="low" if idx == 0 else "high"))
            if r.get("recording"):
                combo.setEnabled(False)
            self.table.setCellWidget(i, 4, combo)
            color = None
            if r.get("recording"):
                color = QtGui.QColor("#e3f2fd")
            elif st != "完整":
                color = QtGui.QColor("#fff3cd")
            if color:
                for c in range(4):
                    it = self.table.item(i, c)
                    if it:
                        it.setBackground(color)
        self._update_stat()

    def _set(self, r, c, text):
        it = QtWidgets.QTableWidgetItem(text)
        if c in (1, 2, 3):
            it.setTextAlignment(QtCore.Qt.AlignCenter)
        self.table.setItem(r, c, it)

    def set_all(self, speed):
        for i, r in enumerate(self.records):
            if r.get("recording"):
                continue
            r["speed"] = speed
            w = self.table.cellWidget(i, 4)
            if w:
                w.setCurrentIndex(0 if speed == "low" else 1)
        self._update_stat()

    def apply_cut(self):
        if self.mode.currentText() == "按分界时间" and self._cut_num() is None:
            QtWidgets.QMessageBox.warning(self, "分界时间无效",
                "请输入有效的分界时间，格式 HH:MM（时 0-23，分 0-59），例如 15:50。")
            return
        for i, r in enumerate(self.records):
            if r.get("recording"):
                continue
            r["speed"] = self._speed_by_cut(r["tnum"])
            w = self.table.cellWidget(i, 4)
            if w:
                w.setCurrentIndex(0 if r["speed"] == "low" else 1)
        self._update_stat()

    def _movable(self):
        return [r for r in self.records if not r.get("recording")]

    def _update_stat(self):
        mv = self._movable()
        low = sum(1 for r in mv if r["speed"] == "low")
        high = len(mv) - low
        rec = sum(1 for r in self.records if r.get("recording"))
        bad = sum(1 for r in self.records if r["status"] != "完整" and not r.get("recording"))
        self.stat.setText(f"可整理 {len(mv)} | 低速 {low} | 高速 {high} | 录制中(跳过) {rec} | 异常 {bad}")

    def _check_fresh(self):
        """日期/类型被改过但没重新扫描时，拦住后续操作，避免移进错误文件夹。"""
        if (self.date.text().strip() != self._scan_date or
                self.kind.currentText() != self._scan_kind):
            QtWidgets.QMessageBox.warning(self, "请重新扫描",
                "日期或数据类型已改动，但尚未重新扫描。\n"
                "请先点“🔍 扫描”再预览/执行，以免移动到错误的文件夹。")
            return False
        return True

    def _dst_for(self, r, date):
        # 以记录自带的 kind 决定目标目录（更稳，不受实时控件影响）
        if r["kind"] == "mcap":
            return local_day_folder(self.cfg, date, r["speed"])
        return local_j3_day_folder(self.cfg, date, r["speed"])

    def preview(self):
        lines = self._plan_text()
        if lines is None:
            return
        QtWidgets.QMessageBox.information(self, "预览（尚未移动）", lines)

    def _plan_text(self):
        mv = self._movable()
        if not mv:
            QtWidgets.QMessageBox.information(self, "没有可整理的", "先扫描，且需有非录制中的数据。")
            return None
        if not self._check_fresh():
            return None
        date = self._scan_date
        lines = []
        for r in mv:
            dst = self._dst_for(r, date)
            tag = "" if r["status"] == "完整" else f"  ⚠{r['status']}"
            lines.append(f"{r['base']}  →  {os.path.basename(dst)}/{tag}")
        return "\n".join(lines)

    def execute(self):
        mv = self._movable()
        if not mv:
            QtWidgets.QMessageBox.information(self, "没有可整理的", "先扫描。")
            return
        if not self._check_fresh():
            return
        date = self._scan_date
        bad = [r for r in mv if r["status"] != "完整"]
        msg = f"将移动 {len(mv)} 段到 {date} 的当天文件夹。\n"
        if bad:
            msg += f"\n其中 {len(bad)} 段异常（缺视频/0字节等），仍会移动它们的现有文件。\n"
        msg += "\n确认执行？（移动操作，原位置文件会移走）"
        if QtWidgets.QMessageBox.question(self, "确认整理", msg) != QtWidgets.QMessageBox.Yes:
            return
        moved, skipped, errors = 0, 0, []
        for r in mv:
            dst = self._dst_for(r, date)
            try:
                os.makedirs(dst, exist_ok=True)
                items = []
                if r["kind"] == "mcap":
                    items.append(r["mcap"])
                    if r["folder"]:
                        items.append(r["folder"])
                else:
                    items.append(r["pack"])
                for src in items:
                    target = os.path.join(dst, os.path.basename(src))
                    if os.path.exists(target):
                        # 重复：每次问我
                        ans = QtWidgets.QMessageBox.question(
                            self, "目标已存在",
                            f"{os.path.basename(target)} 已在 {os.path.basename(dst)} 中。\n覆盖？（否=跳过该项）",
                            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No)
                        if ans != QtWidgets.QMessageBox.Yes:
                            skipped += 1
                            continue
                        if os.path.isdir(target):
                            shutil.rmtree(target)
                        else:
                            os.remove(target)
                    shutil.move(src, target)
                moved += 1
            except Exception as e:
                errors.append(f"{r['base']}: {e}")
        report = f"完成：移动 {moved} 段，跳过 {skipped} 项。"
        if errors:
            report += "\n\n错误：\n" + "\n".join(errors[:10])
        QtWidgets.QMessageBox.information(self, "整理结果", report)
        self.scan()


# ================= 标签2：备份硬盘 =================
class BackupTab(QtWidgets.QWidget):
    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self._build()

    def _build(self):
        v = QtWidgets.QVBoxLayout(self)
        top = QtWidgets.QHBoxLayout()
        top.addWidget(QtWidgets.QLabel("数据类型："))
        self.kind = QtWidgets.QComboBox()
        self.kind.addItems(["mcap", "J3"])
        top.addWidget(self.kind)
        top.addWidget(QtWidgets.QLabel("  日期："))
        self.date = QtWidgets.QLineEdit(today_str())
        self.date.setMaximumWidth(110)
        top.addWidget(self.date)
        top.addWidget(QtWidgets.QLabel("  速度："))
        self.speed = QtWidgets.QComboBox()
        self.speed.addItems(["两者都", "仅低速", "仅高速"])
        top.addWidget(self.speed)
        top.addStretch(1)
        v.addLayout(top)

        drow = QtWidgets.QHBoxLayout()
        drow.addWidget(QtWidgets.QLabel("移动硬盘目录："))
        self.drive = QtWidgets.QLineEdit(self.cfg.get("drive_dir", ""))
        drow.addWidget(self.drive, 1)
        det = QtWidgets.QPushButton("检测")
        det.clicked.connect(self.detect_drive)
        br = QtWidgets.QPushButton("浏览…")
        br.clicked.connect(self.browse_drive)
        drow.addWidget(det)
        drow.addWidget(br)
        v.addLayout(drow)

        self.hint = QtWidgets.QLabel("复制到硬盘 → sha256 逐个校验。不会自动删除本地。重复文件会逐个问你。")
        self.hint.setObjectName("hint")
        self.hint.setWordWrap(True)
        v.addWidget(self.hint)

        btns = QtWidgets.QHBoxLayout()
        chk = QtWidgets.QPushButton("① 预检（算大小/查空间/查重复）")
        chk.clicked.connect(self.precheck)
        go = QtWidgets.QPushButton("② 复制 + 校验")
        go.setObjectName("primary")
        go.clicked.connect(self.run_backup)
        btns.addWidget(chk)
        btns.addWidget(go)
        self.deep = QtWidgets.QCheckBox("深度校验(sha256,慢)")
        self.deep.setToolTip("逐文件算哈希比对；不勾=按大小快速校验（新文件在复制时已自动校验完整性）")
        btns.addWidget(self.deep)
        btns.addStretch(1)
        v.addLayout(btns)

        self.runner = Runner("进度")
        self.runner.finished_all.connect(self._done)  # 只连一次
        v.addWidget(self.runner, 1)

    def detect_drive(self):
        base = f"/media/{os.environ.get('USER','')}"
        found = []
        if os.path.isdir(base):
            for d in sorted(os.listdir(base)):
                p = os.path.join(base, d)
                if os.path.ismount(p) or os.path.isdir(p):
                    found.append(p)
        if found:
            self.drive.setText(found[0])
            if len(found) > 1:
                QtWidgets.QMessageBox.information(self, "检测到多个", "检测到：\n" + "\n".join(found) + f"\n\n已填入第一个，可手动改。")
        else:
            QtWidgets.QMessageBox.warning(self, "未检测到", f"{base} 下没发现已挂载的硬盘。")

    def browse_drive(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, "选择硬盘目录", self.drive.text() or "/media")
        if d:
            self.drive.setText(d)

    def _sources(self):
        """返回 [(本地源目录, 硬盘目标目录)]。"""
        date = self.date.text().strip()
        drive = self.drive.text().strip()
        speeds = {"两者都": ["low", "high"], "仅低速": ["low"], "仅高速": ["high"]}[self.speed.currentText()]
        pairs = []
        for sp in speeds:
            if self.kind.currentText() == "mcap":
                src = local_day_folder(self.cfg, date, sp)
                dst = os.path.join(drive, os.path.basename(src))
            else:
                src = local_j3_day_folder(self.cfg, date, sp)
                dst = os.path.join(drive, "J3", os.path.basename(src))
            if os.path.isdir(src):
                pairs.append((src, dst))
        return pairs

    def _dir_size(self, d):
        total = 0
        for b, _, fs in os.walk(d):
            for f in fs:
                try:
                    total += os.path.getsize(os.path.join(b, f))
                except OSError:
                    pass
        return total

    def precheck(self):
        date = self.date.text().strip()
        drive = self.drive.text().strip()
        if not re.fullmatch(r"\d{8}", date):
            QtWidgets.QMessageBox.warning(self, "日期错误", "8 位日期")
            return
        if not drive or not os.path.isdir(drive):
            QtWidgets.QMessageBox.warning(self, "硬盘无效", "请先检测/选择有效的硬盘目录。")
            return
        pairs = self._sources()
        if not pairs:
            QtWidgets.QMessageBox.information(self, "无源数据", "该日期/速度在本地没有对应文件夹。")
            return
        total = sum(self._dir_size(s) for s, _ in pairs)
        try:
            free = shutil.disk_usage(drive).free
        except OSError:
            free = 0
        dup = 0
        for s, d in pairs:
            if os.path.isdir(d):
                dup += 1
        msg = ["将备份："]
        for s, d in pairs:
            msg.append(f"  {os.path.basename(s)}  ({human(self._dir_size(s))})  →  {d}")
        msg.append(f"\n总大小：{human(total)}")
        msg.append(f"硬盘可用：{human(free)}  {'✅ 够' if free > total else '❌ 不够！'}")
        if dup:
            msg.append(f"⚠ 硬盘上已存在 {dup} 个同名目标目录（复制时重复文件会逐个问你）")
        QtWidgets.QMessageBox.information(self, "预检结果", "\n".join(msg))

    def run_backup(self):
        if self.runner.busy():
            QtWidgets.QMessageBox.information(self, "正在执行", "当前还有任务在跑，请等它完成或点“⏹ 停止”。")
            return
        date = self.date.text().strip()
        drive = self.drive.text().strip()
        if not re.fullmatch(r"\d{8}", date):
            QtWidgets.QMessageBox.warning(self, "日期错误", "请输入 8 位日期，例如 20261106")
            return
        if not drive or not os.path.isdir(drive):
            QtWidgets.QMessageBox.warning(self, "硬盘无效", "请先检测/选择有效硬盘目录。")
            return
        pairs = self._sources()
        if not pairs:
            QtWidgets.QMessageBox.information(self, "无源数据", "没有对应文件夹。")
            return
        total = sum(self._dir_size(s) for s, _ in pairs)
        try:
            free = shutil.disk_usage(drive).free
        except OSError:
            free = 0
        if free < total:
            QtWidgets.QMessageBox.critical(self, "空间不足",
                f"需要 {human(total)}，硬盘只剩 {human(free)}。已中止。")
            return
        if QtWidgets.QMessageBox.question(self, "确认备份",
                f"复制 {human(total)} 到硬盘并校验（不删本地）。继续？") != QtWidgets.QMessageBox.Yes:
            return
        # 去重检测（按大小，只 stat 不读内容）
        existing, existing_sz = self._existing_on_drive(pairs)
        overwrite = False
        if existing:
            ans = QtWidgets.QMessageBox.question(self, "发现硬盘已有",
                f"硬盘上已存在 {existing} 个同名同大小的文件（共 {human(existing_sz)}）。\n\n"
                "是=覆盖重传，否=跳过只传新的，取消=停止。",
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No | QtWidgets.QMessageBox.Cancel)
            if ans == QtWidgets.QMessageBox.Cancel:
                return
            overwrite = (ans == QtWidgets.QMessageBox.Yes)
        self.cfg["drive_dir"] = drive
        save_config(self.cfg)
        r = rclone_bin(self.cfg)
        deep = self.deep.isChecked()
        self._last_deep = deep
        cmds = []
        for s, d in pairs:
            copy_args = [r, "copy", s + "/", d + "/", "--transfers", "4",
                         "--stats", "3s", "--stats-one-line", "-v"]
            copy_args.append("--ignore-times" if overwrite else "--size-only")
            cmds.append((f"复制 {os.path.basename(s)}", copy_args))
            check_args = [r, "check", s + "/", d + "/", "--one-way"]
            if not deep:
                check_args.append("--size-only")
            cmds.append((f"校验 {os.path.basename(s)}" + ("(sha256)" if deep else "(大小)"), check_args))
        self.runner.run(cmds)

    def _existing_on_drive(self, pairs):
        """硬盘上已存在(同名同大小)的文件数与总大小，只做 stat 不读内容（快）。"""
        n, tot = 0, 0
        for s, d in pairs:
            for b, _dirs, fs in os.walk(s):
                rel = os.path.relpath(b, s)
                dd = d if rel == "." else os.path.join(d, rel)
                for f in fs:
                    try:
                        sz = os.path.getsize(os.path.join(b, f))
                        if (os.path.exists(os.path.join(dd, f)) and
                                os.path.getsize(os.path.join(dd, f)) == sz):
                            n += 1
                            tot += sz
                    except OSError:
                        pass
        return n, tot

    def _done(self, ok):
        deep = getattr(self, "_last_deep", False)
        method = "逐文件 sha256" if deep else "按文件大小"
        if ok:
            extra = "" if deep else (
                "\n（大小校验：复制过程中 rclone 已对每个新文件做完整性校验；"
                "若要逐字节确认，可勾选“深度校验”重跑。）")
            QtWidgets.QMessageBox.information(self, "完成",
                f"✅ 复制完成，并已{method}校验通过。本地未删除。{extra}\n"
                "如需释放空间，请手动删除（工具不自动删）。")
        else:
            QtWidgets.QMessageBox.warning(self, "有问题",
                "⚠ 复制或校验未完全通过，请看日志。本地未受影响。")


# ================= 标签3：上传云端 =================
class UploadTab(QtWidgets.QWidget):
    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self.records = []
        self.scanned = None   # 扫描时的 (日期, 速度)；上传按这个传，防止扫描后改了日期传错文件夹
        self._build()

    def _build(self):
        v = QtWidgets.QVBoxLayout(self)
        top = QtWidgets.QHBoxLayout()
        top.addWidget(QtWidgets.QLabel("日期："))
        self.date = QtWidgets.QLineEdit(today_str())
        self.date.setMaximumWidth(110)
        top.addWidget(self.date)
        top.addWidget(QtWidgets.QLabel("  速度："))
        self.speed = QtWidgets.QComboBox()
        self.speed.addItems(["低速 lowspeed", "高速 Highspeed"])
        top.addWidget(self.speed)
        scan = QtWidgets.QPushButton("🔍 扫描（本机 + 硬盘）")
        scan.clicked.connect(self.scan)
        top.addWidget(scan)
        top.addStretch(1)
        v.addLayout(top)

        self.hint = QtWidgets.QLabel(
            "扫描本机和插着的移动硬盘 / U 盘里该天该速度的录制（两边都有的只算一次，优先用本机的）"
            "→ 勾选要传的（默认全选）→ 检查云端是否已存在（去重）→ 显示总大小 → 上传。")
        self.hint.setObjectName("hint")
        self.hint.setWordWrap(True)
        v.addWidget(self.hint)

        self.where = QtWidgets.QLabel("还没扫描。")
        self.where.setWordWrap(True)
        self.where.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        v.addWidget(self.where)

        selrow = QtWidgets.QHBoxLayout()
        b_all = QtWidgets.QPushButton("全选")
        b_none = QtWidgets.QPushButton("全不选")
        b_all.clicked.connect(lambda: self._check_all(True))
        b_none.clicked.connect(lambda: self._check_all(False))
        selrow.addWidget(b_all)
        selrow.addWidget(b_none)
        selrow.addStretch(1)
        v.addLayout(selrow)

        self.table = QtWidgets.QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["传", "录制", "时间", "大小", "来源", "云端"])
        self.table.horizontalHeader().setSectionResizeMode(1, QtWidgets.QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(4, QtWidgets.QHeaderView.ResizeToContents)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        v.addWidget(self.table, 1)

        brow = QtWidgets.QHBoxLayout()
        self.stat = QtWidgets.QLabel("—")
        self.stat.setObjectName("pill")
        brow.addWidget(self.stat)
        brow.addStretch(1)
        ck = QtWidgets.QPushButton("① 查云端重复 + 算总大小")
        ck.clicked.connect(self.check_cloud)
        up = QtWidgets.QPushButton("② 上传")
        up.setObjectName("primary")
        up.clicked.connect(self.upload)
        brow.addWidget(ck)
        brow.addWidget(up)
        v.addLayout(brow)

        self.runner = Runner("上传进度")
        self.runner.finished_all.connect(self._done)  # 只连一次
        v.addWidget(self.runner, 1)

    def _speed(self):
        return "low" if self.speed.currentIndex() == 0 else "high"

    def _sources(self, date, speed):
        """要扫描的地方：[(来源名, 当天文件夹或 None)]。第一个是本机，后面是每个插着的硬盘。"""
        local = local_day_folder(self.cfg, date, speed)
        out = [("本机", local)]
        seen = {os.path.realpath(local)}
        for root in removable_roots(self.cfg):
            f = drive_day_folder(self.cfg, root, date, speed)
            if f and os.path.realpath(f) in seen:
                continue   # 数据目录本身就设在这块硬盘上
            if f:
                seen.add(os.path.realpath(f))
            out.append((f"硬盘 {drive_label(root)}", f))
        return out

    def scan(self):
        date = self.date.text().strip()
        if not re.fullmatch(r"\d{8}", date):
            QtWidgets.QMessageBox.warning(self, "日期错误", "8 位日期")
            return
        speed = self._speed()
        day_name = os.path.basename(local_day_folder(self.cfg, date, speed))
        by_base = {}
        where = []
        for label, folder in self._sources(date, speed):
            if not folder or not os.path.isdir(folder):
                where.append(f"· {label}：没有 {day_name}")
                continue
            recs = scan_mcap(folder, date)
            where.append(f"· {label}：{folder}（{len(recs)} 段）")
            for r in recs:
                r.update(src=label, src_dir=folder, also=[])
                cur = by_base.get(r["base"])
                if cur is None:
                    by_base[r["base"]] = r
                elif cur["status"] != "完整" and r["status"] == "完整":
                    r["also"] = cur["also"] + [cur["src"]]   # 先找到的那份不完整，换成完整的这份
                    by_base[r["base"]] = r
                else:
                    cur["also"].append(label)
        if len(where) == 1:
            where.append("· 没检测到移动硬盘 / U 盘")
        self.records = sorted(by_base.values(), key=lambda x: (x["tnum"], x["base"]))
        for r in self.records:
            r["checked"] = True
            r["cloud"] = "?"
        self.scanned = (date, speed)
        self.where.setText(f"扫描了 {day_name}：\n" + "\n".join(where))
        self._fill()
        if not self.records:
            QtWidgets.QMessageBox.information(self, "无数据",
                f"本机和硬盘里都没有 {day_name} 的当天录制。\n\n" + "\n".join(where))

    def _scan_still_valid(self):
        """扫描后改了日期/速度：提示重新扫描（上传按扫描时的日期/速度，避免传错文件夹）。"""
        if self.scanned and self.scanned != (self.date.text().strip(), self._speed()):
            QtWidgets.QMessageBox.warning(self, "请重新扫描",
                "扫描之后改了日期或速度，列表还是之前扫描的结果。\n请先点「🔍 扫描」再继续。")
            return False
        return True

    def _fill(self):
        self.table.setRowCount(len(self.records))
        for i, r in enumerate(self.records):
            cb = QtWidgets.QCheckBox()
            cb.setChecked(r.get("checked", True))
            cb.stateChanged.connect(lambda s, rr=r: (rr.update(checked=bool(s)), self._update_stat()))
            w = QtWidgets.QWidget(); lay = QtWidgets.QHBoxLayout(w)
            lay.addWidget(cb); lay.setAlignment(QtCore.Qt.AlignCenter); lay.setContentsMargins(0, 0, 0, 0)
            self.table.setCellWidget(i, 0, w)
            self._set(i, 1, r["base"])
            self._set(i, 2, r["time"])
            self._set(i, 3, human(r["size"]))
            src = r.get("src", "本机")
            if r.get("also"):
                src += f"（{'、'.join(r['also'])} 也有）"
            self._set(i, 4, src)
            self._set(i, 5, r.get("cloud", "?"))
        self._update_stat()

    def _set(self, r, c, text):
        it = QtWidgets.QTableWidgetItem(text)
        if c in (2, 3, 5):
            it.setTextAlignment(QtCore.Qt.AlignCenter)
        self.table.setItem(r, c, it)

    def _check_all(self, on):
        for i, r in enumerate(self.records):
            r["checked"] = on
            w = self.table.cellWidget(i, 0)
            if w:
                w.findChild(QtWidgets.QCheckBox).setChecked(on)
        self._update_stat()

    def _selected(self):
        return [r for r in self.records if r.get("checked")]

    def _update_stat(self):
        sel = self._selected()
        tot = sum(r["size"] for r in sel)
        dup = sum(1 for r in sel if r.get("cloud") == "已存在")
        self.stat.setText(f"选中 {len(sel)} 段 | 总大小 {human(tot)}" + (f" | 云端已存在 {dup}" if dup else ""))

    def _rclone_ok(self):
        r = rclone_bin(self.cfg)
        has_sep = (os.sep in r) or bool(os.altsep and os.altsep in r)
        found = os.path.exists(r) if has_sep else bool(shutil.which(r))
        if not found:
            QtWidgets.QMessageBox.critical(self, "缺 rclone",
                f"找不到 rclone：{r}\n请在设置页填写 rclone 可执行文件的完整路径，或确保它在 PATH 中。")
            return False
        return True

    def _remote(self):
        return self.cfg["cos"]["remote"]

    def _cloud_dir(self):
        date, speed = self.scanned or (self.date.text().strip(), self._speed())
        pref = cloud_prefix(self.cfg, date, speed)
        return f"{self._remote()}:{self.cfg['cos']['bucket']}/{pref}"

    @staticmethod
    def _filters(recs):
        # rclone 过滤规则，从上往下第一条匹配的生效。开头的 / 表示当天文件夹第一层。
        # 视频文件夹只取里面直接放着的文件（camera.mp4），不取子文件夹、也不取 .mcap：
        # 以前手动拷贝时出现过把别的录制套在视频文件夹里，不能一起传上去。
        out = ["--filter", "- /*/*.mcap"]
        for rec in recs:
            out += ["--filter", f"+ /{rec['base']}.mcap", "--filter", f"+ /{rec['base']}/*"]
        return out + ["--filter", "- **"]

    def _local_fileset(self, r):
        """该段在云端应有的 {相对路径: 大小}（相对云端文件夹根）。
        用于完整去重：.mcap + 同名文件夹下所有文件都在且大小一致才算“已存在”。"""
        out = {}
        try:
            out[f"{r['base']}.mcap"] = os.path.getsize(r["mcap"])
        except OSError:
            pass
        fold = r.get("folder")
        if fold and os.path.isdir(fold):
            # 和上传规则（_filters）一致：只算视频文件夹里直接放着的、不是 .mcap 的文件
            try:
                names = os.listdir(fold)
            except OSError:
                names = []
            for f in names:
                if f.lower().endswith(".mcap"):
                    continue
                p = os.path.join(fold, f)
                try:
                    if os.path.isfile(p):
                        out[f"{r['base']}/{f}"] = os.path.getsize(p)
                except OSError:
                    pass
        return out

    def check_cloud(self):
        if not self._selected():
            QtWidgets.QMessageBox.information(self, "未选择", "先扫描并勾选要传的。")
            return
        if not self._scan_still_valid() or not self._rclone_ok():
            return
        import subprocess
        r = rclone_bin(self.cfg)
        cd = self._cloud_dir()
        try:
            res = subprocess.run(
                [r, "lsf", cd + "/", "--recursive", "--files-only",
                 "--format", "ps", "--separator", "||"],
                capture_output=True, text=True, timeout=60)
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "云端访问失败", f"{e}\n检查网络/密钥（设置页）。")
            return
        err = (res.stderr or "").strip()
        cloud_sizes = {}
        if res.returncode != 0:
            low = err.lower()
            if "directory not found" in low or "not found" in low:
                exists_folder = False   # 云端文件夹还不存在 = 全部是“新”，正常情况
            else:
                QtWidgets.QMessageBox.critical(self, "云端访问失败",
                    f"rclone 退出码 {res.returncode}：\n{err[:600]}\n\n"
                    "可能是密钥/权限（需 Writer 角色）或网络问题，请到设置页检查。")
                return
        else:
            for line in res.stdout.splitlines():
                line = line.rstrip("\n")
                if not line:
                    continue
                path, sep, sz = line.rpartition("||")
                if not sep:   # 没有分隔符，退化为只有路径
                    cloud_sizes[line.strip()] = -1
                    continue
                try:
                    cloud_sizes[path.strip()] = int(sz)
                except ValueError:
                    cloud_sizes[path.strip()] = -1
            exists_folder = len(cloud_sizes) > 0
        # 完整去重：一段的所有文件都在且大小一致=已存在；全缺=新；部分缺/大小不符=部分
        for r_ in self.records:
            want = self._local_fileset(r_)
            if not want:
                r_["cloud"] = "?"
                continue
            missing = [k for k, sz in want.items()
                       if k not in cloud_sizes or
                       (cloud_sizes[k] >= 0 and cloud_sizes[k] != sz)]
            if not missing:
                r_["cloud"] = "已存在"
            elif len(missing) == len(want):
                r_["cloud"] = "新"
            else:
                r_["cloud"] = "部分"   # 部分文件缺失/大小不符 → 需补传
        self._fill()
        sel = self._selected()
        tot = sum(x["size"] for x in sel)
        done = [x for x in sel if x["cloud"] == "已存在"]
        partial = [x for x in sel if x["cloud"] == "部分"]
        new = [x for x in sel if x["cloud"] == "新"]
        pending = partial + new
        msg = [f"云端文件夹 {os.path.basename(self._cloud_dir())}："
               + ("已存在（传进去）" if exists_folder else "不存在（将新建）"),
               f"\n选中 {len(sel)} 段，总大小 {human(tot)}",
               f"  · 云端已完整存在：{len(done)} 段",
               f"  · 需补传（部分已传）：{len(partial)} 段",
               f"  · 全新：{len(new)} 段",
               f"\n将上传 {len(pending)} 段，约 {human(sum(x['size'] for x in pending))}"]
        QtWidgets.QMessageBox.information(self, "云端检查 + 总大小", "\n".join(msg))

    def upload(self):
        if self.runner.busy():
            QtWidgets.QMessageBox.information(self, "正在执行", "当前还有上传在跑，请等它完成或点“⏹ 停止”。")
            return
        sel = self._selected()
        if not sel:
            QtWidgets.QMessageBox.information(self, "未选择", "先扫描并勾选。")
            return
        if not self._scan_still_valid() or not self._rclone_ok():
            return
        dup = [r for r in sel if r.get("cloud") == "已存在"]
        overwrite_dups = False
        if dup:
            dupsz = sum(r["size"] for r in dup)
            ans = QtWidgets.QMessageBox.question(self, "发现云端重复",
                f"选中的 {len(sel)} 段里有 {len(dup)} 段云端已完整存在（共 {human(dupsz)}）。\n\n"
                "是=覆盖上传，否=跳过这些只传新的/补传部分，取消=停止。",
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No | QtWidgets.QMessageBox.Cancel)
            if ans == QtWidgets.QMessageBox.Cancel:
                return
            overwrite_dups = (ans == QtWidgets.QMessageBox.Yes)
        todo = sel if overwrite_dups else [r for r in sel if r.get("cloud") != "已存在"]
        if not todo:
            QtWidgets.QMessageBox.information(self, "无需上传", "选中的都已完整存在且选择了跳过。")
            return
        tot = sum(r["size"] for r in todo)
        folder = os.path.basename(self._cloud_dir())
        groups = {}   # 来源文件夹 → 这里要传的段（本机、每块硬盘各传一次）
        for rec in todo:
            groups.setdefault(rec["src_dir"], []).append(rec)
        lines = [f"上传 {len(todo)} 段，共 {human(tot)} 到 {folder}/："]
        for recs in groups.values():
            lines.append(f"  · 来自{recs[0]['src']}：{len(recs)} 段，{human(sum(x['size'] for x in recs))}")
        if any(recs[0]["src"] != "本机" for recs in groups.values()):
            lines.append("\n上传和校验完成之前，请不要拔硬盘。")
        if QtWidgets.QMessageBox.question(self, "确认上传",
                "\n".join(lines) + "\n\n继续？") != QtWidgets.QMessageBox.Yes:
            return
        r = rclone_bin(self.cfg)
        cd = self._cloud_dir()
        cmds = []
        for src, recs in groups.items():
            flt = self._filters(recs)
            argv = [r, "copy", src + "/", cd + "/"] + flt + [
                "--transfers", "6", "--s3-chunk-size", "32M", "--s3-upload-concurrency", "4",
                "--stats", "5s", "--stats-one-line", "-v"]
            if overwrite_dups:
                argv.append("--ignore-times")   # 覆盖：强制重传，不按大小/时间跳过
            name = recs[0]["src"]
            cmds.append((f"上传（来自{name}，{len(recs)} 段）", argv))
            cmds.append((f"校验(大小)（{name}）",
                         [r, "check", src + "/", cd + "/"] + flt + ["--size-only", "--one-way"]))
        self.runner.run(cmds)

    def _done(self, ok):
        QtWidgets.QMessageBox.information(self, "上传结束",
            "✅ 上传并校验通过" if ok else "⚠ 未完全通过，请看日志")
        self.check_cloud()


# ================= 标签4：设置 =================
class SettingsTab(QtWidgets.QWidget):
    def __init__(self, cfg, on_save):
        super().__init__()
        self.cfg = cfg
        self.on_save = on_save
        self._build()

    def _build(self):
        form = QtWidgets.QFormLayout(self)
        self.data_dir = QtWidgets.QLineEdit(self.cfg["data_dir"])
        self.j3 = QtWidgets.QLineEdit(self.cfg["j3_subdir"])
        self.prefix = QtWidgets.QLineEdit(self.cfg["day_prefix"])
        self.drive = QtWidgets.QLineEdit(self.cfg.get("drive_dir", ""))
        self.rclone = QtWidgets.QLineEdit(self.cfg["rclone_path"])
        self.bucket = QtWidgets.QLineEdit(self.cfg["cos"]["bucket"])
        self.endpoint = QtWidgets.QLineEdit(self.cfg["cos"]["endpoint"])
        self.remote = QtWidgets.QLineEdit(self.cfg["cos"]["remote"])
        self.ak = QtWidgets.QLineEdit(self.cfg["cos"]["access_key_id"])
        self.sk = QtWidgets.QLineEdit(self.cfg["cos"]["secret_access_key"])
        self.sk.setEchoMode(QtWidgets.QLineEdit.Password)
        form.addRow("数据目录", self.data_dir)
        form.addRow("J3 子目录", self.j3)
        form.addRow("当天文件夹前缀", self.prefix)
        form.addRow("移动硬盘目录", self.drive)
        form.addRow("rclone 路径", self.rclone)
        form.addRow(QtWidgets.QLabel("<b>IBM COS（上传用）</b>"))
        form.addRow("桶 bucket", self.bucket)
        form.addRow("端点 endpoint", self.endpoint)
        form.addRow("rclone remote 名", self.remote)
        form.addRow("access_key_id", self.ak)
        form.addRow("secret_access_key", self.sk)

        btns = QtWidgets.QHBoxLayout()
        save = QtWidgets.QPushButton("💾 保存设置")
        save.setObjectName("primary")
        save.clicked.connect(self.save)
        test = QtWidgets.QPushButton("测试云端连接")
        test.clicked.connect(self.test)
        btns.addWidget(save)
        btns.addWidget(test)
        btns.addStretch(1)
        form.addRow(btns)
        note = QtWidgets.QLabel("保存后会写入 rclone 配置（~/.config/rclone/rclone.conf）。HMAC 密钥在 IBM COS 实例→服务凭证里创建（含 HMAC、角色 Writer/Manager）。")
        note.setObjectName("hint")
        note.setWordWrap(True)
        form.addRow(note)

    def _collect(self):
        self.cfg["data_dir"] = self.data_dir.text().strip()
        self.cfg["j3_subdir"] = self.j3.text().strip() or "J3"
        self.cfg["day_prefix"] = self.prefix.text().strip() or "EU2"
        self.cfg["drive_dir"] = self.drive.text().strip()
        self.cfg["rclone_path"] = self.rclone.text().strip()
        self.cfg["cos"].update({
            "bucket": self.bucket.text().strip(),
            "endpoint": self.endpoint.text().strip(),
            "remote": self.remote.text().strip() or "cos",
            "access_key_id": self.ak.text().strip(),
            "secret_access_key": self.sk.text().strip(),
        })

    def _write_rclone(self):
        d = os.path.join(os.path.expanduser("~"), ".config", "rclone")
        os.makedirs(d, exist_ok=True)
        conf = os.path.join(d, "rclone.conf")
        c = self.cfg["cos"]
        block = (f"[{c['remote']}]\ntype = s3\nprovider = IBMCOS\n"
                 f"access_key_id = {c['access_key_id']}\n"
                 f"secret_access_key = {c['secret_access_key']}\n"
                 f"endpoint = {c['endpoint']}\nacl = private\n")
        # 合并：保留其它 remote，覆盖同名
        existing = ""
        if os.path.exists(conf):
            with open(conf, encoding="utf-8") as f:
                existing = f.read()
        pat = re.compile(rf"^\[{re.escape(c['remote'])}\].*?(?=^\[|\Z)", re.S | re.M)
        existing = pat.sub("", existing).strip()
        with open(conf, "w", encoding="utf-8") as f:
            f.write((existing + "\n\n" if existing else "") + block)
        os.chmod(conf, 0o600)

    def save(self):
        self._collect()
        save_config(self.cfg)
        try:
            if self.cfg["cos"]["access_key_id"]:
                self._write_rclone()
        except Exception as e:
            QtWidgets.QMessageBox.warning(self, "rclone 配置写入失败", str(e))
        self.on_save()
        QtWidgets.QMessageBox.information(self, "已保存", "设置已保存。")

    def test(self):
        self.save()
        import subprocess
        r = rclone_bin(self.cfg)
        try:
            res = subprocess.run([r, "lsd", f"{self.cfg['cos']['remote']}:{self.cfg['cos']['bucket']}"],
                                 capture_output=True, text=True, timeout=40)
            if res.returncode == 0:
                QtWidgets.QMessageBox.information(self, "连接成功", "✅ 能访问桶：\n\n" + (res.stdout[:800] or "(空桶)"))
            else:
                QtWidgets.QMessageBox.critical(self, "连接失败", res.stderr[:800] or "未知错误")
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "连接失败", str(e))


# ================= 主窗口 =================
STYLE = """
QWidget { font-size: 13px; color:#263238; }
QGroupBox { border:1px solid #d0d7de; border-radius:8px; margin-top:10px; padding:8px; background:#fafbfc; }
QGroupBox::title { subcontrol-origin: margin; left:10px; padding:0 4px; color:#57606a; font-weight:bold; }
QPushButton { padding:5px 12px; border:1px solid #d0d7de; border-radius:6px; background:#f6f8fa; }
QPushButton:hover { background:#eef1f4; }
QPushButton#primary { background:#1f6feb; color:white; border:none; font-weight:bold; }
QPushButton#primary:hover { background:#1a60d0; }
QLineEdit, QComboBox { padding:4px 6px; border:1px solid #d0d7de; border-radius:6px; background:white; }
QLabel#hint { color:#0b4f6c; background:#e7f3f8; border:1px solid #cfe8f1; border-radius:6px; padding:6px 9px; }
QLabel#pill { font-weight:bold; color:#37474f; background:#eef1f4; border:1px solid #d7dde3; border-radius:6px; padding:5px 12px; }
QHeaderView::section { background:#f0f3f6; padding:5px; border:none; border-right:1px solid #e1e4e8; border-bottom:1px solid #e1e4e8; font-weight:bold; color:#57606a; }
QTableWidget { gridline-color:#eceff1; border:1px solid #d0d7de; border-radius:6px; background:white; }
QTabBar::tab { padding:7px 16px; }
QTabBar::tab:selected { color:#1f6feb; font-weight:bold; }
QLabel#version { color:#57606a; font-size:12px; }
"""


def show_changelog(parent, entries=None, title="更新记录", intro=""):
    """弹窗显示更新记录。entries 默认是全部。"""
    entries = CHANGELOG if entries is None else entries
    esc = lambda s: (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
    html = [f"<p>{esc(intro)}</p>" if intro else ""]
    for ver, date, items in entries:
        cur = "（当前版本）" if ver == VERSION else ""
        html.append(f"<h3 style='margin-bottom:2px'>v{ver}　<span style='color:#57606a;font-weight:normal'>"
                    f"{date}{cur}</span></h3><ul style='margin-top:2px'>")
        html += [f"<li style='margin-bottom:4px'>{esc(x)}</li>" for x in items]
        html.append("</ul>")
    dlg = QtWidgets.QDialog(parent)
    dlg.setWindowTitle(f"{APP_TITLE} · {title}")
    dlg.resize(640, 460)
    lay = QtWidgets.QVBoxLayout(dlg)
    tb = QtWidgets.QTextBrowser()
    tb.setHtml("".join(html))
    lay.addWidget(tb, 1)
    ok = QtWidgets.QPushButton("知道了")
    ok.setObjectName("primary")
    ok.clicked.connect(dlg.accept)
    row = QtWidgets.QHBoxLayout()
    row.addStretch(1)
    row.addWidget(ok)
    lay.addLayout(row)
    dlg.exec_()


class Main(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self._had_config = os.path.exists(CONFIG_FILE)   # 没有配置文件 = 这台电脑第一次用，不弹更新提示
        self.cfg = load_config()
        self.setWindowTitle(f"{APP_TITLE}  v{VERSION}")
        self.setWindowIcon(QtGui.QIcon.fromTheme("drive-harddisk"))
        self.resize(900, 720)
        self.setStyleSheet(STYLE)
        v = QtWidgets.QVBoxLayout(self)
        self.tabs = QtWidgets.QTabWidget()
        v.addWidget(self.tabs)
        foot = QtWidgets.QHBoxLayout()
        foot.addStretch(1)
        ver = QtWidgets.QLabel(f"版本 v{VERSION}（{CHANGELOG[0][1]}）　<a href='#'>更新记录</a>")
        ver.setObjectName("version")
        ver.linkActivated.connect(lambda _: show_changelog(self))
        foot.addWidget(ver)
        v.addLayout(foot)
        self._build_tabs()
        QtCore.QTimer.singleShot(400, self._whats_new)

    def _whats_new(self):
        last = self.cfg.get("last_seen_version", "")
        if last == VERSION:
            return
        self.cfg["last_seen_version"] = VERSION
        save_config(self.cfg)
        if not self._had_config:
            return
        newer = [e for e in CHANGELOG if _vtuple(e[0]) > _vtuple(last)] if last else CHANGELOG[:1]
        if newer:
            show_changelog(self, newer, title="已更新",
                           intro=f"录制数据管理工具已更新到 v{VERSION}，这次更新的内容：")

    def _build_tabs(self):
        self.tabs.clear()
        self.tabs.addTab(OrganizeTab(self.cfg), "① 整理")
        self.tabs.addTab(BackupTab(self.cfg), "② 备份硬盘")
        self.tabs.addTab(UploadTab(self.cfg), "③ 上传云端")
        self.tabs.addTab(SettingsTab(self.cfg, self._on_settings_saved), "⚙ 设置")

    def _on_settings_saved(self):
        # 有备份/上传任务在执行时，重建标签会打断它 —— 跳过重建（配置是共享对象，已即时生效）
        for i in range(self.tabs.count()):
            runner = getattr(self.tabs.widget(i), "runner", None)
            if runner is not None and runner.busy():
                QtWidgets.QMessageBox.information(self, "设置已保存",
                    "当前有备份/上传任务在执行，为避免打断，界面将在任务结束后再刷新。\n"
                    "新设置已保存并生效。")
                return
        # 重建前三个标签以应用新配置
        idx = self.tabs.currentIndex()
        self._build_tabs()
        self.tabs.setCurrentIndex(idx)


def main():
    if "--version" in sys.argv[1:]:
        print(VERSION)
        return
    if "--changelog" in sys.argv[1:]:
        print(changelog_markdown())
        return
    app = QtWidgets.QApplication(sys.argv)
    w = Main()
    w.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
