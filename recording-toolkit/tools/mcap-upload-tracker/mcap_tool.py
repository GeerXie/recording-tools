#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
录制数据管理工具 (mcap-tool)
Recording Data Manager (mcap-tool)

四个标签页：
  1. 整理   —— 把 Data 根目录里原始的 mcap / J3 数据，按高低速移动到当天文件夹
  2. 备份硬盘 —— 把某天的 mcap / J3 复制到移动硬盘并校验（不自动删除）
  3. 上传云端 —— 上传到 IBM COS 桶 aeb-replay-upload（选全部/部分，先显示总大小，去重提示）
  4. 设置   —— 数据目录、硬盘、COS 密钥等（给同事配置用）
Four tabs:
  1. Organize  -- move raw mcap / J3 data from the Data root into the day folders, by high/low speed
  2. Back up   -- copy one day's mcap / J3 to an external drive and verify (never deletes automatically)
  3. Upload    -- upload to IBM COS bucket aeb-replay-upload (all or some; shows the total size first,
                  warns about duplicates)
  4. Settings  -- data folder, drive, COS keys, etc. (for setting up colleagues' machines)

依赖：Python3 + PyQt5 + rclone（rclone 仅"备份/上传"用到）
高低速无法从文件自动判断，用"分界时间 + 手动微调"。
全程无自动删除；删除永远是单独按钮 + 二次确认。
Requires Python 3 + PyQt5 + rclone (rclone is only used for Back up / Upload).
High/low speed can't be detected from the files, so it uses a cutoff time plus manual adjustment.
Nothing is ever deleted automatically; deleting is always a separate button with a second confirmation.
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
APP_TITLE_ZH = "录制数据管理工具"
APP_TITLE_EN = "Recording Data Manager"
APP_TITLE = f"{APP_TITLE_ZH} / {APP_TITLE_EN}"

# ---------------- 版本 / Version ----------------
# 改了功能：把 VERSION 加一，并在 CHANGELOG 最上面加一条（同一个版本号）。
# 工具窗口标题和右下角显示版本；升级后第一次打开会弹出这次的更新内容。
# package.sh 会用  python3 mcap_tool.py --changelog  生成同目录的「CHANGELOG.md」。
# When you change features: bump VERSION and add an entry with the same version at the top of
# CHANGELOG. The version is shown in the window title and the bottom-right corner; the first launch
# after an upgrade pops up what changed. package.sh runs  python3 mcap_tool.py --changelog  to
# generate CHANGELOG.md in this folder.
VERSION = "1.3.0"
# (版本, 日期, [(中文, English), ...])，新的在最上面
# (version, date, [(Chinese, English), ...]), newest first
CHANGELOG = [
    ("1.3.0", "2026-11-30", [
        ("「③ 上传云端」扫描时，除了本机数据目录，也会扫描插着的移动硬盘 / U 盘根目录里"
         "同名的当天文件夹（如 EU2-20261127Highspeed）。数据已经备份到硬盘、本机删掉了，"
         "也能直接从硬盘上传，不用再拷回电脑。",
         "\"③ Upload\" now scans not only the local data folder but also same-named day folders "
         "(e.g. EU2-20261127Highspeed) in the root of any plugged-in external drive / USB stick. "
         "If the data was backed up to a drive and deleted locally, you can upload it straight "
         "from the drive without copying it back."),
        ("上传列表新增「来源」列（本机 / 硬盘名）。本机和硬盘都有的同一段只传一份，优先用本机的。",
         "The upload list has a new \"Source\" column (local / drive name). A recording that exists "
         "both locally and on a drive is uploaded only once, preferring the local copy."),
        ("上传和校验只认当天文件夹第一层的录制，以及每段视频文件夹里直接放着的文件（camera.mp4），"
         "不会把套在文件夹里的其他录制副本一起传上去。",
         "Upload and verification only include recordings at the top level of the day folder and "
         "the files directly inside each recording's video folder (camera.mp4); other recording "
         "copies nested inside folders are no longer uploaded along with them."),
        ("上传用的是扫描时的日期和速度：扫描后再改日期/速度，会提示先重新扫描，避免传错文件夹。",
         "Uploads use the date and speed from the scan: if you change the date/speed after "
         "scanning, you are asked to rescan first, so nothing goes into the wrong folder."),
        ("窗口标题和右下角显示版本号；点「更新记录」可查看历次更新；升级后第一次打开会提示更新内容。",
         "The window title and the bottom-right corner show the version number; click "
         "\"Changelog\" to see all updates; the first launch after an upgrade shows what changed."),
    ]),
    ("1.2.0", "2026-11-29", [
        ("识别新版 XMT 文件名里的「_数字」后缀（如 mcapWriter_record_20261128-144622_2.mcap，"
         "视频文件夹同名也带后缀），整理、备份、上传都能认出来。「（复件）」等手动副本仍然不认。",
         "Recognizes the numeric \"_N\" suffix in new XMT file names (e.g. "
         "mcapWriter_record_20261128-144622_2.mcap; the video folder has the same suffix) in "
         "Organize, Back up and Upload. Manual copies such as \"（复件）\" (copy) are still ignored."),
    ]),
    ("1.1.0", "2026-11-07", [
        ("修复 12 处问题：判断文件是否还在录制更保守（宁可跳过也不误移）、整理按扫描时的结果执行、"
         "备份/上传任务不会重复启动、云端去重按整段（mcap + 视频）的所有文件比对等。",
         "Fixed 12 issues: more conservative detection of files still being recorded (skip rather "
         "than move by mistake), Organize acts on the scan results, Back up / Upload jobs can't be "
         "started twice, cloud de-duplication compares all files of a recording (mcap + video), "
         "and more."),
    ]),
    ("1.0.0", "2026-11-06", [
        ("第一个版本：① 整理（按高低速归入当天文件夹）② 备份硬盘（复制 + 校验）"
         "③ 上传云端（勾选、查重复、显示总大小）④ 设置。",
         "First version: ① Organize (sort into day folders by high/low speed) ② Back up "
         "(copy + verify) ③ Upload (select, check duplicates, show total size) ④ Settings."),
    ]),
]


def _vtuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")) or (0,)


def changelog_markdown():
    lines = [f"# {APP_TITLE_ZH} · 更新记录 / {APP_TITLE_EN} · Changelog", "",
             f"当前版本：**v{VERSION}**。工具窗口标题和右下角会显示版本号，"
             "点右下角「更新记录」可以在工具里看到同样的内容。", "",
             f"Current version: **v{VERSION}**. The version number is shown in the window title and "
             "the bottom-right corner; click \"更新记录 / Changelog\" there to see the same content "
             "inside the tool.", "",
             "本文件由 `python3 mcap_tool.py --changelog` 生成（package.sh 会自动更新），"
             "改更新记录请改 mcap_tool.py 开头的 CHANGELOG。", "",
             "This file is generated by `python3 mcap_tool.py --changelog` (package.sh regenerates "
             "it automatically); to change it, edit CHANGELOG at the top of mcap_tool.py.", ""]
    for ver, date, items in CHANGELOG:
        lines.append(f"## v{ver} ({date})")
        for zh, en in items:
            lines += [f"- {zh}", "", f"  {en}", ""]
    return "\n".join(lines)


# ---------------- 配置 / Config ----------------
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
                              # version at last launch, used to show what's new after an upgrade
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
        # Be tolerant: the file may have been broken by hand (top level not an object, wrong types)
        if isinstance(saved, dict):
            for k, v in saved.items():
                if k not in cfg:
                    continue  # 忽略未知键 / ignore unknown keys
                if isinstance(cfg[k], dict):
                    if isinstance(v, dict):
                        for kk, vv in v.items():
                            if kk in cfg[k] and not isinstance(vv, (dict, list)):
                                cfg[k][kk] = str(vv)  # 标量统一成字符串 / store scalars as strings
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


# ---------------- 命名规则 / Naming rules ----------------
# 新版 XMT 会在时间后面加 _数字（如 mcapWriter_record_20261128-144622_2.mcap，
# 视频文件夹同名也带后缀），后缀算作录制名的一部分；「（复件）」等手动副本不认。
# New XMT versions append _<number> after the time (the video folder gets the same suffix); the
# suffix is part of the recording name. Manual copies such as "（复件）" are not recognized.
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
    # 云端惯例：Highspeed 大写 H，lowspeed 小写 l / cloud convention: capital H, lowercase l
    suff = "Highspeed" if speed == "high" else "lowspeed"
    return f"{cfg['day_prefix']}-{date}{suff}"


def removable_roots(cfg):
    """现在插着的移动硬盘 / U 盘（挂载点），外加设置里填的「移动硬盘目录」。
    Currently plugged-in external drives / USB sticks (mount points), plus the external drive
    folder set in Settings."""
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


# 「来源」列里本机的名字（只在内存里用，不写入文件）
# Label for this computer in the "Source" column (in memory only, never saved)
LOCAL_SRC = "本机 / Local"


def drive_label(root):
    name = os.path.basename(root.rstrip("/\\"))
    return name or root.rstrip("/\\")


def drive_day_folder(cfg, root, date, speed):
    """硬盘上的当天文件夹：和本机同名（如 EU2-20261127Highspeed），不区分大小写。没有返回 None。
    The day folder on a drive: same name as locally (e.g. EU2-20261127Highspeed), case-insensitive.
    Returns None if there is none."""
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


# ---------------- 扫描 / Scanning ----------------
def find_video(folder):
    try:
        for x in sorted(os.listdir(folder)):
            if x.lower().endswith(VIDEO_EXT):
                return os.path.join(folder, x)
    except OSError:
        pass
    return None


def scan_mcap(folder, date):
    """在 folder 里找当天的 mcap 录制（.mcap + 同名文件夹）。返回记录列表。
    Find the day's mcap recordings (.mcap + same-named folder) in folder. Returns a list of records.
    status 的值（"完整" 等）在别处被比较，不要改；界面显示用 status_text()。
    The status values ("完整" etc.) are compared elsewhere, don't change them; the UI uses status_text()."""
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
    """在 folder 里找当天的 J3 .pack 文件。 / Find the day's J3 .pack files in folder."""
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


# 状态值（内部比较用，保持不变）→ 界面显示的中英文字
# Status values (compared internally, keep unchanged) -> bilingual display text
STATUS_TEXT = {
    "完整": "完整 / OK",
    "缺文件夹": "缺文件夹 / no folder",
    "缺视频": "缺视频 / no video",
    "视频0字节": "视频0字节 / video 0 bytes",
    "mcap0字节": "mcap0字节 / mcap 0 bytes",
    "0字节": "0字节 / 0 bytes",
}
# 云端状态值（同上，只改显示） / Cloud status values (same: only the display changes)
CLOUD_TEXT = {"已存在": "已存在 / exists", "新": "新 / new", "部分": "部分 / partial"}


def status_text(st):
    return STATUS_TEXT.get(st, st)


def cloud_text(c):
    return CLOUD_TEXT.get(c, c)


def open_files_set(paths, recent_seconds=120):
    """找出可能正在被写入（录制中）的文件。

    返回 (opened_set, authoritative)：
      - 有 lsof 时用 lsof（权威），authoritative=True；
      - 无 lsof / lsof 出错 / 超时时，退回“最近 recent_seconds 秒内被修改过”
        的保守判断，authoritative=False（调用方应提示用户自行确认）。
    原则：宁可多标记（跳过），绝不漏标记（误移正在写入的文件）。

    Find files that may still be being written (recording in progress).
    Returns (opened_set, authoritative):
      - with lsof: use lsof (authoritative), authoritative=True;
      - without lsof / on lsof error / timeout: fall back to the conservative "modified within the
        last recent_seconds seconds" check, authoritative=False (the caller should ask the user to
        confirm).
    Rule: better to flag too much (skip) than to miss one (and move a file that is being written).
    """
    if not paths:
        return set(), True

    def recent_set():
        # 跨平台兜底：最近修改过的文件很可能还在写入
        # Cross-platform fallback: recently modified files are probably still being written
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
        # lsof failed/timed out: fall back to the conservative heuristic, marked non-authoritative
        return recent_set(), False


# ================= 通用：命令运行面板 / Common: command runner panel =================
class Runner(QtWidgets.QGroupBox):
    """一个日志框 + 进度条，顺序执行若干外部命令（rclone 等），实时显示。
    A log box + progress bar that runs external commands (rclone etc.) one after another, live."""
    finished_all = QtCore.pyqtSignal(bool)  # 全部成功=True / True if everything succeeded

    def __init__(self, title="执行进度 / Progress"):
        super().__init__(title)
        v = QtWidgets.QVBoxLayout(self)
        hb = QtWidgets.QHBoxLayout()
        self.bar = QtWidgets.QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        hb.addWidget(self.bar, 1)
        self.stop_btn = QtWidgets.QPushButton("⏹ 停止 / Stop")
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
        """cmds: [(label, argv_list), ...]。已有任务在跑时忽略，返回 False。
        Ignored (returns False) while another job is running."""
        if self._proc is not None:
            self.append("⚠ 已有任务在执行，忽略本次请求。 / A job is already running; request ignored.")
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
        self.append("\n⏹ 用户已停止 / Stopped by user")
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
        # Advance only once per command (finished and errorOccurred may both fire)
        if getattr(self, "_advanced", True):
            return
        self._advanced = True
        self._proc = None
        self._next()

    def _on_error(self, err):
        if err == QtCore.QProcess.FailedToStart:
            self.append("❌ 无法启动命令：找不到或无法执行（请检查设置页的 rclone 路径/权限）。\n"
                        "   Could not start the command: not found or not executable "
                        "(check the rclone path/permissions in Settings).")
            self._ok = False
            self._advance()   # 启动失败不会触发 finished，这里手动收尾，避免卡死
            # (a failed start never emits finished, so wrap up here to avoid hanging)
        # 其它错误（Crashed 等）由 finished 收尾 / other errors (Crashed etc.) end in finished

    def _on_finished(self, code, _status):
        self.append(f"[退出码 / exit code {code}]")
        if code != 0:
            self._ok = False
        self._advance()

    def append(self, text):
        self.log.appendPlainText(text)
        self.log.verticalScrollBar().setValue(
            self.log.verticalScrollBar().maximum())


# ================= 标签1：整理 / Tab 1: Organize =================
class OrganizeTab(QtWidgets.QWidget):
    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self.records = []
        self._scan_date = None   # 扫描时的日期快照（执行整理用它，而非实时控件值）/ date at scan time, used when organizing
        self._scan_kind = None   # 扫描时的类型快照 / data type at scan time
        self._build()

    def _build(self):
        v = QtWidgets.QVBoxLayout(self)

        top = QtWidgets.QHBoxLayout()
        top.addWidget(QtWidgets.QLabel("数据类型 / Type："))
        self.kind = QtWidgets.QComboBox()
        self.kind.addItems(["mcap", "J3"])
        top.addWidget(self.kind)
        top.addWidget(QtWidgets.QLabel("  日期 / Date："))
        self.date = QtWidgets.QLineEdit(today_str())
        self.date.setMaximumWidth(110)
        top.addWidget(self.date)
        top.addStretch(1)
        v.addLayout(top)
        # 中英文字较长，归类控件放到第二行，避免窗口过宽
        # Bilingual labels are longer, so the sort controls go on a second row to keep the window narrow
        top = QtWidgets.QHBoxLayout()
        top.addWidget(QtWidgets.QLabel("归类 / Sort："))
        self.mode = QtWidgets.QComboBox()
        # 选项按序号判断（0=按分界时间，1=全天低速，2=全天高速），不比较文字
        # Options are checked by index (0=by cutoff, 1=all day low, 2=all day high), not by text
        self.mode.addItems(["按分界时间 / By cutoff", "全天低速 / All day low", "全天高速 / All day high"])
        self.mode.setToolTip("某天只有一种速度时，直接选“全天低速”或“全天高速”\n"
                             "If a day has only one speed, just pick \"All day low\" or \"All day high\".")
        self.mode.currentIndexChanged.connect(self._mode_changed)
        top.addWidget(self.mode)
        self.cut = QtWidgets.QLineEdit("15:50")
        self.cut.setMaximumWidth(64)
        self.cut.setToolTip("分界时间：早于=一类，晚于=另一类（仅“按分界时间”时生效）\n"
                            "Cutoff time: earlier = one speed, later = the other (only with \"By cutoff\").")
        top.addWidget(self.cut)
        self.before_low = QtWidgets.QComboBox()
        self.before_low.addItems(["分界前=低速 / Before=low", "分界前=高速 / Before=high"])
        top.addWidget(self.before_low)
        scan_btn = QtWidgets.QPushButton("🔍 扫描 / Scan")
        scan_btn.setObjectName("primary")
        scan_btn.clicked.connect(self.scan)
        top.addWidget(scan_btn)
        top.addStretch(1)
        v.addLayout(top)

        quick = QtWidgets.QHBoxLayout()
        b_all_low = QtWidgets.QPushButton("全部设为低速 / Set all low")
        b_all_high = QtWidgets.QPushButton("全部设为高速 / Set all high")
        b_apply_cut = QtWidgets.QPushButton("按归类方式重设 / Re-apply sort")
        b_all_low.clicked.connect(lambda: self.set_all("low"))
        b_all_high.clicked.connect(lambda: self.set_all("high"))
        b_apply_cut.clicked.connect(self.apply_cut)
        for b in (b_apply_cut, b_all_low, b_all_high):
            quick.addWidget(b)
        quick.addStretch(1)
        v.addLayout(quick)
        self._mode_changed()

        self.hint = QtWidgets.QLabel(
            "选类型/日期 → 扫描 → 核对每行归高速还是低速（可改）→ 预览 → 执行整理。正在录制的文件会自动跳过。\n"
            "Pick type/date → Scan → check whether each row goes to high or low speed (editable) → "
            "Preview → Organize. Files still being recorded are skipped automatically.")
        self.hint.setObjectName("hint")
        self.hint.setWordWrap(True)
        v.addWidget(self.hint)

        self.table = QtWidgets.QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["录制 / Recording", "时间 / Time", "大小 / Size", "状态 / Status", "归类 / Speed"])
        self.table.horizontalHeader().setSectionResizeMode(0, QtWidgets.QHeaderView.Stretch)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        v.addWidget(self.table, 1)

        bottom = QtWidgets.QHBoxLayout()
        self.stat = QtWidgets.QLabel("—")
        self.stat.setObjectName("pill")
        bottom.addWidget(self.stat)
        bottom.addStretch(1)
        prev = QtWidgets.QPushButton("👁 预览 / Preview")
        prev.clicked.connect(self.preview)
        go = QtWidgets.QPushButton("✅ 执行整理 / Organize")
        go.setObjectName("primary")
        go.clicked.connect(self.execute)
        bottom.addWidget(prev)
        bottom.addWidget(go)
        v.addLayout(bottom)

    def _cut_num(self):
        # 容错：全角冒号／点也当分隔符；校验 0-23:0-59
        # Tolerant: full-width colon / dot also count as separators; validate 0-23:0-59
        raw = self.cut.text().strip().replace("：", ":").replace("．", ":").replace(".", ":")
        m = re.match(r"^(\d{1,2}):(\d{2})$", raw)
        if not m:
            return None
        h, mi = int(m.group(1)), int(m.group(2))
        if h > 23 or mi > 59:
            return None
        return h * 10000 + mi * 100

    def _mode_changed(self, *_):
        by_time = self.mode.currentIndex() == 0   # 按分界时间 / by cutoff
        self.cut.setEnabled(by_time)
        self.before_low.setEnabled(by_time)

    def _speed_by_cut(self, tnum):
        mode = self.mode.currentIndex()
        if mode == 1:   # 全天低速 / all day low
            return "low"
        if mode == 2:   # 全天高速 / all day high
            return "high"
        cut = self._cut_num()
        if cut is None:
            return "low"
        before = tnum < cut
        if self.before_low.currentIndex() == 0:   # 分界前=低速 / before cutoff = low
            return "low" if before else "high"
        return "high" if before else "low"

    def scan(self):
        date = self.date.text().strip()
        if not re.fullmatch(r"\d{8}", date):
            QtWidgets.QMessageBox.warning(self, "日期错误 / Invalid date",
                "请输入 8 位日期，例如 20261106\nPlease enter an 8-digit date, e.g. 20261106")
            return
        if self.mode.currentIndex() == 0 and self._cut_num() is None:   # 按分界时间 / by cutoff
            QtWidgets.QMessageBox.warning(self, "分界时间无效 / Invalid cutoff time",
                "请输入有效的分界时间，格式 HH:MM（时 0-23，分 0-59），例如 15:50。\n"
                "Please enter a valid cutoff time as HH:MM (hour 0-23, minute 0-59), e.g. 15:50.")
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
        self._scan_date = date          # 快照：执行整理以此为准，不读实时控件 / snapshot used when organizing
        self._scan_kind = kind
        self._fill()
        if not recs:
            QtWidgets.QMessageBox.information(self, "无数据 / No data",
                f"{date} 当天在源目录没有找到{kind}数据。\n"
                f"No {kind} data for {date} found in the source folder.")
        elif not authoritative:
            QtWidgets.QMessageBox.warning(self, "无法精确检测录制中文件 / Can't reliably detect recording",
                "本机没有 lsof（或检测失败），已改用“最近修改时间”粗略判断：\n"
                "最近约 2 分钟内被修改过的文件会被当作“可能录制中”而跳过。\n\n"
                "⚠ 请自行确认当天录制已经停止，再执行整理，以免移动正在写入的文件。\n\n"
                "This machine has no lsof (or the check failed), so a rough \"recently modified\" "
                "check is used instead:\n"
                "files modified within about the last 2 minutes are treated as \"possibly recording\" "
                "and skipped.\n\n"
                "⚠ Make sure the day's recording has stopped before organizing, so that no file "
                "still being written gets moved.")

    def _fill(self):
        self.table.setRowCount(len(self.records))
        for i, r in enumerate(self.records):
            self._set(i, 0, r["base"])
            self._set(i, 1, r["time"] + (" ⏺录制中 / recording" if r.get("recording") else ""))
            self._set(i, 2, human(r["size"]))
            st = r["status"]
            self._set(i, 3, status_text(st))
            combo = QtWidgets.QComboBox()
            combo.addItems(["低速 / low", "高速 / high"])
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
        if self.mode.currentIndex() == 0 and self._cut_num() is None:   # 按分界时间 / by cutoff
            QtWidgets.QMessageBox.warning(self, "分界时间无效 / Invalid cutoff time",
                "请输入有效的分界时间，格式 HH:MM（时 0-23，分 0-59），例如 15:50。\n"
                "Please enter a valid cutoff time as HH:MM (hour 0-23, minute 0-59), e.g. 15:50.")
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
        self.stat.setText(f"可整理 {len(mv)} | 低速 {low} | 高速 {high} | 录制中(跳过) {rec} | 异常 {bad}\n"
                          f"Movable {len(mv)} | Low {low} | High {high} | "
                          f"Recording (skipped) {rec} | Issues {bad}")

    def _check_fresh(self):
        """日期/类型被改过但没重新扫描时，拦住后续操作，避免移进错误文件夹。
        Block further actions if date/type changed without a rescan, so nothing goes to a wrong folder."""
        if (self.date.text().strip() != self._scan_date or
                self.kind.currentText() != self._scan_kind):
            QtWidgets.QMessageBox.warning(self, "请重新扫描 / Please rescan",
                "日期或数据类型已改动，但尚未重新扫描。\n"
                "请先点“🔍 扫描”再预览/执行，以免移动到错误的文件夹。\n\n"
                "The date or data type changed but you haven't rescanned.\n"
                "Click \"🔍 扫描 / Scan\" before Preview/Organize so nothing is moved into the wrong folder.")
            return False
        return True

    def _dst_for(self, r, date):
        # 以记录自带的 kind 决定目标目录（更稳，不受实时控件影响）
        # Use the record's own kind for the target (more robust, unaffected by the live widgets)
        if r["kind"] == "mcap":
            return local_day_folder(self.cfg, date, r["speed"])
        return local_j3_day_folder(self.cfg, date, r["speed"])

    def preview(self):
        lines = self._plan_text()
        if lines is None:
            return
        QtWidgets.QMessageBox.information(self, "预览（尚未移动）/ Preview (nothing moved yet)", lines)

    def _plan_text(self):
        mv = self._movable()
        if not mv:
            QtWidgets.QMessageBox.information(self, "没有可整理的 / Nothing to organize",
                "先扫描，且需有非录制中的数据。\nScan first; there must be data that isn't being recorded.")
            return None
        if not self._check_fresh():
            return None
        date = self._scan_date
        lines = []
        for r in mv:
            dst = self._dst_for(r, date)
            tag = "" if r["status"] == "完整" else f"  ⚠{status_text(r['status'])}"
            lines.append(f"{r['base']}  →  {os.path.basename(dst)}/{tag}")
        return "\n".join(lines)

    def execute(self):
        mv = self._movable()
        if not mv:
            QtWidgets.QMessageBox.information(self, "没有可整理的 / Nothing to organize",
                                              "先扫描。\nScan first.")
            return
        if not self._check_fresh():
            return
        date = self._scan_date
        bad = [r for r in mv if r["status"] != "完整"]
        msg = (f"将移动 {len(mv)} 段到 {date} 的当天文件夹。\n"
               f"Will move {len(mv)} recording(s) into the day folders for {date}.\n")
        if bad:
            msg += (f"\n其中 {len(bad)} 段异常（缺视频/0字节等），仍会移动它们的现有文件。\n"
                    f"{len(bad)} of them have issues (missing video, 0 bytes, etc.); "
                    "their existing files will still be moved.\n")
        msg += ("\n确认执行？（移动操作，原位置文件会移走）\n"
                "Go ahead? (Files are moved away from their current location.)")
        if QtWidgets.QMessageBox.question(self, "确认整理 / Confirm organize", msg) != QtWidgets.QMessageBox.Yes:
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
                        # 重复：每次问我 / duplicate: ask every time
                        ans = QtWidgets.QMessageBox.question(
                            self, "目标已存在 / Target exists",
                            f"{os.path.basename(target)} 已在 {os.path.basename(dst)} 中。\n覆盖？（否=跳过该项）\n\n"
                            f"{os.path.basename(target)} already exists in {os.path.basename(dst)}.\n"
                            "Overwrite? (No = skip this item)",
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
        report = (f"完成：移动 {moved} 段，跳过 {skipped} 项。\n"
                  f"Done: moved {moved} recording(s), skipped {skipped} item(s).")
        if errors:
            report += "\n\n错误 / Errors:\n" + "\n".join(errors[:10])
        QtWidgets.QMessageBox.information(self, "整理结果 / Organize result", report)
        self.scan()


# ================= 标签2：备份硬盘 / Tab 2: Back up =================
class BackupTab(QtWidgets.QWidget):
    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self._build()

    def _build(self):
        v = QtWidgets.QVBoxLayout(self)
        top = QtWidgets.QHBoxLayout()
        top.addWidget(QtWidgets.QLabel("数据类型 / Type："))
        self.kind = QtWidgets.QComboBox()
        self.kind.addItems(["mcap", "J3"])
        top.addWidget(self.kind)
        top.addWidget(QtWidgets.QLabel("  日期 / Date："))
        self.date = QtWidgets.QLineEdit(today_str())
        self.date.setMaximumWidth(110)
        top.addWidget(self.date)
        top.addWidget(QtWidgets.QLabel("  速度 / Speed："))
        self.speed = QtWidgets.QComboBox()
        self.speed.addItems(["两者都 / Both", "仅低速 / Low only", "仅高速 / High only"])
        top.addWidget(self.speed)
        top.addStretch(1)
        v.addLayout(top)

        drow = QtWidgets.QHBoxLayout()
        drow.addWidget(QtWidgets.QLabel("移动硬盘目录 / External drive folder："))
        self.drive = QtWidgets.QLineEdit(self.cfg.get("drive_dir", ""))
        drow.addWidget(self.drive, 1)
        det = QtWidgets.QPushButton("检测 / Detect")
        det.clicked.connect(self.detect_drive)
        br = QtWidgets.QPushButton("浏览… / Browse…")
        br.clicked.connect(self.browse_drive)
        drow.addWidget(det)
        drow.addWidget(br)
        v.addLayout(drow)

        self.hint = QtWidgets.QLabel(
            "复制到硬盘 → sha256 逐个校验。不会自动删除本地。重复文件会逐个问你。\n"
            "Copy to the drive → verify each file with sha256. Local data is never deleted "
            "automatically. You are asked about each duplicate file.")
        self.hint.setObjectName("hint")
        self.hint.setWordWrap(True)
        v.addWidget(self.hint)

        btns = QtWidgets.QHBoxLayout()
        # 中英文太长，括号里的说明放到提示里 / details moved to the tooltip to keep the row narrow
        chk = QtWidgets.QPushButton("① 预检 / Pre-check")
        chk.setToolTip("预检：算大小 / 查空间 / 查重复\n"
                       "Pre-check: compute the total size, check free space on the drive, check for duplicates")
        chk.clicked.connect(self.precheck)
        go = QtWidgets.QPushButton("② 复制 + 校验 / Copy + verify")
        go.setObjectName("primary")
        go.clicked.connect(self.run_backup)
        btns.addWidget(chk)
        btns.addWidget(go)
        self.deep = QtWidgets.QCheckBox("深度校验(sha256,慢) / Deep verify")
        self.deep.setToolTip("逐文件算哈希比对；不勾=按大小快速校验（新文件在复制时已自动校验完整性）\n"
                             "Deep verify (sha256, slow): compare hashes file by file; "
                             "unchecked = quick check by size "
                             "(new files are already integrity-checked while copying)")
        btns.addWidget(self.deep)
        btns.addStretch(1)
        v.addLayout(btns)

        self.runner = Runner("进度 / Progress")
        self.runner.finished_all.connect(self._done)  # 只连一次 / connect only once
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
                QtWidgets.QMessageBox.information(self, "检测到多个 / Several found",
                    "检测到 / Found:\n" + "\n".join(found) +
                    "\n\n已填入第一个，可手动改。\nThe first one was filled in; you can change it.")
        else:
            QtWidgets.QMessageBox.warning(self, "未检测到 / None found",
                f"{base} 下没发现已挂载的硬盘。\nNo mounted drive found under {base}.")

    def browse_drive(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, "选择硬盘目录 / Choose drive folder", self.drive.text() or "/media")
        if d:
            self.drive.setText(d)

    def _sources(self):
        """返回 [(本地源目录, 硬盘目标目录)]。 / Returns [(local source folder, target folder on the drive)]."""
        date = self.date.text().strip()
        drive = self.drive.text().strip()
        # 按序号：0=两者都，1=仅低速，2=仅高速 / by index: 0=both, 1=low only, 2=high only
        speeds = [["low", "high"], ["low"], ["high"]][self.speed.currentIndex()]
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
            QtWidgets.QMessageBox.warning(self, "日期错误 / Invalid date", "8 位日期 / Use an 8-digit date")
            return
        if not drive or not os.path.isdir(drive):
            QtWidgets.QMessageBox.warning(self, "硬盘无效 / Invalid drive",
                "请先检测/选择有效的硬盘目录。\nDetect or choose a valid drive folder first.")
            return
        pairs = self._sources()
        if not pairs:
            QtWidgets.QMessageBox.information(self, "无源数据 / No source data",
                "该日期/速度在本地没有对应文件夹。\nNo local folder for this date/speed.")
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
        msg = ["将备份 / Will back up:"]
        for s, d in pairs:
            msg.append(f"  {os.path.basename(s)}  ({human(self._dir_size(s))})  →  {d}")
        msg.append(f"\n总大小 / Total size：{human(total)}")
        msg.append(f"硬盘可用 / Free on drive：{human(free)}  "
                   f"{'✅ 够 / enough' if free > total else '❌ 不够！/ not enough!'}")
        if dup:
            msg.append(f"⚠ 硬盘上已存在 {dup} 个同名目标目录（复制时重复文件会逐个问你）\n"
                       f"   {dup} target folder(s) with the same name already exist on the drive "
                       "(you will be asked about duplicate files while copying)")
        QtWidgets.QMessageBox.information(self, "预检结果 / Pre-check result", "\n".join(msg))

    def run_backup(self):
        if self.runner.busy():
            QtWidgets.QMessageBox.information(self, "正在执行 / Busy",
                "当前还有任务在跑，请等它完成或点“⏹ 停止”。\n"
                "A job is still running; wait for it to finish or click \"⏹ 停止 / Stop\".")
            return
        date = self.date.text().strip()
        drive = self.drive.text().strip()
        if not re.fullmatch(r"\d{8}", date):
            QtWidgets.QMessageBox.warning(self, "日期错误 / Invalid date",
                "请输入 8 位日期，例如 20261106\nPlease enter an 8-digit date, e.g. 20261106")
            return
        if not drive or not os.path.isdir(drive):
            QtWidgets.QMessageBox.warning(self, "硬盘无效 / Invalid drive",
                "请先检测/选择有效硬盘目录。\nDetect or choose a valid drive folder first.")
            return
        pairs = self._sources()
        if not pairs:
            QtWidgets.QMessageBox.information(self, "无源数据 / No source data",
                "没有对应文件夹。\nNo matching folder.")
            return
        total = sum(self._dir_size(s) for s, _ in pairs)
        try:
            free = shutil.disk_usage(drive).free
        except OSError:
            free = 0
        if free < total:
            QtWidgets.QMessageBox.critical(self, "空间不足 / Not enough space",
                f"需要 {human(total)}，硬盘只剩 {human(free)}。已中止。\n"
                f"Need {human(total)}, but only {human(free)} is free on the drive. Aborted.")
            return
        if QtWidgets.QMessageBox.question(self, "确认备份 / Confirm backup",
                f"复制 {human(total)} 到硬盘并校验（不删本地）。继续？\n"
                f"Copy {human(total)} to the drive and verify (local data is kept). Continue?") != QtWidgets.QMessageBox.Yes:
            return
        # 去重检测（按大小，只 stat 不读内容）/ duplicate check (by size, stat only, no reading)
        existing, existing_sz = self._existing_on_drive(pairs)
        overwrite = False
        if existing:
            ans = QtWidgets.QMessageBox.question(self, "发现硬盘已有 / Already on drive",
                f"硬盘上已存在 {existing} 个同名同大小的文件（共 {human(existing_sz)}）。\n\n"
                "是=覆盖重传，否=跳过只传新的，取消=停止。\n\n"
                f"{existing} file(s) with the same name and size already exist on the drive "
                f"({human(existing_sz)} in total).\n\n"
                "Yes = overwrite and copy again, No = skip them and copy only new files, Cancel = stop.",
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
            cmds.append((f"复制 / Copy {os.path.basename(s)}", copy_args))
            check_args = [r, "check", s + "/", d + "/", "--one-way"]
            if not deep:
                check_args.append("--size-only")
            cmds.append((f"校验 / Verify {os.path.basename(s)}" + ("(sha256)" if deep else "(大小 / size)"), check_args))
        self.runner.run(cmds)

    def _existing_on_drive(self, pairs):
        """硬盘上已存在(同名同大小)的文件数与总大小，只做 stat 不读内容（快）。
        Count and total size of files already on the drive (same name and size); stat only (fast)."""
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
        method_en = "file-by-file sha256" if deep else "file size"
        if ok:
            extra = "" if deep else (
                "\n（大小校验：复制过程中 rclone 已对每个新文件做完整性校验；"
                "若要逐字节确认，可勾选“深度校验”重跑。）")
            extra_en = "" if deep else (
                "\n(Size check: rclone already verified each new file's integrity while copying; "
                "to confirm byte by byte, tick \"Deep verify\" and run again.)")
            QtWidgets.QMessageBox.information(self, "完成 / Done",
                f"✅ 复制完成，并已{method}校验通过。本地未删除。{extra}\n"
                "如需释放空间，请手动删除（工具不自动删）。\n\n"
                f"✅ Copy finished and verified by {method_en}. Local data was not deleted.{extra_en}\n"
                "To free up space, delete it manually (the tool never deletes automatically).")
        else:
            QtWidgets.QMessageBox.warning(self, "有问题 / Problems",
                "⚠ 复制或校验未完全通过，请看日志。本地未受影响。\n"
                "⚠ Copy or verification did not fully pass; see the log. Local data is untouched.")


# ================= 标签3：上传云端 / Tab 3: Upload =================
class UploadTab(QtWidgets.QWidget):
    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self.records = []
        self.scanned = None   # 扫描时的 (日期, 速度)；上传按这个传，防止扫描后改了日期传错文件夹
        # (date, speed) at scan time; uploads use it so a later date change can't hit the wrong folder
        self._build()

    def _build(self):
        v = QtWidgets.QVBoxLayout(self)
        top = QtWidgets.QHBoxLayout()
        top.addWidget(QtWidgets.QLabel("日期 / Date："))
        self.date = QtWidgets.QLineEdit(today_str())
        self.date.setMaximumWidth(110)
        top.addWidget(self.date)
        top.addWidget(QtWidgets.QLabel("  速度 / Speed："))
        self.speed = QtWidgets.QComboBox()
        self.speed.addItems(["低速 / lowspeed", "高速 / Highspeed"])
        top.addWidget(self.speed)
        scan = QtWidgets.QPushButton("🔍 扫描（本机 + 硬盘）/ Scan")
        scan.setToolTip("扫描本机和插着的移动硬盘 / U 盘\nScan this computer and plugged-in external drives / USB sticks")
        scan.clicked.connect(self.scan)
        top.addWidget(scan)
        top.addStretch(1)
        v.addLayout(top)

        self.hint = QtWidgets.QLabel(
            "扫描本机和插着的移动硬盘 / U 盘里该天该速度的录制（两边都有的只算一次，优先用本机的）"
            "→ 勾选要传的（默认全选）→ 检查云端是否已存在（去重）→ 显示总大小 → 上传。\n"
            "Scan this computer and any plugged-in external drive / USB stick for that day and speed "
            "(a recording found in both places counts once, preferring the local copy) → tick what to "
            "upload (all by default) → check whether it is already in the cloud → see the total size → Upload.")
        self.hint.setObjectName("hint")
        self.hint.setWordWrap(True)
        v.addWidget(self.hint)

        self.where = QtWidgets.QLabel("还没扫描。 / Not scanned yet.")
        self.where.setWordWrap(True)
        self.where.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        v.addWidget(self.where)

        selrow = QtWidgets.QHBoxLayout()
        b_all = QtWidgets.QPushButton("全选 / All")
        b_none = QtWidgets.QPushButton("全不选 / None")
        b_all.clicked.connect(lambda: self._check_all(True))
        b_none.clicked.connect(lambda: self._check_all(False))
        selrow.addWidget(b_all)
        selrow.addWidget(b_none)
        selrow.addStretch(1)
        v.addLayout(selrow)

        self.table = QtWidgets.QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["传 / Up", "录制 / Recording", "时间 / Time", "大小 / Size", "来源 / Source", "云端 / Cloud"])
        self.table.horizontalHeader().setSectionResizeMode(1, QtWidgets.QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(4, QtWidgets.QHeaderView.ResizeToContents)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        v.addWidget(self.table, 1)

        brow = QtWidgets.QHBoxLayout()
        self.stat = QtWidgets.QLabel("—")
        self.stat.setObjectName("pill")
        brow.addWidget(self.stat)
        brow.addStretch(1)
        ck = QtWidgets.QPushButton("① 查云端重复 + 算总大小 / Check cloud + total size")
        ck.clicked.connect(self.check_cloud)
        up = QtWidgets.QPushButton("② 上传 / Upload")
        up.setObjectName("primary")
        up.clicked.connect(self.upload)
        brow.addWidget(ck)
        brow.addWidget(up)
        v.addLayout(brow)

        self.runner = Runner("上传进度 / Upload progress")
        self.runner.finished_all.connect(self._done)  # 只连一次 / connect only once
        v.addWidget(self.runner, 1)

    def _speed(self):
        return "low" if self.speed.currentIndex() == 0 else "high"

    def _sources(self, date, speed):
        """要扫描的地方：[(来源名, 当天文件夹或 None)]。第一个是本机，后面是每个插着的硬盘。
        Places to scan: [(source label, day folder or None)]. First this computer, then each plugged-in drive."""
        local = local_day_folder(self.cfg, date, speed)
        out = [(LOCAL_SRC, local)]
        seen = {os.path.realpath(local)}
        for root in removable_roots(self.cfg):
            f = drive_day_folder(self.cfg, root, date, speed)
            if f and os.path.realpath(f) in seen:
                continue   # 数据目录本身就设在这块硬盘上 / the data folder itself is on this drive
            if f:
                seen.add(os.path.realpath(f))
            out.append((f"硬盘 / Drive {drive_label(root)}", f))
        return out

    def scan(self):
        date = self.date.text().strip()
        if not re.fullmatch(r"\d{8}", date):
            QtWidgets.QMessageBox.warning(self, "日期错误 / Invalid date", "8 位日期 / Use an 8-digit date")
            return
        speed = self._speed()
        day_name = os.path.basename(local_day_folder(self.cfg, date, speed))
        by_base = {}
        where = []
        for label, folder in self._sources(date, speed):
            if not folder or not os.path.isdir(folder):
                where.append(f"· {label}：没有 / no {day_name}")
                continue
            recs = scan_mcap(folder, date)
            where.append(f"· {label}：{folder}（{len(recs)} 段 / recordings）")
            for r in recs:
                r.update(src=label, src_dir=folder, also=[])
                cur = by_base.get(r["base"])
                if cur is None:
                    by_base[r["base"]] = r
                elif cur["status"] != "完整" and r["status"] == "完整":
                    r["also"] = cur["also"] + [cur["src"]]   # 先找到的那份不完整，换成完整的这份 / first copy incomplete: use this complete one
                    by_base[r["base"]] = r
                else:
                    cur["also"].append(label)
        if len(where) == 1:
            where.append("· 没检测到移动硬盘 / U 盘 (no external drive / USB stick detected)")
        self.records = sorted(by_base.values(), key=lambda x: (x["tnum"], x["base"]))
        for r in self.records:
            r["checked"] = True
            r["cloud"] = "?"
        self.scanned = (date, speed)
        self.where.setText(f"扫描了 / Scanned {day_name}：\n" + "\n".join(where))
        self._fill()
        if not self.records:
            QtWidgets.QMessageBox.information(self, "无数据 / No data",
                f"本机和硬盘里都没有 {day_name} 的当天录制。\n"
                f"No recordings for {day_name} found on this computer or on any drive.\n\n"
                + "\n".join(where))

    def _scan_still_valid(self):
        """扫描后改了日期/速度：提示重新扫描（上传按扫描时的日期/速度，避免传错文件夹）。
        Date/speed changed after the scan: ask for a rescan (uploads use the scanned date/speed)."""
        if self.scanned and self.scanned != (self.date.text().strip(), self._speed()):
            QtWidgets.QMessageBox.warning(self, "请重新扫描 / Please rescan",
                "扫描之后改了日期或速度，列表还是之前扫描的结果。\n请先点「🔍 扫描」再继续。\n\n"
                "The date or speed changed after scanning; the list still shows the previous scan.\n"
                "Click \"🔍 扫描 / Scan\" before continuing.")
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
            src = r.get("src", LOCAL_SRC)
            if r.get("also"):
                src += f"（{'、'.join(r['also'])} 也有 / also there）"
            self._set(i, 4, src)
            self._set(i, 5, cloud_text(r.get("cloud", "?")))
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
        self.stat.setText(f"选中 {len(sel)} 段 | 总大小 {human(tot)}" + (f" | 云端已存在 {dup}" if dup else "") +
                          f"\nSelected {len(sel)} | Total {human(tot)}" +
                          (f" | Already in cloud {dup}" if dup else ""))

    def _rclone_ok(self):
        r = rclone_bin(self.cfg)
        has_sep = (os.sep in r) or bool(os.altsep and os.altsep in r)
        found = os.path.exists(r) if has_sep else bool(shutil.which(r))
        if not found:
            QtWidgets.QMessageBox.critical(self, "缺 rclone / rclone missing",
                f"找不到 rclone：{r}\n请在设置页填写 rclone 可执行文件的完整路径，或确保它在 PATH 中。\n\n"
                f"rclone not found: {r}\nEnter the full path to the rclone executable in Settings, "
                "or make sure it is on PATH.")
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
        # rclone filter rules: the first matching rule from the top wins; a leading / means the top
        # level of the day folder. From a video folder take only the files directly inside it
        # (camera.mp4) - no subfolders and no .mcap: manual copies once nested other recordings in
        # a video folder, and those must not be uploaded with it.
        out = ["--filter", "- /*/*.mcap"]
        for rec in recs:
            out += ["--filter", f"+ /{rec['base']}.mcap", "--filter", f"+ /{rec['base']}/*"]
        return out + ["--filter", "- **"]

    def _local_fileset(self, r):
        """该段在云端应有的 {相对路径: 大小}（相对云端文件夹根）。
        用于完整去重：.mcap + 同名文件夹下所有文件都在且大小一致才算“已存在”。
        {relative path: size} this recording should have in the cloud (relative to the cloud folder).
        Used for full de-duplication: "已存在" (exists) only if the .mcap and every file in the
        same-named folder are there with the same size."""
        out = {}
        try:
            out[f"{r['base']}.mcap"] = os.path.getsize(r["mcap"])
        except OSError:
            pass
        fold = r.get("folder")
        if fold and os.path.isdir(fold):
            # 和上传规则（_filters）一致：只算视频文件夹里直接放着的、不是 .mcap 的文件
            # Same as the upload rules (_filters): only non-.mcap files directly in the video folder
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
            QtWidgets.QMessageBox.information(self, "未选择 / Nothing selected",
                "先扫描并勾选要传的。\nScan first and tick what to upload.")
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
            QtWidgets.QMessageBox.critical(self, "云端访问失败 / Cloud access failed",
                f"{e}\n检查网络/密钥（设置页）。\nCheck the network/keys (Settings).")
            return
        err = (res.stderr or "").strip()
        cloud_sizes = {}
        if res.returncode != 0:
            low = err.lower()
            if "directory not found" in low or "not found" in low:
                exists_folder = False   # 云端文件夹还不存在 = 全部是“新”，正常情况 / no cloud folder yet = all new, normal
            else:
                QtWidgets.QMessageBox.critical(self, "云端访问失败 / Cloud access failed",
                    f"rclone 退出码 / exit code {res.returncode}：\n{err[:600]}\n\n"
                    "可能是密钥/权限（需 Writer 角色）或网络问题，请到设置页检查。\n"
                    "Probably a key/permission problem (Writer role needed) or a network issue; "
                    "check Settings.")
                return
        else:
            for line in res.stdout.splitlines():
                line = line.rstrip("\n")
                if not line:
                    continue
                path, sep, sz = line.rpartition("||")
                if not sep:   # 没有分隔符，退化为只有路径 / no separator: path only
                    cloud_sizes[line.strip()] = -1
                    continue
                try:
                    cloud_sizes[path.strip()] = int(sz)
                except ValueError:
                    cloud_sizes[path.strip()] = -1
            exists_folder = len(cloud_sizes) > 0
        # 完整去重：一段的所有文件都在且大小一致=已存在；全缺=新；部分缺/大小不符=部分
        # Full de-dup: all files present with same size = exists; none = new; some missing/differ = partial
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
                r_["cloud"] = "部分"   # 部分文件缺失/大小不符 → 需补传 / partly missing → upload the rest
        self._fill()
        sel = self._selected()
        tot = sum(x["size"] for x in sel)
        done = [x for x in sel if x["cloud"] == "已存在"]
        partial = [x for x in sel if x["cloud"] == "部分"]
        new = [x for x in sel if x["cloud"] == "新"]
        pending = partial + new
        pend_sz = human(sum(x['size'] for x in pending))
        msg = [f"云端文件夹 / Cloud folder {os.path.basename(self._cloud_dir())}："
               + ("已存在（传进去）/ exists (upload into it)" if exists_folder
                  else "不存在（将新建）/ doesn't exist (will be created)"),
               f"\n选中 {len(sel)} 段，总大小 {human(tot)} / Selected {len(sel)}, total {human(tot)}",
               f"  · 云端已完整存在 / Already complete in cloud：{len(done)} 段",
               f"  · 需补传（部分已传）/ Partly uploaded, rest needed：{len(partial)} 段",
               f"  · 全新 / New：{len(new)} 段",
               f"\n将上传 {len(pending)} 段，约 {pend_sz} / Will upload {len(pending)}, about {pend_sz}"]
        QtWidgets.QMessageBox.information(self, "云端检查 + 总大小 / Cloud check + total size",
                                          "\n".join(msg))

    def upload(self):
        if self.runner.busy():
            QtWidgets.QMessageBox.information(self, "正在执行 / Busy",
                "当前还有上传在跑，请等它完成或点“⏹ 停止”。\n"
                "An upload is still running; wait for it to finish or click \"⏹ 停止 / Stop\".")
            return
        sel = self._selected()
        if not sel:
            QtWidgets.QMessageBox.information(self, "未选择 / Nothing selected",
                "先扫描并勾选。\nScan first and tick some items.")
            return
        if not self._scan_still_valid() or not self._rclone_ok():
            return
        dup = [r for r in sel if r.get("cloud") == "已存在"]
        overwrite_dups = False
        if dup:
            dupsz = sum(r["size"] for r in dup)
            ans = QtWidgets.QMessageBox.question(self, "发现云端重复 / Already in cloud",
                f"选中的 {len(sel)} 段里有 {len(dup)} 段云端已完整存在（共 {human(dupsz)}）。\n\n"
                "是=覆盖上传，否=跳过这些只传新的/补传部分，取消=停止。\n\n"
                f"{len(dup)} of the {len(sel)} selected recording(s) are already complete in the cloud "
                f"({human(dupsz)} in total).\n\n"
                "Yes = upload again and overwrite, No = skip them and upload only new/partial ones, "
                "Cancel = stop.",
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No | QtWidgets.QMessageBox.Cancel)
            if ans == QtWidgets.QMessageBox.Cancel:
                return
            overwrite_dups = (ans == QtWidgets.QMessageBox.Yes)
        todo = sel if overwrite_dups else [r for r in sel if r.get("cloud") != "已存在"]
        if not todo:
            QtWidgets.QMessageBox.information(self, "无需上传 / Nothing to upload",
                "选中的都已完整存在且选择了跳过。\n"
                "Everything selected is already in the cloud and you chose to skip it.")
            return
        tot = sum(r["size"] for r in todo)
        folder = os.path.basename(self._cloud_dir())
        groups = {}   # 来源文件夹 → 这里要传的段（本机、每块硬盘各传一次）
        # source folder -> recordings to upload from it (one upload per computer/drive)
        for rec in todo:
            groups.setdefault(rec["src_dir"], []).append(rec)
        lines = [f"上传 {len(todo)} 段，共 {human(tot)} 到 {folder}/：",
                 f"Upload {len(todo)} recording(s), {human(tot)} in total, to {folder}/:"]
        for recs in groups.values():
            lines.append(f"  · 来自 / from {recs[0]['src']}：{len(recs)} 段 / recordings，"
                         f"{human(sum(x['size'] for x in recs))}")
        if any(recs[0]["src"] != LOCAL_SRC for recs in groups.values()):
            lines.append("\n上传和校验完成之前，请不要拔硬盘。\n"
                         "Don't unplug the drive until upload and verification have finished.")
        if QtWidgets.QMessageBox.question(self, "确认上传 / Confirm upload",
                "\n".join(lines) + "\n\n继续？/ Continue?") != QtWidgets.QMessageBox.Yes:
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
                argv.append("--ignore-times")   # 覆盖：强制重传，不按大小/时间跳过 / overwrite: force re-upload
            name = recs[0]["src"]
            cmds.append((f"上传 / Upload（来自 / from {name}，{len(recs)} 段）", argv))
            cmds.append((f"校验(大小) / Verify (size)（{name}）",
                         [r, "check", src + "/", cd + "/"] + flt + ["--size-only", "--one-way"]))
        self.runner.run(cmds)

    def _done(self, ok):
        QtWidgets.QMessageBox.information(self, "上传结束 / Upload finished",
            "✅ 上传并校验通过\n✅ Uploaded and verified" if ok
            else "⚠ 未完全通过，请看日志\n⚠ Did not fully pass; see the log")
        self.check_cloud()


# ================= 标签4：设置 / Tab 4: Settings =================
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
        form.addRow("数据目录 / Data folder", self.data_dir)
        form.addRow("J3 子目录 / J3 subfolder", self.j3)
        form.addRow("当天文件夹前缀 / Day folder prefix", self.prefix)
        form.addRow("移动硬盘目录 / External drive folder", self.drive)
        form.addRow("rclone 路径 / rclone path", self.rclone)
        form.addRow(QtWidgets.QLabel("<b>IBM COS（上传用）/ IBM COS (for upload)</b>"))
        form.addRow("桶 / bucket", self.bucket)
        form.addRow("端点 / endpoint", self.endpoint)
        form.addRow("rclone remote 名 / name", self.remote)
        form.addRow("access_key_id", self.ak)
        form.addRow("secret_access_key", self.sk)

        btns = QtWidgets.QHBoxLayout()
        save = QtWidgets.QPushButton("💾 保存设置 / Save settings")
        save.setObjectName("primary")
        save.clicked.connect(self.save)
        test = QtWidgets.QPushButton("测试云端连接 / Test cloud connection")
        test.clicked.connect(self.test)
        btns.addWidget(save)
        btns.addWidget(test)
        btns.addStretch(1)
        form.addRow(btns)
        note = QtWidgets.QLabel(
            "保存后会写入 rclone 配置（~/.config/rclone/rclone.conf）。HMAC 密钥在 IBM COS 实例→服务凭证里创建（含 HMAC、角色 Writer/Manager）。\n"
            "Saving also writes the rclone config (~/.config/rclone/rclone.conf). Create the HMAC keys in "
            "your IBM COS instance → Service credentials (include HMAC, role Writer/Manager).")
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
        # 合并：保留其它 remote，覆盖同名 / merge: keep other remotes, replace this one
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
            QtWidgets.QMessageBox.warning(self, "rclone 配置写入失败 / Failed to write rclone config", str(e))
        self.on_save()
        QtWidgets.QMessageBox.information(self, "已保存 / Saved", "设置已保存。\nSettings saved.")

    def test(self):
        self.save()
        import subprocess
        r = rclone_bin(self.cfg)
        try:
            res = subprocess.run([r, "lsd", f"{self.cfg['cos']['remote']}:{self.cfg['cos']['bucket']}"],
                                 capture_output=True, text=True, timeout=40)
            if res.returncode == 0:
                QtWidgets.QMessageBox.information(self, "连接成功 / Connected",
                    "✅ 能访问桶 / Bucket is accessible:\n\n" + (res.stdout[:800] or "(空桶 / empty bucket)"))
            else:
                QtWidgets.QMessageBox.critical(self, "连接失败 / Connection failed",
                                               res.stderr[:800] or "未知错误 / Unknown error")
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "连接失败 / Connection failed", str(e))


# ================= 主窗口 / Main window =================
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


def show_changelog(parent, entries=None, title="更新记录 / Changelog", intro=""):
    """弹窗显示更新记录。entries 默认是全部。 / Show the changelog in a dialog; entries defaults to all."""
    entries = CHANGELOG if entries is None else entries
    esc = lambda s: (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
    html = [f"<p>{esc(intro).replace(chr(10), '<br>')}</p>" if intro else ""]
    for ver, date, items in entries:
        cur = "（当前版本 / current）" if ver == VERSION else ""
        html.append(f"<h3 style='margin-bottom:2px'>v{ver}　<span style='color:#57606a;font-weight:normal'>"
                    f"{date}{cur}</span></h3><ul style='margin-top:2px'>")
        html += [f"<li style='margin-bottom:6px'>{esc(zh)}<br>"
                 f"<span style='color:#57606a'>{esc(en)}</span></li>" for zh, en in items]
        html.append("</ul>")
    dlg = QtWidgets.QDialog(parent)
    dlg.setWindowTitle(f"{APP_TITLE} · {title}")
    dlg.resize(640, 460)
    lay = QtWidgets.QVBoxLayout(dlg)
    tb = QtWidgets.QTextBrowser()
    tb.setHtml("".join(html))
    lay.addWidget(tb, 1)
    ok = QtWidgets.QPushButton("知道了 / OK")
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
        # (no config file = first use on this computer: don't show what's new)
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
        ver = QtWidgets.QLabel(f"版本 / Version v{VERSION}（{CHANGELOG[0][1]}）　<a href='#'>更新记录 / Changelog</a>")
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
            show_changelog(self, newer, title="已更新 / Updated",
                           intro=f"录制数据管理工具已更新到 v{VERSION}，这次更新的内容：\n"
                                 f"Recording Data Manager has been updated to v{VERSION}. What's new:")

    def _build_tabs(self):
        self.tabs.clear()
        self.tabs.addTab(OrganizeTab(self.cfg), "① 整理 / Organize")
        self.tabs.addTab(BackupTab(self.cfg), "② 备份硬盘 / Back up")
        self.tabs.addTab(UploadTab(self.cfg), "③ 上传云端 / Upload")
        self.tabs.addTab(SettingsTab(self.cfg, self._on_settings_saved), "⚙ 设置 / Settings")

    def _on_settings_saved(self):
        # 有备份/上传任务在执行时，重建标签会打断它 —— 跳过重建（配置是共享对象，已即时生效）
        # Rebuilding the tabs would interrupt a running backup/upload, so skip it (the config
        # object is shared, so the new settings already apply)
        for i in range(self.tabs.count()):
            runner = getattr(self.tabs.widget(i), "runner", None)
            if runner is not None and runner.busy():
                QtWidgets.QMessageBox.information(self, "设置已保存 / Settings saved",
                    "当前有备份/上传任务在执行，为避免打断，界面将在任务结束后再刷新。\n"
                    "新设置已保存并生效。\n\n"
                    "A backup/upload job is running; to avoid interrupting it, the window will "
                    "refresh after it finishes.\nThe new settings are saved and already in effect.")
                return
        # 重建前三个标签以应用新配置 / rebuild the tabs to apply the new config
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
