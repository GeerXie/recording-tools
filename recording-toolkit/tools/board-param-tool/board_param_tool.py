#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
域控参数修改工具 (board-param-tool)
Controller Parameter Tool (board-param-tool)

修改 TDA4 域控上 pagcrf_par_gen.json 里的 FCTB 测试参数。三个功能：
  1) 修改参数：找到板子 → 显示当前值 → 你确认 → 备份到本机 → 修改 → 核对 → sync
  2) 检查是否生效：重启域控后运行，确认参数还在、域控确实重启过、ipilot 已用新配置启动
  3) 从备份还原：把参数改回修改前的值

  · 只用 Ubuntu 自带的 python3 / ssh / tar / nmcli，不需要安装任何东西。
  · 自动找板子：上次连接的地址 → 172.168.2.60 → 192.168.1.100 → 在车上网口所在网段自动搜索
    → 手动输入。每个地址都会先登录确认（有 ipilot 配置目录）才认作域控；连上后记住地址。
  · 网络：需要时临时给车上的网口添加地址（网口没有连接时，启用一个不保存的临时连接），
    程序结束时自动撤销；即使直接关掉窗口，下次运行时也会先清理。不改动你保存的网络设置。
  · 备份只存在本机 ~/board_backups/TDA4_<板子编号>/，板子上不留备份或临时文件。
    每块板子按硬件编号分开存放，不会把 A 车的备份还原到 B 车。
  · 不会打开防火墙，也不会重启域控：改完后请在车辆处于安全状态时自行重启域控，新参数才会生效。
  · 以后要改别的参数或文件，只需修改下面「配置」一节。

Changes the FCTB test parameters in pagcrf_par_gen.json on the TDA4 domain controller. Three functions:
  1) Modify parameters: find the board → show current values → you confirm → back up to this PC → modify
     → verify → sync
  2) Check whether it took effect: run after rebooting the controller; confirms the parameters are still
     there, the controller really rebooted, and ipilot started with the new configuration
  3) Restore from backup: set the parameters back to their values before the change

  · Uses only python3 / ssh / tar / nmcli that ship with Ubuntu; nothing to install.
  · Finds the board automatically: last used address → 172.168.2.60 → 192.168.1.100 → automatic search in
    the subnet of the car-side port → manual entry. Each address is logged into first and only accepted as
    the controller if it has the ipilot config directory; the address is remembered once connected.
  · Network: when needed, temporarily adds an address to the car-side port (if the port has no connection,
    brings up a temporary, unsaved connection). Undone automatically when the program ends; even if the
    window is simply closed, it is cleaned up at the next run. Your saved network settings are not changed.
  · Backups are kept only on this PC in ~/board_backups/TDA4_<board ID>/; no backup or temp file is left on
    the board. Backups are stored separately per hardware ID, so car A's backup is never restored to car B.
  · Never opens the firewall and never reboots the controller: after a change, reboot the controller
    yourself while the vehicle is in a safe state; only then do the new parameters take effect.
  · To change other parameters or files later, edit only the "配置 / Configuration" section below.
"""

import difflib
import getpass
import hashlib
import ipaddress
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

# ============================ 配置 / Configuration ============================
# 板子地址（按顺序尝试），以及本机网口不在该网段时临时添加的本机地址
# Board addresses (tried in order), and the local address added temporarily if this PC's port is not in that subnet
BOARD_ADDRS = [
    ("172.168.2.60", "172.168.2.78/24"),    # 录数据网段：不用开防火墙、不用密码（首选） / recording subnet: no firewall, no password (preferred)
    ("192.168.1.100", "192.168.1.113/24"),  # 教程里的地址（和上面是同一块板子） / address from the tutorial (same board as above)
]
BOARD_USER = "root"   # 这块板子 root 登录不需要密码；万一提示输入密码，输入板子的 root 密码即可
                      # root needs no password on this board; if asked for one, enter the board's root password
CFG_DIR = "/app/opt/imo_driving_ipilot/etc/config/ipilot_cfg"   # 板子上的配置目录，修改前整个备份到本机 / config dir on the board, fully backed up before changes
TARGET = "v2xeu_v27hl_json_cfg/pagcrf_par_gen.json"             # 要改的文件：只改 v27hl 目录 / file to change (v27hl directory only)
CHANGES = [                                                     # (参数名, 目标值) / (parameter name, target value)
    ("fctbSwitch_UB", "1.0"),
    ("FrontCrossingFirstFrameMinLatLow_F", "0.0"),
    ("FrontCrossingFirstFrameMinLatMid_F", "0.0"),
    ("FrontCrossingFirstFrameMinLatHigh_F", "0.0"),
]
PROCESS = "imo_driving_ipilot"   # 域控上读取这些参数的程序，用于检查它是否已用新配置启动 / program on the controller that reads these parameters
BACKUP_ROOT = os.path.expanduser("~/board_backups")             # 本机备份位置 / backup location on this PC
# ==============================================================================

# 仅供测试时使用：可用环境变量临时替换上面的设置 / For testing only: environment variables can override the settings above
if os.environ.get("BOARD_TOOL_ADDRS"):  # 格式 / format：板子IP,本机地址/前缀;板子IP,本机地址/前缀 (boardIP,localAddr/prefix;...)
    BOARD_ADDRS = [tuple(p.split(",", 1)) for p in os.environ["BOARD_TOOL_ADDRS"].split(";") if p]
CFG_DIR = os.environ.get("BOARD_TOOL_CFG_DIR", CFG_DIR).rstrip("/")
BACKUP_ROOT = os.environ.get("BOARD_TOOL_BACKUP_ROOT", BACKUP_ROOT)

REMOTE_FILE = f"{CFG_DIR}/{TARGET}"
CFG_PARENT, CFG_BASE = CFG_DIR.rsplit("/", 1)
# 下面这些文件名是旧版本已经在用的，不要改 / These file names are already used by earlier versions; do not rename
LOG_FILE = os.path.join(BACKUP_ROOT, "操作记录.log")                # 操作记录 / operation log
LAST_HOST_FILE = os.path.join(BACKUP_ROOT, "上次连接的板子.json")   # 上次连接的板子 / last connected board
TEMP_STATE_FILE = os.path.join(BACKUP_ROOT, "临时网络设置.json")    # 临时网络设置 / temporary network settings
TMP_SUFFIX = ".board_tool_tmp"
CLK_TCK = 100        # Linux(arm64) 进程启动时间的计时单位 / clock ticks per second for process start times
AUTO_YES = False     # --yes：所有确认自动选"是"（测试用） / --yes: answer "yes" to every question (for testing)
TEMP_NET = []        # 本次临时做的网络改动，程序结束时撤销（同时记在 TEMP_STATE_FILE 里）
                     # temporary network changes made in this run, undone at exit (also recorded in TEMP_STATE_FILE)

# 备份原因和操作类型会存进文件并在之后比较，所以存的值保持中文不变，只在显示时加上英文。
# Backup reasons and action names are stored in files and compared later, so the stored values stay in
# Chinese; English is only added when displaying them.
REASON_EN = {"修改前备份": "backup before modification", "还原前备份": "backup before restore"}
ACTION_EN = {"修改": "modification", "还原": "restore"}


# ---------------- 输出与交互 / Output and interaction ----------------
_TTY = sys.stdout.isatty()


def _c(code, s):
    return f"\033[{code}m{s}\033[0m" if _TTY else s


def _ml(msg, pad):
    """多行消息：后面各行缩进对齐到第一行文字。 / Multi-line message: indent following lines to match the first."""
    return str(msg).replace("\n", "\n" + " " * pad)


def _w(s):
    """字符串在终端里的显示宽度（中文占 2 格）。 / Display width in a terminal (CJK characters take 2 columns)."""
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in str(s))


def _pad(s, width, right=False):
    gap = " " * max(0, width - _w(s))
    return gap + s if right else s + gap


def step(msg):
    print("\n" + _c("1;36", "▶ " + _ml(msg, 2)))


def ok(msg):
    print("  " + _c("32", "✅ " + _ml(msg, 5)))


def warn(msg):
    print("  " + _c("33", "⚠  " + _ml(msg, 5)))


def fail(msg):
    print("  " + _c("31", "❌ " + _ml(msg, 5)))


def info(msg):
    print("  " + _ml(msg, 2))


def _say(fn, msg):
    """窗口已关闭时打印会出错，清理阶段用它打印，出错就忽略。
    Printing fails once the window is closed; used during cleanup, errors are ignored."""
    try:
        fn(msg)
    except OSError:
        pass


class Abort(Exception):
    """中止当前操作（原因已打印给用户）。 / Abort the current operation (the reason has been shown to the user)."""


class Hangup(BaseException):
    """窗口被关闭（SIGHUP）或程序被结束（SIGTERM）。 / Window closed (SIGHUP) or program terminated (SIGTERM)."""


def _on_hangup(signum, frame):
    try:  # 窗口已经没了：之后的输出全部丢弃，只做清理 / window is gone: discard all further output, just clean up
        sys.stdout = sys.stderr = open(os.devnull, "w")
    except OSError:
        pass
    raise Hangup


class Critical:
    """写板子期间暂缓处理 Ctrl+C 和关闭窗口：等写完、记录保存好之后再处理，避免只写一半。
    While writing to the board, defer Ctrl+C and window close until the write and the record are done,
    so nothing is left half-written."""
    SIGS = {signal.SIGINT, signal.SIGHUP, signal.SIGTERM}

    def __enter__(self):
        signal.pthread_sigmask(signal.SIG_BLOCK, self.SIGS)
        return self

    def __exit__(self, *exc):
        signal.pthread_sigmask(signal.SIG_UNBLOCK, self.SIGS)
        return False


def ask(prompt, default="", on_eof=None):
    if AUTO_YES:
        print(f"  {prompt}{default}（自动 / auto）")
        return default
    try:
        ans = input(f"  {prompt}").strip()
    except EOFError:
        print()
        return default if on_eof is None else on_eof
    return ans or default


def ask_yes(prompt, default=False):
    """问是/否；直接回车时按 default 处理。 / Ask yes/no; plain Enter means `default`."""
    return ask(prompt, "y" if (AUTO_YES or default) else "n").lower() in ("y", "yes", "是")


# ---------------- 小工具 / Small helpers ----------------
def md5(data):
    return hashlib.md5(data).hexdigest()


def q(s):
    """给板子上的 shell 用的单引号转义。 / Single-quote escaping for the shell on the board."""
    return "'" + str(s).replace("'", "'\\''") + "'"


def short(key):
    return re.sub(r"_(F|UB)$", "", key.replace("FrontCrossingFirstFrame", ""))


def same_number(a, b):
    try:
        return float(a) == float(b)
    except (TypeError, ValueError):
        return str(a).strip() == str(b).strip()


def fmt_ts(ts):
    m = re.fullmatch(r"(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)(\d\d)", ts)
    return "{}-{}-{} {}:{}:{}".format(*m.groups()) if m else ts


def fmt_duration(sec, en=False):
    sec = int(max(0, sec))
    d, rem = divmod(sec, 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    if d:
        return f"{d} d {h} h" if en else f"{d} 天 {h} 小时"
    if h:
        return f"{h} h {m} min" if en else f"{h} 小时 {m} 分钟"
    if m:
        return f"{m} min" if en else f"{m} 分钟"
    return f"{sec} s" if en else f"{sec} 秒"


def log(line):
    try:
        os.makedirs(BACKUP_ROOT, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {line}\n")
    except OSError:
        pass


def _parse_kv(text):
    d = {}
    for line in text.splitlines():
        k, sep, v = line.partition("=")
        if sep:
            d[k.strip()] = v.strip()
    return d


def _parse_stat(s):
    """"inode ctime" → (inode, ctime)；读不出返回 (None, None)。 / returns (None, None) if unreadable."""
    try:
        ino, ctime = s.split()
        return int(ino), int(ctime)
    except (AttributeError, ValueError):
        return None, None


# ---------------- 本机网口 / Local network ports ----------------
def tcp_ok(host, port=22, timeout=2):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def wait_reachable(host, seconds):
    end = time.time() + seconds
    while time.time() < end:
        if tcp_ok(host, timeout=1):
            return True
        time.sleep(0.5)
    return False


def iface_addrs(name):
    out = subprocess.run(["ip", "-o", "-4", "addr", "show", "dev", name], capture_output=True, text=True).stdout
    return re.findall(r"\binet (\S+)", out)


def wired_ifaces():
    """物理有线网口（含 USB 网口转接头）：[(名称, 是否有网线信号, [IPv4 地址/前缀])]
    Physical wired ports (incl. USB Ethernet adapters): [(name, has link, [IPv4 addr/prefix])]"""
    result = []
    for name in sorted(os.listdir("/sys/class/net")):
        base = f"/sys/class/net/{name}"
        if (name == "lo" or not os.path.exists(f"{base}/device")
                or os.path.exists(f"{base}/wireless") or os.path.exists(f"{base}/phy80211")):
            continue
        try:
            with open(f"{base}/carrier") as f:
                carrier = f.read().strip() == "1"
        except OSError:
            carrier = False
        result.append((name, carrier, iface_addrs(name)))
    return result


def iface_driver(name):
    try:
        return os.path.basename(os.readlink(f"/sys/class/net/{name}/device/driver"))
    except OSError:
        return "?"


def default_route_ifaces():
    """带默认路由的网口（通常是上网用的：手机共享、4G 网卡、扩展坞等），不是连车的网口。
    Ports with a default route (usually for internet: phone tethering, 4G dongle, dock...), not the car port."""
    result = set()
    try:
        with open("/proc/net/route") as f:
            for line in f.readlines()[1:]:
                parts = line.split()
                if len(parts) > 1 and parts[1] == "00000000":
                    result.add(parts[0])
    except OSError:
        pass
    return result


def choose_iface(plugged):
    """插着网线的有线网口不止一个时，选出连着车的那一个。返回 (名称, 地址列表)。
    When several wired ports have a cable, pick the one connected to the car. Returns (name, addresses)."""
    if len(plugged) == 1:
        return plugged[0][0], plugged[0][2]
    dflt = default_route_ifaces()
    pref = [p for p in plugged if p[0] not in dflt]
    if len(pref) == 1:
        return pref[0][0], pref[0][2]
    warn("检测到多个插着网线的有线网口，请选择连着车的那一个：\n"
         "Several wired ports have a cable plugged in; choose the one connected to the car:")
    for i, (name, _, addrs) in enumerate(plugged, 1):
        info(f"    {i}) {name}（驱动 / driver {iface_driver(name)}，地址 / address: {', '.join(addrs) or '无 / none'}）")
    sel = ask("请输入编号 / Enter number [1]：", "1")
    if sel.isdigit() and 1 <= int(sel) <= len(plugged):
        p = plugged[int(sel) - 1]
        return p[0], p[2]
    fail("编号无效。 / Invalid number.")
    raise Abort


def in_subnet(host, addr):
    try:
        return ipaddress.ip_address(host) in ipaddress.ip_interface(addr).network
    except ValueError:
        return False


def in_iface_subnet(host, addrs):
    return any(in_subnet(host, a) for a in addrs)


def own_addresses():
    """本机所有 IPv4 地址（找板子时排除本机自己）。 / All IPv4 addresses of this PC (excluded when searching)."""
    out = subprocess.run(["ip", "-o", "-4", "addr", "show"], capture_output=True, text=True).stdout
    return {a.split("/")[0] for a in re.findall(r"\binet (\S+)", out)}


def local_networks(addrs):
    """网口所在的网段；网段比 /24 大时只搜本机所在的 /24，避免搜索太久。
    Subnets of the port; if larger than /24, only this PC's /24 is searched to keep it quick."""
    nets = []
    for a in addrs:
        try:
            itf = ipaddress.ip_interface(a)
        except ValueError:
            continue
        if itf.ip.is_link_local or itf.ip.is_loopback or itf.network.prefixlen >= 31:
            continue
        net = itf.network if itf.network.prefixlen >= 24 else ipaddress.ip_network(f"{itf.ip}/24", strict=False)
        if net not in nets:
            nets.append(net)
    return nets


def pick_local_addr(host):
    """给本机网口挑一个和板子同网段的临时地址（/24，避开板子自己的地址）。
    Pick a temporary local address in the board's subnet (/24, avoiding the board's own address)."""
    try:
        net = ipaddress.ip_network(f"{host}/24", strict=False)
    except ValueError:
        return None
    for last in (78, 79, 77, 88, 99, 123, 200):
        cand = str(net.network_address + last)
        if cand != host:
            return f"{cand}/24"
    return None


# ---------------- 临时网络设置（一定会撤销） / Temporary network settings (always undone) ----------------
def _nmcli(*args, timeout=40):
    try:
        return subprocess.run(["nmcli", *args], capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return subprocess.CompletedProcess(args, 1, "", str(e))


def _save_temp_state():
    """把临时网络改动记到文件里：就算窗口被直接关掉，下次运行也能撤销。
    Record temporary network changes in a file so the next run can undo them even if the window was closed."""
    try:
        if TEMP_NET:
            os.makedirs(BACKUP_ROOT, exist_ok=True)
            with open(TEMP_STATE_FILE, "w", encoding="utf-8") as f:
                json.dump(TEMP_NET, f, ensure_ascii=False)
        elif os.path.exists(TEMP_STATE_FILE):
            os.remove(TEMP_STATE_FILE)
    except OSError:
        pass


def nm_state(ifname):
    m = re.match(r"\s*(\d+)", _nmcli("-t", "-g", "GENERAL.STATE", "device", "show", ifname).stdout)
    return int(m.group(1)) if m else None


def profile_addrs(ifname):
    """网口当前所用连接里「保存的」地址——这些是你自己的设置，撤销时绝不删除。
    Addresses *saved* in the port's active connection profile: these are your own settings and are never removed."""
    con = _nmcli("-t", "-g", "GENERAL.CONNECTION", "device", "show", ifname).stdout.strip()
    if not con:
        return set()
    out = _nmcli("-t", "-g", "ipv4.addresses", "connection", "show", con).stdout
    return {a.strip().split("/")[0] for a in out.replace("\\", "").split(",") if a.strip()}


def _conn_names():
    return set(_nmcli("-t", "-g", "NAME", "connection", "show").stdout.splitlines())


def add_temp_address(ifname, addr):
    """给网口临时添加地址。成功返回 True；失败只提示、返回 False（后面还有别的办法）。
    Temporarily add an address to the port. Returns True on success; on failure just reports and returns False."""
    ip_only = addr.split("/")[0]
    if ip_only in {a.split("/")[0] for a in iface_addrs(ifname)}:
        return True  # 网口上已经有这个地址（比如就是你保存的设置），不用添加，也不会被删除 / already there: nothing added, nothing removed later
    state = nm_state(ifname)
    if state is None:
        fail("找不到 NetworkManager（nmcli），无法临时添加地址。\n"
             "NetworkManager (nmcli) not found; cannot add a temporary address.")
        return False
    if state == 100:  # 网口已连接：只在当前生效的设置里加一个地址 / port connected: add an address to the active settings only
        entry = {"type": "addr", "iface": ifname, "addr": addr}
        TEMP_NET.append(entry)
        _save_temp_state()  # 先记下来再动手：中途被关掉，下次也能撤销 / record first, so it can be undone even if interrupted
        r = _nmcli("device", "modify", ifname, "+ipv4.addresses", addr)
        if r.returncode == 0:
            ok(f"已给网口 {ifname} 临时添加地址 {addr} / Temporarily added address {addr} to port {ifname}")
            return True
    else:  # 网口没有连接（例如车上没有 DHCP）：启用一个不保存的临时连接 / not connected (e.g. no DHCP): use a temporary unsaved connection
        name = f"board-tool-temp-{os.getpid()}"
        info(f"网口 {ifname} 现在没有连接，正在用一个不保存的临时连接启用它（最多等 20 秒）…\n"
             f"Port {ifname} has no connection; bringing it up with a temporary, unsaved connection (up to 20 s)…")
        entry = {"type": "conn", "iface": ifname, "name": name, "addr": addr}
        TEMP_NET.append(entry)
        _save_temp_state()
        r = _nmcli("connection", "add", "save", "no", "type", "ethernet", "ifname", ifname, "con-name", name,
                   "autoconnect", "no", "connection.permissions", f"user:{getpass.getuser()}",
                   "ipv4.method", "manual", "ipv4.addresses", addr, "ipv6.method", "disabled")
        if r.returncode == 0:
            r = _nmcli("-w", "20", "connection", "up", name, timeout=40)
            if r.returncode == 0:
                ok(f"已临时启用网口 {ifname}，地址 {addr} / Temporarily enabled port {ifname} with address {addr}")
                return True
        _nmcli("connection", "delete", name)
    TEMP_NET.remove(entry)
    _save_temp_state()
    fail("临时添加地址失败 / Failed to add the temporary address: "
         + ((r.stderr or r.stdout).strip() or "未知原因 / unknown reason"))
    info(f"也可以手动加：设置 → 网络 → 有线 → ⚙ → IPv4，在原有地址下面再加一行 {ip_only}，"
         "子网掩码 255.255.255.0（保留原来的地址），用完再删掉。\n"
         f"You can also add it by hand: Settings → Network → Wired → ⚙ → IPv4, add a line {ip_only} below the "
         "existing address with netmask 255.255.255.0 (keep the original address), and remove it when done.")
    return False


def _undo(entry):
    if entry.get("type") == "addr":
        ip_only = entry["addr"].split("/")[0]
        if ip_only in profile_addrs(entry["iface"]):
            return True  # 这是你保存的设置里的地址，不能删 / part of your saved settings: must not be removed
        if ip_only not in {a.split("/")[0] for a in iface_addrs(entry["iface"])}:
            return True  # 已经不在了（例如拔过网线） / already gone (e.g. cable was unplugged)
        return _nmcli("device", "modify", entry["iface"], "-ipv4.addresses", entry["addr"]).returncode == 0
    if entry.get("type") == "conn":
        if entry["name"] not in _conn_names():
            return True
        return _nmcli("connection", "delete", entry["name"]).returncode == 0
    return True


def cleanup_temp_network(stale=False):
    """撤销临时网络改动。撤销期间不响应 Ctrl+C / 关窗口，避免只撤销一半。
    Undo temporary network changes. Ctrl+C / window close are ignored meanwhile so nothing is half undone."""
    sigs = (signal.SIGINT, signal.SIGHUP, signal.SIGTERM)
    old = {s: signal.signal(s, signal.SIG_IGN) for s in sigs}
    try:
        for entry in list(reversed(TEMP_NET)):
            try:
                done = _undo(entry)
            except Exception:
                done = False
            what = entry.get("addr") or entry.get("name") or "?"
            if done:
                TEMP_NET.remove(entry)
                _save_temp_state()
                _say(info, f"已撤销临时网络设置 {what}" + ("（上次运行遗留的）" if stale else "，网络设置恢复原样")
                     + f"\nUndid temporary network setting {what}"
                     + (" (left over from the last run)" if stale else "; network settings are back to normal"))
            else:
                _say(warn, f"临时网络设置 {what} 没能自动撤销（下次运行会再试；拔掉网线或重启电脑后也会消失）\n"
                           f"Could not undo temporary network setting {what} automatically (will retry next run; "
                           "it also goes away when the cable is unplugged or the PC restarts)")
    finally:
        for s, h in old.items():
            signal.signal(s, h)


def cleanup_stale_temp_network():
    """上次运行如果被直接关掉，先把当时的临时网络设置撤销。
    If the last run was closed abruptly, first undo the temporary network settings it left behind."""
    try:
        with open(TEMP_STATE_FILE, encoding="utf-8") as f:
            stale = json.load(f)
    except (OSError, ValueError):
        return
    TEMP_NET[:] = [e for e in (stale if isinstance(stale, list) else [])
                   if isinstance(e, dict) and e.get("type") in ("addr", "conn")]
    if TEMP_NET:
        cleanup_temp_network(stale=True)
    else:
        _save_temp_state()


# ---------------- 找板子 / Finding the board ----------------
def ssh_base_opts():
    # 不同车的域控可能用同一个 IP，换车后板子密钥必然不同，所以不校验、不保存板子密钥（车内专用网络）
    # Controllers in different cars may share an IP and their host keys differ, so host keys are neither
    # checked nor saved (isolated in-vehicle network).
    return ["ssh", "-o", "HostKeyAlgorithms=+ssh-rsa", "-o", "StrictHostKeyChecking=no",
            "-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR",
            "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=3"]


def load_last():
    """上次连接成功的板子：{"host": 地址, "local": 当时临时用的本机地址或 None}
    Last successfully connected board: {"host": address, "local": temporary local address used, or None}"""
    try:
        with open(LAST_HOST_FILE, encoding="utf-8") as f:
            d = json.load(f)
        host = d.get("host", "")
        ipaddress.ip_address(host)
        local = d.get("local") or None
        if local:
            ipaddress.ip_interface(local)
        return {"host": host, "local": local}
    except (OSError, ValueError, AttributeError, TypeError):
        return None


def load_last_host():
    last = load_last()
    return last["host"] if last else None


def save_last_host(host):
    """记住这次连上的板子（以及当时临时用的本机地址），下次优先使用。
    Remember this board (and the temporary local address used) to try it first next time."""
    local = next((e["addr"] for e in TEMP_NET if e.get("addr") and in_subnet(host, e["addr"])), None)
    try:
        os.makedirs(BACKUP_ROOT, exist_ok=True)
        with open(LAST_HOST_FILE, "w", encoding="utf-8") as f:
            json.dump({"host": host, "local": local, "time": f"{datetime.now():%Y-%m-%d %H:%M:%S}"},
                      f, ensure_ascii=False)
    except OSError:
        pass


def forget_last_host():
    try:
        os.remove(LAST_HOST_FILE)
    except OSError:
        pass


def candidates():
    """依次尝试的 (板子地址, 需要时临时添加的本机地址)：上次成功的地址优先，然后是配置里的地址。
    (board address, local address to add if needed) to try in order: last successful one first, then the config."""
    result = []
    last = load_last()
    if last:
        result.append((last["host"], last["local"] or pick_local_addr(last["host"])))
    for h, local in BOARD_ADDRS:
        if h not in [x for x, _ in result]:
            result.append((h, local))
    return result


def scan_ssh(nets, skip):
    """找出网段里开了 SSH(22 端口) 的设备。 / Find devices with SSH (port 22) open in the subnets."""
    hosts = [str(h) for n in nets for h in n.hosts() if str(h) not in skip]
    with ThreadPoolExecutor(max_workers=48) as ex:
        flags = list(ex.map(lambda h: tcp_ok(h, timeout=0.7), hosts))
    return [h for h, f in zip(hosts, flags) if f]


def probe_board(host):
    """登录一台开了 SSH 的设备，看它是不是域控（有 ipilot 配置目录）。返回 (类型, 地址, 说明)。
    Log in to an SSH device and check whether it is the controller (has the ipilot config dir).
    Returns (kind, address, description)."""
    cmd = (f"if [ -d {q(CFG_DIR)} ]; then echo BPT_IS_BOARD; fi; "
           "echo BPT_HOST=$(hostname); echo BPT_ID=$(cat /sys/block/mmcblk0/device/serial 2>/dev/null); exit 0")
    try:
        r = subprocess.run(ssh_base_opts() + ["-o", "BatchMode=yes", f"{BOARD_USER}@{host}", cmd],
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
    except subprocess.TimeoutExpired:
        return ("error", host, "响应超时 / timed out")
    out = r.stdout.decode(errors="replace")
    err = r.stderr.decode(errors="replace")
    m_host = re.search(r"BPT_HOST=(\S*)", out)
    m_id = re.search(r"BPT_ID=(\S*)", out)
    parts = []
    if m_host and m_host.group(1):
        parts.append(m_host.group(1))
    if m_id and m_id.group(1):
        parts.append("编号 / ID " + re.sub(r"^0x", "", m_id.group(1)))
    desc = ", ".join(parts)
    if r.returncode == 0 and "BPT_IS_BOARD" in out:
        return ("board", host, desc)
    if r.returncode == 0:
        return ("other", host, desc)
    if "Permission denied" in err:
        return ("password", host, "")
    lines = [l for l in err.splitlines() if l.strip()]
    return ("error", host, lines[-1] if lines else f"退出码 / exit code {r.returncode}")


KIND_TEXT = {"board": "✓ 是域控 / is the controller",
             "other": "开了 SSH，但不是域控 / SSH open, but not the controller",
             "password": "需要密码，无法自动确认 / needs a password, cannot check automatically",
             "error": "无法登录 / cannot log in"}


def choose_host(hosts):
    for i, h in enumerate(hosts, 1):
        info(f"    {i}) {h}")
    sel = ask("请输入编号选择（直接回车跳过） / Enter a number (Enter to skip)：", "1" if AUTO_YES else "")
    if sel.isdigit() and 1 <= int(sel) <= len(hosts):
        return hosts[int(sel) - 1]
    if sel:
        warn("编号无效，已跳过。 / Invalid number, skipped.")
    return None


class Finder:
    """找板子的过程：记下试过的地址，以及需要密码、无法自动确认的设备。
    Board search state: addresses already tried, and devices that need a password and could not be checked."""

    def __init__(self):
        self.own = own_addresses()
        self.tried = set()
        self.maybe = []

    def note(self, kind, host, desc):
        self.tried.add(host)
        info(f"    {host:<16}{KIND_TEXT[kind]}" + (f"（{desc}）" if desc else ""))
        if kind == "password" and host not in self.maybe:
            self.maybe.append(host)
        if kind in ("other", "error") and host == load_last_host():
            forget_last_host()  # 记住的地址现在已经不是域控了 / the remembered address is no longer the controller
        return kind == "board"

    def check(self, host):
        """host 已经能连上：登录确认是不是域控。 / host is reachable: log in to check whether it is the controller."""
        return self.note(*probe_board(host))

    def search(self, nets):
        """在网段里自动搜索域控，返回找到的地址；找不到返回 None。
        Search the subnets for the controller; returns its address, or None if not found."""
        step("自动搜索域控 / Searching for the controller")
        info(f"正在搜索 {'、'.join(map(str, nets))} 里开了 SSH 的设备（约 5 秒）…\n"
             f"Searching {', '.join(map(str, nets))} for devices with SSH open (about 5 s)…")
        self.own |= own_addresses()  # 包括刚刚临时添加的本机地址，不能把自己当成板子 / incl. temporary local addresses: never mistake this PC for the board
        found = [h for h in scan_ssh(nets, self.own) if h not in self.tried]
        if not found:
            warn("没有找到（新的）开了 SSH 的设备。 / No (new) devices with SSH open were found.")
            return None
        info(f"找到 {len(found)} 个，逐个登录确认是不是域控：\n"
             f"Found {len(found)}; logging in to each to check whether it is the controller:")
        with ThreadPoolExecutor(max_workers=8) as ex:
            results = list(ex.map(probe_board, found))
        boards = [host for kind, host, desc in results if self.note(kind, host, desc)]
        if len(boards) == 1:
            ok(f"找到域控 / Found the controller: {boards[0]}")
            return boards[0]
        if len(boards) > 1:
            warn("找到多个域控，请选择要操作的那一个：\nFound several controllers; choose the one to work on:")
            return choose_host(boards)
        return None


def ask_manual_host(ifname, finder):
    """让用户手动输入板子地址。返回 (地址, 是否需要密码)；放弃返回 None。
    Let the user type the board address. Returns (address, needs password), or None if given up."""
    step("手动输入板子地址 / Enter the board address manually")
    info("板子的地址可以问车辆负责人，或看这辆车录数据时用的网络设置。\n"
         "Ask the person responsible for the vehicle, or check the network settings used for recording on this car.")
    while True:
        s = ask("请输入板子的 IP 地址（直接回车放弃）\n  Board IP address (Enter to give up)：", "")
        if not s:
            return None
        try:
            addr = ipaddress.ip_address(s)
            if addr.version != 4:
                raise ValueError
        except ValueError:
            warn("地址格式不对，例如：172.168.2.60 / Invalid address, e.g. 172.168.2.60")
            continue
        host = str(addr)
        finder.own |= own_addresses()
        if host in finder.own:
            warn("这是这台电脑自己的地址，请输入板子的地址。 / That is this PC's own address; enter the board's address.")
            continue
        if not in_iface_subnet(host, iface_addrs(ifname)):
            local = pick_local_addr(host)
            warn(f"{host} 不在网口 {ifname} 的网段。 / {host} is not in the subnet of port {ifname}.")
            if not ask_yes(f"是否给网口 {ifname} 临时添加地址 {local}？（程序结束时自动撤销）\n"
                           f"  Temporarily add address {local} to port {ifname}? (undone automatically at exit) [Y/n] ",
                           default=True):
                continue
            if not add_temp_address(ifname, local):
                continue
        info(f"正在连接 {host} … / Connecting to {host} …")
        if not wait_reachable(host, 8):
            fail(f"{host} 没有响应（SSH 连不上），请确认地址是否正确、板子是否已开机。\n"
                 f"{host} does not respond (SSH unreachable); check the address and that the board is powered on.")
            continue
        kind, _, desc = probe_board(host)
        if finder.note(kind, host, desc):
            return host, False
        if kind == "password":
            if ask_yes("这台设备需要密码。是否用板子的 root 密码登录？\n"
                       "  This device needs a password. Log in with the board's root password? [y/N] "):
                return host, True
            continue
        warn("这台设备不是域控，请换一个地址。 / This device is not the controller; try another address.")


def ensure_network():
    """找到并确认板子，返回 (板子地址, 是否需要密码)。
    依次：上次的地址和常用地址 → 在车上网口所在网段自动搜索 → 临时加地址后再试 → 需要密码的设备 → 手动输入。
    Find and confirm the board; returns (board address, needs password).
    Order: last and usual addresses → search the car port's subnet → retry with a temporary address
    → devices that need a password → manual entry."""
    step("检查网络 / Checking the network")
    cleanup_stale_temp_network()
    ifaces = wired_ifaces()
    if not ifaces:
        fail("没检测到有线网口。请插上 USB 网口转接头，并用网线连到车上。\n"
             "No wired network port found. Plug in the USB Ethernet adapter and connect it to the car with a cable.")
        raise Abort
    plugged = [i for i in ifaces if i[1]]
    if not plugged:
        fail(f"检测到网口 {', '.join(i[0] for i in ifaces)}，但没有网线信号。\n"
             f"Found port(s) {', '.join(i[0] for i in ifaces)}, but there is no cable link.")
        info("请检查：网线两头是否插紧、车辆和域控是否已上电。\n"
             "Please check that both ends of the cable are plugged in firmly and the vehicle and controller are powered on.")
        raise Abort
    name, addrs = choose_iface(plugged)
    info(f"车上的网口：{name}，当前地址：{', '.join(addrs) or '（无）'}\n"
         f"Car-side port: {name}, current address: {', '.join(addrs) or '(none)'}")
    finder = Finder()

    # 0) 上次连接的地址和常用地址（只试车上网口网段里的地址；不在网段的稍后再试）
    #    Last and usual addresses (only those in the car port's subnet now; others are tried later)
    info("先试常用的板子地址： / Trying the usual board addresses first:")
    later = []
    for host, local in candidates():
        if host in finder.own:
            continue
        if not in_iface_subnet(host, addrs):
            later.append((host, local))
            info(f"    {host:<16}不在网口 {name} 的网段，稍后再试 / not in the subnet of {name}, will try later")
            continue
        if not tcp_ok(host):
            finder.tried.add(host)
            info(f"    {host:<16}没有响应 / no response")
            continue
        if finder.check(host):
            return host, False

    # 1) 在车上网口所在的网段里自动搜索（不改动网络设置） / Search the car port's subnet (no network changes)
    nets = local_networks(addrs)
    if nets and ask_yes(f"是否在网口 {name} 所在网段（{'、'.join(map(str, nets))}）里自动搜索域控？\n"
                        f"  Search the subnet of port {name} ({', '.join(map(str, nets))}) for the controller? [Y/n] ",
                        default=True):
        host = finder.search(nets)
        if host:
            return host, False

    # 2) 不在网段的地址：临时添加一个本机地址后再试，不通再在那个网段里搜索
    #    Addresses outside the subnet: add a temporary local address and retry; if no answer, search that subnet
    if later:
        print()
        warn(f"{'、'.join(h for h, _ in later)} 不在网口 {name} 的网段，可以临时添加一个地址再试。\n"
             f"{', '.join(h for h, _ in later)} not in the subnet of port {name}; a temporary address can be added to retry.")
        info("只是临时添加，不改动你保存的网络设置；程序结束时会自动撤销。\n"
             "This is only temporary and does not change your saved network settings; it is undone automatically at exit.")
        if ask_yes("是否临时添加地址再试？\n  Add a temporary address and try again? [Y/n] ", default=True):
            for host, local in later:
                if not local or not add_temp_address(name, local):
                    continue
                if wait_reachable(host, 8):
                    if finder.check(host):
                        return host, False
                else:
                    finder.tried.add(host)
                    info(f"    {host:<16}没有响应 / no response")
                host = finder.search([ipaddress.ip_interface(local).network])
                if host:
                    return host, False

    # 3) 需要密码、无法自动确认的设备 / Devices that need a password and could not be checked automatically
    if finder.maybe:
        print()
        warn("没有能自动确认的域控。下面这些设备需要密码，其中可能有域控（选了之后要输入板子的 root 密码）：\n"
             "No controller could be confirmed automatically. These devices need a password and one may be the "
             "controller (after choosing, enter the board's root password):")
        host = choose_host(finder.maybe)
        if host:
            return host, True

    # 4) 手动输入 / Manual entry
    found = ask_manual_host(name, finder)
    if found:
        return found
    fail("连不上板子。 / Cannot connect to the board.")
    info("请确认：① 车辆和域控已上电（刚上电要等约 1 分钟启动完成）；② 网线接的是域控所在的网络；"
         "③ 板子地址是否正确。\n"
         "Please check: ① the vehicle and controller are powered on (after power-on, allow about 1 minute to boot); "
         "② the cable goes to the controller's network; ③ the board address is correct.")
    raise Abort


# ---------------- 板子 / Board ----------------
class Board:
    """到板子的 SSH 连接。只建立一次复用连接：如果板子要求密码，只需输入一次。
    SSH connection to the board. One shared (multiplexed) connection, so a password is entered only once."""

    def __init__(self, host, password_hint=False):
        self.host = host
        self.password_hint = password_hint
        self.target = f"{BOARD_USER}@{host}"
        self.id = "unknown"
        self.dir = os.path.join(BACKUP_ROOT, "TDA4_unknown")
        self.tmpdir = tempfile.mkdtemp(prefix="bpt-")
        self.opts = ssh_base_opts() + ["-o", f"ControlPath={os.path.join(self.tmpdir, 'ctl')}"]

    def connect(self):
        step(f"登录板子 / Logging in to the board: {self.target}")
        if self.password_hint:
            info("这台设备需要密码：请输入板子的 root 密码后按回车（输入时屏幕上不显示，是正常的）。\n"
                 "This device needs a password: type the board's root password and press Enter "
                 "(nothing is shown while typing; that is normal).")
        err_path = os.path.join(self.tmpdir, "err")
        with open(err_path, "w") as ef:
            rc = subprocess.run(self.opts + ["-o", "ControlMaster=yes", "-o", "ControlPersist=600",
                                             "-f", "-N", self.target],
                                stdout=subprocess.DEVNULL, stderr=ef).returncode
        if rc != 0:
            with open(err_path, encoding="utf-8", errors="replace") as f:
                lines = [l for l in f.read().splitlines() if l.strip()]
            fail("登录失败 / Login failed: " + (lines[-1] if lines else "未知错误 / unknown error"))
            raise Abort
        out = self.run("echo $(whoami)@$(hostname); cat /sys/block/mmcblk0/device/serial 2>/dev/null "
                       "|| cat /sys/block/mmcblk0/device/cid 2>/dev/null || cat /etc/machine-id 2>/dev/null; true")
        parts = out.stdout.decode(errors="replace").split()
        raw = re.sub(r"^0x", "", parts[1]) if len(parts) > 1 else ""
        self.id = re.sub(r"[^0-9A-Za-z]", "", raw) or "unknown"
        self.dir = os.path.join(BACKUP_ROOT, f"TDA4_{self.id}")
        ok(f"已登录 / Logged in: {parts[0] if parts else '?'}　板子编号 / Board ID: {self.id}")
        if self.id == "unknown":
            warn("读不到板子的硬件编号，备份将不区分板子存放。\n"
                 "Cannot read the board's hardware ID; backups will not be kept separate per board.")

    def run(self, cmd, data=None, check=True, timeout=120, detach=False):
        """在板子上执行命令。detach=True 时 ssh 不受 Ctrl+C / 关窗口影响（写文件时用）。
        Run a command on the board. With detach=True, ssh is not affected by Ctrl+C / window close (for writes)."""
        argv = self.opts + ["-o", "ControlMaster=no", "-o", "BatchMode=yes", self.target, cmd]
        kw = {"input": data} if data is not None else {"stdin": subprocess.DEVNULL}
        r = subprocess.run(argv, capture_output=True, timeout=timeout, start_new_session=detach, **kw)
        if check and r.returncode != 0:
            fail(f"板子上的命令执行失败 / Command failed on the board: {cmd[:80]}")
            msg = r.stderr.decode(errors="replace").strip()
            if msg:
                info(msg.splitlines()[-1])
            raise Abort
        return r

    def read(self, path):
        return self.run(f"cat {q(path)}").stdout

    def md5(self, path, check=True):
        r = self.run(f"md5sum {q(path)}", check=check, timeout=60)
        out = r.stdout.split()
        return out[0].decode() if r.returncode == 0 and out else ""

    def owner_mode(self, path):
        """原文件的所有者(uid:gid)和权限(八进制)，替换时保持不变。
        Owner (uid:gid) and mode (octal) of the original file, kept when replacing it."""
        parts = self.run(f"ls -ln {q(path)}").stdout.decode().split()
        mode = 0
        for i, ch in enumerate(parts[0][1:10]):
            if ch in "rwxst":
                mode |= 1 << (8 - i)
        return f"{parts[2]}:{parts[3]}", f"{mode:o}"

    def status(self):
        """开机标识、开机时长、目标文件 inode/ctime、ipilot 进程启动时间（都以板子时钟为准）。
        Boot ID, uptime, target file inode/ctime, ipilot process start time (all by the board's clock)."""
        script = (f'F={q(REMOTE_FILE)}; '
                  'echo "boot_id=$(cat /proc/sys/kernel/random/boot_id)"; '
                  'echo "uptime=$(cut -d" " -f1 /proc/uptime)"; '
                  'echo "now=$(date +%s)"; '
                  'echo "btime=$(grep btime /proc/stat | cut -d" " -f2)"; '
                  'echo "stat=$(stat -c "%i %Z" "$F")"; '
                  'for p in /proc/[0-9]*; do c=$(cat $p/comm 2>/dev/null); '
                  f'if [ "$c" = {q(PROCESS[:15])} ]; then echo "proc=${{p#/proc/}} $(cut -d" " -f22 $p/stat)"; fi; '
                  'done')
        st = {"boot_id": "", "uptime": 0.0, "now": 0, "btime": 0, "ino": None, "ctime": 0,
              "pid": None, "proc_start": None}
        for line in self.run(script).stdout.decode(errors="replace").splitlines():
            key, _, val = line.partition("=")
            try:
                if key == "boot_id":
                    st["boot_id"] = val.strip()
                elif key == "uptime":
                    st["uptime"] = float(val)
                elif key in ("now", "btime"):
                    st[key] = int(val)
                elif key == "stat":
                    st["ino"], st["ctime"] = _parse_stat(val)
                    st["ctime"] = st["ctime"] or 0
                elif key == "proc" and st["pid"] is None:
                    pid, ticks = val.split()
                    st["pid"] = int(pid)
                    st["proc_start"] = st["btime"] + int(ticks) / CLK_TCK
            except ValueError:
                pass
        return st

    def close(self):
        subprocess.run(self.opts + ["-O", "exit", self.target], capture_output=True, timeout=15)
        shutil.rmtree(self.tmpdir, ignore_errors=True)


def require_target(board):
    if board.run(f"[ -f {q(REMOTE_FILE)} ]", check=False).returncode == 0:
        return
    if board.run(f"[ -d {q(CFG_DIR)} ]", check=False).returncode != 0:
        fail(f"{board.host} 不是域控：上面没有 ipilot 的配置目录（{CFG_DIR}）。\n"
             f"{board.host} is not the controller: it has no ipilot config directory ({CFG_DIR}).")
        if board.host == load_last_host():
            forget_last_host()
        raise Abort
    fail(f"板子上找不到文件 / File not found on the board: {REMOTE_FILE}")
    dirs = board.run(f"ls -d {q(CFG_DIR)}/*json_cfg* 2>/dev/null", check=False).stdout.decode(errors="replace")
    if dirs.split():
        info("板子上有这些配置目录 / Config directories on the board: "
             + ", ".join(os.path.basename(d) for d in dirs.split()))
    info("如果这辆车不是 V27 HL，请修改程序开头「配置」一节里的 TARGET。\n"
         "If this car is not a V27 HL, change TARGET in the \"配置 / Configuration\" section at the top of the program.")
    raise Abort


# ---------------- JSON 参数 / JSON parameters ----------------
NUM = r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?"


def _value_re(key):
    return re.compile(r'("' + re.escape(key) + r'"\s*:\s*)(' + NUM + r')(?=\s*[,}\r\n])')


def parse_values(data, quiet=False):
    text = data.decode("utf-8", errors="replace")
    vals = {}
    for key, _ in CHANGES:
        n = len(re.findall(r'"' + re.escape(key) + r'"\s*:', text))
        found = _value_re(key).findall(text)
        if n != 1 or len(found) != 1:
            if not quiet:
                fail(f"参数 {key} 在文件里出现了 {n} 次（应为 1 次）或不是数字，为安全起见停止。\n"
                     f"Parameter {key} appears {n} time(s) in the file (should be once) or is not a number; "
                     "stopping to be safe.")
            raise Abort
        vals[key] = found[0][1]
    return vals


def apply_changes(text):
    """只替换需要修改的参数值，其余字符（缩进、换行、顺序）保持原样。
    Replace only the values that need changing; every other character (indentation, newlines, order) is kept."""
    for key, new in CHANGES:
        rx = _value_re(key)
        if same_number(rx.search(text).group(2), new):
            continue
        text, n = rx.subn(lambda m, v=new: m.group(1) + v, text)
        if n != 1:
            raise ValueError(f"{key} 替换了 {n} 处 / {key} replaced {n} times")
    json.loads(text)  # 改完后必须仍是合法 JSON / must still be valid JSON after the change
    return text


def is_test_values(vals):
    return bool(vals) and all(same_number(vals.get(k), v) for k, v in CHANGES)


def show_values(vals, label="当前值 / Current", expected=None, exp_label="目标值 / Target",
                good="✓ 已是目标值 / at target", bad="→ 需要修改 / to change"):
    """打印参数表。表头写成「中文 / English」，分两行显示。
    Print the parameter table. Column headers are given as "中文 / English" and shown on two lines."""
    expected = expected or dict(CHANGES)
    w = max(len(k) for k, _ in CHANGES)
    heads = [h.split(" / ", 1) + [""] for h in ("参数 / Parameter", label, exp_label)]
    cw = [max(6, _w(h[0]), _w(h[1])) for h in heads[1:]]
    for row in (0, 1):
        print(f"    {_pad(heads[0][row], w)}    {_pad(heads[1][row], cw[0], True)}"
              f"    {_pad(heads[2][row], cw[1], True)}".rstrip())
    for key, _ in CHANGES:
        cur, exp = vals[key], expected.get(key, "?")
        state = _c("32", good) if same_number(cur, exp) else _c("33", bad)
        print(f"    {key:<{w}}    {cur:>{cw[0]}}    {exp:>{cw[1]}}    {state}")


# ---------------- 备份 / 写入 / 记录 / Backup, write, record ----------------
def backup(board, reason, vals):
    step("备份到本机 / Backing up to this PC")
    while True:
        ts = datetime.now().strftime("%Y%m%d-%H%M%S")
        dest = os.path.join(board.dir, ts)
        if not os.path.exists(dest):
            break
        time.sleep(1)
    os.makedirs(dest)
    data = board.run(f"tar -C {q(CFG_PARENT)} -cf - {q(CFG_BASE)}", timeout=300).stdout
    r = subprocess.run(["tar", "-C", dest, "-xf", "-"], input=data, capture_output=True)
    if r.returncode != 0:
        fail("备份解包失败 / Failed to unpack the backup: " + r.stderr.decode(errors="replace").strip())
        raise Abort
    listing = board.run(f"cd {q(CFG_PARENT)} && find {q(CFG_BASE)} -type f -exec md5sum {{}} \\;").stdout
    remote = {}
    for line in listing.decode(errors="replace").splitlines():
        parts = line.split(None, 1)
        if len(parts) == 2:
            remote[parts[1].strip()] = parts[0]
    bad = []
    for rel, h in remote.items():
        p = os.path.join(dest, rel)
        if not os.path.isfile(p):
            bad.append(rel)
            continue
        with open(p, "rb") as f:
            if md5(f.read()) != h:
                bad.append(rel)
    if not remote or bad:
        fail(f"备份核对失败（{len(bad)} 个文件不一致），为安全起见停止，没有做任何修改。\n"
             f"Backup verification failed ({len(bad)} file(s) differ); stopping to be safe, nothing was changed.")
        raise Abort
    # 说明.txt：「原因:」这一行会被 backup_reason() 读取，格式和取值不能改；英文写在后面。
    # 说明.txt (notes): the "原因:" line is read by backup_reason(), so its format and value must not change;
    # the English version is appended after the Chinese lines.
    with open(os.path.join(dest, "说明.txt"), "w", encoding="utf-8") as f:
        f.write(f"备份时间: {datetime.now():%Y-%m-%d %H:%M:%S}\n"
                f"原因: {reason}\n"
                f"来源: {board.target}:{CFG_DIR}（板子编号 {board.id}）\n"
                f"{TARGET} 当时的参数:\n"
                + "".join(f"  {k} = {vals[k]}\n" for k, _ in CHANGES)
                + "还原方法: 运行「域控参数修改」，选 3「从备份还原」\n"
                + "\n"
                + f"Backup time: {datetime.now():%Y-%m-%d %H:%M:%S}\n"
                + f"Reason: {REASON_EN.get(reason, reason)}\n"
                + f"Source: {board.target}:{CFG_DIR} (board ID {board.id})\n"
                + f"Parameters in {TARGET} at that time: see above\n"
                + "How to restore: run \"Controller Parameter Tool\" and choose 3 \"Restore from backup\"\n")
    ok(f"已备份 {len(remote)} 个文件，逐个核对 md5 一致 / Backed up {len(remote)} files, md5 of each verified")
    info(f"备份位置 / Backup location: {dest}")
    return dest


def backup_reason(path):
    try:
        with open(os.path.join(path, "说明.txt"), encoding="utf-8") as f:
            for line in f:
                if line.startswith(("原因:", "用途:")):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return ""


def upload(board, data, expect_md5):
    """把 data 写到板子上的目标文件：先写临时文件并核对，再一次性替换原文件，最后 sync。
    返回写入后板子的状态 {boot_id, ino, ctime}，供「检查是否生效」使用。调用时放在 Critical() 里。
    Write data to the target file on the board: write a temp file and verify it, replace the original in one
    step, then sync. Returns the board state after writing {boot_id, ino, ctime} for the effect check.
    Call it inside Critical()."""
    path = REMOTE_FILE
    if board.md5(path) != expect_md5:
        fail("板子上的文件在读取之后又被改动过。为安全起见停止，没有做任何修改。\n"
             "The file on the board changed after it was read. Stopping to be safe; nothing was changed.")
        raise Abort
    owner, mode = board.owner_mode(path)
    tmp = path + TMP_SUFFIX
    new_md5 = md5(data)
    r = None
    try:
        if board.run(f"cat > {q(tmp)}", data=data, check=False, detach=True).returncode == 0:
            script = (f't={q(tmp)}; f={q(path)}; '
                      f'if [ "$(md5sum "$t" | cut -d" " -f1)" != "{new_md5}" ]; then rm -f "$t"; exit 3; fi; '
                      f'chown {owner} "$t"; chmod {mode} "$t"; '
                      f'mv -f "$t" "$f" || {{ rm -f "$t"; exit 4; }}; sync; echo DONE; '
                      'echo "boot_id=$(cat /proc/sys/kernel/random/boot_id)"; '
                      'echo "stat=$(stat -c "%i %Z" "$f")"')
            r = board.run(script, check=False, detach=True)
    except subprocess.TimeoutExpired:
        r = None
    if r is not None and b"DONE" in r.stdout:
        kv = _parse_kv(r.stdout.decode(errors="replace"))
        ino, ctime = _parse_stat(kv.get("stat"))
        post = {"boot_id": kv.get("boot_id", ""), "ino": ino, "ctime": ctime}
        ok("已写入板子并执行 sync / Written to the board and synced")
    else:
        # 没收到"写完"的确认：先删掉临时文件（防止迟到的替换），再读一次，弄清板子上现在是哪个版本
        # No "done" confirmation: delete the temp file first (prevents a late replace), then re-read to
        # find out which version is on the board now
        try:
            board.run(f"rm -f {q(tmp)}", check=False, timeout=30, detach=True)
            cur = board.md5(path, check=False)
        except subprocess.TimeoutExpired:
            cur = ""
        if cur == new_md5:
            warn("没收到写入完成的确认，但重新读取发现新文件已经写进去了。\n"
                 "No write confirmation was received, but re-reading shows the new file is in place.")
            board.run("sync", check=False, timeout=120, detach=True)
            st = board.status()
            post = {"boot_id": st["boot_id"], "ino": st["ino"], "ctime": st["ctime"]}
        elif cur == expect_md5:
            fail("写入没有完成，板子上仍是原来的文件，没有改动。\n"
                 "The write did not complete; the board still has the original file, nothing was changed.")
            raise Abort
        else:
            fail("写入过程被打断，无法确认板子上现在是哪个版本！请重新运行本程序，先看清当前值再操作。\n"
                 "The write was interrupted and the version now on the board is unknown! Run this program again "
                 "and check the current values before doing anything else.")
            raise Abort
    if board.md5(path) != new_md5:
        fail("核对失败：板子上的文件和预期不一致！请用「从备份还原」恢复，并联系技术人员。\n"
             "Verification failed: the file on the board is not as expected! Use \"Restore from backup\" "
             "and contact a technician.")
        raise Abort
    ok("核对通过：板子上的文件与本机生成的版本完全一致\n"
       "Verified: the file on the board is identical to the version generated on this PC")
    return post


def record_path(board):
    return os.path.join(board.dir, "最近一次操作.json")  # 最近一次操作（文件名不能改） / last operation (keep file name)


def save_record(board, action, data, values, post):
    """记下这次写入的内容和板子当时的开机标识、文件 inode/ctime，供「检查是否生效」使用。
    Record what was written plus the board's boot ID and file inode/ctime at that time, for the effect check."""
    rec = {"time": f"{datetime.now():%Y-%m-%d %H:%M:%S}", "action": action, "file": TARGET,
           "md5": md5(data), "values": values, "boot_id": post.get("boot_id", ""),
           "ino": post.get("ino"), "ctime": post.get("ctime"), "board": board.target}
    try:
        os.makedirs(board.dir, exist_ok=True)
        with open(record_path(board), "w", encoding="utf-8") as f:
            json.dump(rec, f, ensure_ascii=False, indent=2)
    except OSError as e:
        warn(f"操作记录没能保存（不影响板子上的修改）：{e}\n"
             f"Could not save the operation record (the change on the board is not affected): {e}")


def load_record(board):
    try:
        with open(record_path(board), encoding="utf-8") as f:
            rec = json.load(f)
        return rec if rec.get("file") == TARGET and isinstance(rec.get("values"), dict) else None
    except (OSError, ValueError):
        return None


# ---------------- 三个功能 / The three functions ----------------
def do_modify(board):
    step(f"读取板子上的当前值 / Reading current values on the board: {TARGET}")
    old = board.read(REMOTE_FILE)
    vals = parse_values(old)
    show_values(vals)
    todo = [k for k, v in CHANGES if not same_number(vals[k], v)]
    if not todo:
        print()
        ok("所有参数已经是目标值，不需要修改。 / All parameters are already at the target values; nothing to change.")
        rec = load_record(board)
        if not rec or rec.get("md5") != md5(old):
            info("（这台电脑没有这个文件的写入记录，检查时会按板子时间判断是否生效。）\n"
                 "(This PC has no write record for this file; the check will judge by the board's clock.)")
        info("如果已经重启过域控，可以运行本程序选 2「检查是否生效」。\n"
             "If the controller has already been rebooted, run this program and choose 2 \"Check whether it took effect\".")
        return
    print()
    if not ask_yes(f"确认把上面 {len(todo)} 个参数改成目标值？\n"
                   f"  Change the {len(todo)} parameter(s) above to the target values? (y/n) "):
        info("已取消，没有做任何修改。 / Cancelled; nothing was changed.")
        return

    bdir = backup(board, "修改前备份", vals)
    with open(os.path.join(bdir, CFG_BASE, TARGET), "rb") as f:
        if md5(f.read()) != md5(old):
            fail("备份里的文件和刚读到的不一致（板子上的文件可能刚被改过），为安全起见停止。\n"
                 "The file in the backup differs from what was just read (the file on the board may have just "
                 "changed); stopping to be safe.")
            raise Abort

    step("在本机生成修改后的文件并检查 / Generating and checking the modified file on this PC")
    try:
        new = apply_changes(old.decode("utf-8")).encode("utf-8")
    except (ValueError, UnicodeDecodeError) as e:
        fail(f"生成修改后的文件失败 / Failed to generate the modified file: {e}")
        raise Abort
    changed = [l for l in difflib.unified_diff(old.decode().splitlines(), new.decode().splitlines(),
                                               lineterm="", n=0)
               if l[:1] in "+-" and not l.startswith(("+++", "---"))]
    if len(changed) != 2 * len(todo):
        fail(f"改动行数不对（{len(changed)} 行），为安全起见停止。\n"
             f"Unexpected number of changed lines ({len(changed)}); stopping to be safe.")
        raise Abort
    for l in changed:
        info(("原 / old: " if l[0] == "-" else "新 / new: ") + l[1:].strip())
    ok("JSON 格式正确，只改动了上面这几行，其余内容一个字符没动\n"
       "JSON is valid; only the lines above changed, every other character is untouched")

    step("写入板子 / Writing to the board")
    new_vals = parse_values(new)
    with Critical():  # 写入和记录一气呵成，期间不会被 Ctrl+C / 关窗口打断 / write + record cannot be interrupted
        post = upload(board, new, md5(old))
        save_record(board, "修改", new, new_vals, post)
        log(f"修改/modify 板子/board {board.id}({board.host}) {TARGET}  "
            + ", ".join(f"{short(k)} {vals[k]}→{new_vals[k]}" for k in todo) + f"  备份/backup:{bdir}")
    step("从板子重新读取核对 / Re-reading from the board to verify")
    show_values(parse_values(board.read(REMOTE_FILE)), "现在值 / Now")
    print()
    ok("修改完成！ / Modification complete!")
    warn("新参数要在【重启域控】后才生效：请在车辆处于安全状态时重启域控。\n"
         "The new parameters take effect only after [rebooting the controller]: reboot it while the vehicle is in a safe state.")
    info("重启域控后，再运行本程序选 2「检查是否生效」确认。\n"
         "After rebooting the controller, run this program again and choose 2 \"Check whether it took effect\".")


def do_check(board):
    step(f"读取板子上的参数 / Reading the parameters on the board: {TARGET}")
    data = board.read(REMOTE_FILE)
    vals = parse_values(data)
    rec = load_record(board)
    st = board.status()
    action = rec["action"] if rec else "修改"   # 存的是中文值 / stored value is Chinese
    act_en = ACTION_EN.get(action, action)
    if rec:
        expected = rec["values"]
        src = (f"本程序在这块板子上最后一次{action}（{rec['time']}）\n"
               f"the last {act_en} made by this program on this board ({rec['time']})")
    else:
        expected = dict(CHANGES)
        src = ("程序里设定的目标值（这台电脑没有这块板子的修改记录）\n"
               "the target values set in this program (this PC has no change record for this board)")
    show_values(vals, "当前值 / Current", expected, "期望值 / Expected", "✓ 正确 / OK", "✗ 不对 / wrong")
    zh_src, en_src = src.split("\n", 1)
    info(f"期望值来自：{zh_src}\nExpected values come from: {en_src}")

    step("检查是否生效 / Checking whether it took effect")
    wrong = [k for k, _ in CHANGES if not same_number(vals[k], expected.get(k))]
    if wrong:
        fail(f"参数：有 {len(wrong)} 个不是期望值（{', '.join(short(k) for k in wrong)}）\n"
             f"Parameters: {len(wrong)} not at the expected value ({', '.join(short(k) for k in wrong)})")
    else:
        ok("参数：全部是期望值，重启后也还在 / Parameters: all as expected, still there after reboot")

    # 记录是否就对应板子上现在这个文件（内容相同，而且之后没被重新写过）
    # Does the record match the file now on the board (same content, and not rewritten since)?
    exact = bool(rec and rec.get("ino") is not None and md5(data) == rec.get("md5")
                 and (st["ino"], st["ctime"]) == (rec.get("ino"), rec.get("ctime")))
    if rec and exact:
        ok("文件：就是本程序最后一次写入的那个文件，之后没有被改动过\n"
           "File: exactly the file this program last wrote, unchanged since")
    elif rec:
        warn("文件：在本程序最后一次写入之后被重新写过（可能有人改过，或系统被重新刷过），下面按板子时间判断\n"
             "File: rewritten after this program's last write (someone may have changed it, or the system was "
             "reflashed); judging by the board's clock below")
    if exact:
        rebooted = st["boot_id"] != rec.get("boot_id")
        started_after = rebooted and st["proc_start"] is not None  # 重启后启动的进程，必然读的是新文件 / started after reboot ⇒ read the new file
    else:
        rebooted = st["btime"] > st["ctime"]
        started_after = st["proc_start"] is not None and st["proc_start"] > st["ctime"]

    uptime, uptime_en = fmt_duration(st["uptime"]), fmt_duration(st["uptime"], en=True)
    if rebooted:
        ok(f"域控：文件写入之后已经重启过（这次已开机 {uptime}）\n"
           f"Controller: rebooted since the file was written (up for {uptime_en})")
    else:
        warn(f"域控：文件写入之后还没有重启过（已连续开机 {uptime}），新参数还没有生效\n"
             f"Controller: not rebooted since the file was written (up for {uptime_en}); "
             "the new parameters are not in effect yet")
    if st["proc_start"] is None:
        fail(f"{PROCESS}：没有在运行（如果刚开机，等 1 分钟再检查一次）\n"
             f"{PROCESS}: not running (if it has just booted, wait 1 minute and check again)")
    else:
        ran = fmt_duration(st["now"] - st["proc_start"])
        ran_en = fmt_duration(st["now"] - st["proc_start"], en=True)
        if started_after:
            ok(f"{PROCESS}：正在运行（已运行 {ran}），是在文件写入之后启动的，已加载新配置\n"
               f"{PROCESS}: running (for {ran_en}), started after the file was written, so the new configuration is loaded")
        else:
            warn(f"{PROCESS}：正在运行（已运行 {ran}），但它是在文件写入之前启动的，还在用旧参数\n"
                 f"{PROCESS}: running (for {ran_en}), but it started before the file was written and still uses the old parameters")

    print()
    if not wrong and rebooted and started_after:
        if exact:
            ok(f"检查通过：参数正确，域控已重启，ipilot 已用新配置启动 —— {action}已生效。\n"
               f"Check passed: parameters correct, controller rebooted, ipilot started with the new configuration "
               f"— the {act_en} has taken effect.")
        else:
            ok(f"检查通过（按板子时间判断）：参数正确，文件写入后域控重启过、ipilot 也重新启动了，{action}应已生效。\n"
               f"Check passed (judged by the board's clock): parameters correct, and the controller rebooted and "
               f"ipilot restarted after the file was written; the {act_en} should be in effect.")
    elif wrong:
        fail("检查未通过：板子上的参数不是期望值。可以运行本程序选 1 重新修改。\n"
             "Check failed: the parameters on the board are not the expected values. Run this program and choose 1 "
             "to modify them again.")
    elif not rebooted:
        warn("参数已经写好，但还需要在车辆处于安全状态时【重启域控】才会生效。重启后再检查一次。\n"
             "The parameters are written, but take effect only after [rebooting the controller] while the vehicle "
             "is in a safe state. Check again after the reboot.")
    else:
        warn("参数正确、域控也重启过，但 ipilot 状态不正常，请稍等 1 分钟后再检查一次。\n"
             "Parameters are correct and the controller has rebooted, but ipilot is not in the expected state; "
             "wait 1 minute and check again.")


def do_restore(board):
    step(f"读取板子上的当前值 / Reading current values on the board: {TARGET}")
    cur = board.read(REMOTE_FILE)
    cur_vals = parse_values(cur)

    backups = []
    if os.path.isdir(board.dir):
        for ts in sorted(os.listdir(board.dir), reverse=True):
            f = os.path.join(board.dir, ts, CFG_BASE, TARGET)
            if os.path.isfile(f):
                with open(f, "rb") as fh:
                    data = fh.read()
                try:
                    vals = parse_values(data, quiet=True)
                except Abort:
                    vals = None
                backups.append({"ts": ts, "file": f, "data": data, "vals": vals,
                                "reason": backup_reason(os.path.join(board.dir, ts)),
                                "same": md5(data) == md5(cur)})
    originals = [b for b in backups if b["reason"] == "修改前备份"]
    ref = originals[0] if originals else None  # 最近一次修改之前的原始文件 / original file before the latest modification
    if ref and ref["vals"]:
        show_values(cur_vals, "当前值 / Current", ref["vals"], "修改前的值 / Original",
                    "✓ 已是修改前的值 / original", "≠ 不同 / different")
    else:
        show_values(cur_vals, "当前值 / Current", dict(CHANGES), "测试值 / Test",
                    "= 测试值 / test value", "≠ 测试值 / not test value")
    if not backups:
        fail(f"这台电脑上没有这块板子（编号 {board.id}）的备份。\n"
             f"This PC has no backups for this board (ID {board.id}).")
        raise Abort

    step(f"这台电脑上这块板子（编号 {board.id}）的备份，新的在前\n"
         f"Backups of this board (ID {board.id}) on this PC, newest first")
    default = None
    for i, b in enumerate(backups, 1):
        reason_en = REASON_EN.get(b["reason"])
        label = f"{b['reason']} / {reason_en}" if reason_en else (b["reason"] or "（无说明 / no description）")
        if b["reason"] == "还原前备份":
            label += "（撤销上次还原用：会写回当时的值 / for undoing the last restore: writes back the values at that time）"
        desc = ("  ".join(f"{short(k)}={b['vals'][k]}" for k, _ in CHANGES) if b["vals"]
                else "（读不出参数 / cannot read parameters）")
        if is_test_values(b["vals"]):
            desc += "  ← 修改后的测试值 / modified test values"
        if default is None and b is ref and not b["same"]:
            default = i
        print(f"    {i}) {fmt_ts(b['ts'])}  {label}")
        print(f"       {desc}" + (_c("2", "  ← 与板子当前相同 / same as on the board now") if b["same"] else ""))

    print()
    if ref and ref["same"]:
        ok("板子上已经是修改前的值，不需要还原。 / The board already has the original values; no restore needed.")
        info("（如果确实要写回别的备份，可以输入它的编号；直接回车退出。）\n"
             "(To write back a different backup anyway, enter its number; press Enter to exit.)")
    elif default is None:
        info("没有可以默认还原的「修改前备份」。如需写回其他备份，请输入编号；直接回车退出。\n"
             "There is no \"backup before modification\" to restore by default. To write back another backup, "
             "enter its number; press Enter to exit.")
    prompt = (f"要还原哪个备份？输入编号 [{default}]：\n  Which backup to restore? Enter number [{default}]: "
              if default else
              "要还原哪个备份？输入编号（直接回车退出）：\n  Which backup to restore? Enter number (Enter to exit): ")
    sel = ask(prompt, str(default) if default else "")
    if not sel:
        info("已退出，没有做任何修改。 / Exited; nothing was changed.")
        return
    if not sel.isdigit() or not 1 <= int(sel) <= len(backups):
        info("输入无效，已取消。 / Invalid input; cancelled.")
        return
    chosen = backups[int(sel) - 1]
    if chosen["same"]:
        ok("这个备份和板子上的当前文件一样，不需要还原。\n"
           "This backup is identical to the current file on the board; no restore needed.")
        return
    if chosen["vals"] is None:
        fail("这个备份里读不出参数，为安全起见不使用它。\n"
             "Cannot read the parameters in this backup; not using it, to be safe.")
        return
    if is_test_values(chosen["vals"]):
        warn("注意：这个备份里是修改后的测试值，选它等于重新把测试参数写回去！\n"
             "Note: this backup holds the modified test values; choosing it writes the test parameters back again!")
    if not ask_yes("确认用这个备份覆盖板子上的文件？\n  Overwrite the file on the board with this backup? (y/n) "):
        info("已取消，没有做任何修改。 / Cancelled; nothing was changed.")
        return

    bdir = backup(board, "还原前备份", cur_vals)  # 先把当前状态也备份一份，方便反悔 / back up the current state too, so it can be undone
    step("写入板子 / Writing to the board")
    data, new_vals = chosen["data"], chosen["vals"]
    with Critical():
        post = upload(board, data, md5(cur))
        save_record(board, "还原", data, new_vals, post)
        log(f"还原/restore 板子/board {board.id}({board.host}) {TARGET}  来自/from:{chosen['file']}  "
            + ", ".join(f"{short(k)} {cur_vals[k]}→{new_vals[k]}" for k, _ in CHANGES)
            + f"  还原前备份/backup before restore:{bdir}")
    step("从板子重新读取核对 / Re-reading from the board to verify")
    show_values(parse_values(board.read(REMOTE_FILE)), "现在值 / Now", new_vals, "备份值 / Backup",
                "✓ 已还原 / restored", "✗ 不对 / wrong")
    print()
    ok("还原完成！ / Restore complete!")
    warn("要在【重启域控】后才生效：请在车辆处于安全状态时重启域控。\n"
         "Takes effect only after [rebooting the controller]: reboot it while the vehicle is in a safe state.")
    info("重启域控后，可以运行本程序选 2「检查是否生效」确认。\n"
         "After rebooting the controller, run this program and choose 2 \"Check whether it took effect\" to confirm.")


# ---------------- 入口 / Entry point ----------------
MENU = [("1", "修改参数（改成上面的目标值）\nModify parameters (set them to the target values above)", "modify"),
        ("2", "检查是否生效（重启域控之后用）\nCheck whether it took effect (use after rebooting the controller)", "check"),
        ("3", "从备份还原（改回修改前的值）\nRestore from backup (set back the values from before the change)", "restore")]
ACTIONS = {"modify": do_modify, "check": do_check, "restore": do_restore}


def banner():
    print(_c("1", "=" * 64))
    print(_c("1", "  域控参数修改工具 / Controller Parameter Tool"))
    last = load_last_host()
    order = (([f"上次连接的 / last used {last}"] if last else []) + [h for h, _ in BOARD_ADDRS if h != last]
             + ["自动搜索 / auto search", "手动输入 / manual entry"])
    print(f"  找板子 / Board search：{' → '.join(order)}")
    print(f"  文件 / File：{TARGET}")
    print("  目标值 / Target values：")
    for k, v in CHANGES:
        print(f"    {k} → {v}")
    print(_c("1", "=" * 64))


def finish(rc, args):
    if "--no-wait" not in args and sys.stdin.isatty():
        try:
            input("\n按回车键关闭窗口… / Press Enter to close this window…")
        except (EOFError, KeyboardInterrupt, OSError, Hangup):
            pass
    return rc


def main():
    global AUTO_YES
    args = sys.argv[1:]
    AUTO_YES = "--yes" in args
    flags = {"--modify": "modify", "--check": "check", "--restore": "restore"}
    action = next((flags[a] for a in args if a in flags), None)
    signal.signal(signal.SIGHUP, _on_hangup)   # 直接关窗口 / window closed
    signal.signal(signal.SIGTERM, _on_hangup)  # 注销/关机 / logout / shutdown

    board, rc, hung = None, 0, False
    try:
        banner()
        if action is None:
            print()
            for key, label, _ in MENU:
                print(f"  {key}) " + _ml(label, 5))
            print("  q) 退出 / Quit")
            action = {k: a for k, _, a in MENU}.get(ask("请选择 / Choose [1]：", "1", on_eof="q"))
            if action is None:
                info("已退出。 / Exited.")
                return finish(0, args)
        host, needs_password = ensure_network()
        board = Board(host, needs_password)
        board.connect()
        require_target(board)
        save_last_host(board.host)
        ACTIONS[action](board)
    except Abort:
        rc = 1
        print()
        info("操作已中止。 / Operation aborted.")
    except KeyboardInterrupt:
        rc = 1
        print()
        info("已被中断。 / Interrupted.")
    except Hangup:
        rc, hung = 1, True
    except Exception as e:  # 意外错误也给出提示，而不是直接闪退 / show unexpected errors instead of just closing
        rc = 1
        fail(f"程序出错 / Program error: {e!r}")
    finally:
        try:
            if board:
                board.close()
        except BaseException:
            pass
        cleanup_temp_network()
    return rc if hung else finish(rc, args)


if __name__ == "__main__":
    sys.exit(main())
