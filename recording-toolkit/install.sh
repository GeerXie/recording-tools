#!/bin/bash
# =============================================================
# 录制工具合集 · 安装（每台电脑运行一次）：  bash install.sh
# Recording Toolkit · Installer (run once per computer):  bash install.sh
#
# 在这台电脑的【桌面】和【应用菜单】里放好这些工具：
# Puts these tools on this computer's desktop and in the application menu:
#   录制数据管理工具、磁盘空间监控、域控参数修改、摄像头开防火墙、录制工作流程、IBM 对象存储登录
#   Recording Data Manager, Disk Space Monitor, Controller Parameter Tool, Camera Firewall,
#   Recording Workflow, IBM Object Storage Login
#   另外：如果这台电脑上已经有厂商软件，也会创建「地平线J3」「XMT录制」的快捷方式
#   Also: if the vendor software is already on this computer, shortcuts for Horizon J3 and XMT Recording are created
#
# 适用于 Ubuntu 22.04 / 24.04 及更新版本。各台电脑之间的差异会自动处理：
# For Ubuntu 22.04 / 24.04 and later. Differences between computers are handled automatically:
#   · 用户名、桌面文件夹名不同（Desktop / 桌面 / Schreibtisch …）
#     Different user names and desktop folder names (Desktop / 桌面 / Schreibtisch …)
#   · 缺少的软件（PyQt5、终端等），会用 apt 一次装齐
#     Missing software (PyQt5, a terminal, …) is installed with apt in one go
#   · Ubuntu 的「桌面图标」扩展没开（没开时桌面上什么图标都不显示），会帮你打开
#     If Ubuntu's desktop-icons extension is off (then no icons show on the desktop), it is turned on
#   · 图标自带，不依赖系统图标主题
#     Icons are bundled and do not depend on the system icon theme
# 只安装程序，不会删除或改动你的数据、备份和各工具的设置。
# Installs programs only; your data, backups and tool settings are not deleted or changed.
# 可以重复运行：重复运行时会重新检查一遍，并补上缺的东西。
# Safe to run again: each run checks everything again and fills in whatever is missing.
# =============================================================
if [ -z "${BASH_VERSION:-}" ]; then echo "请用 bash 运行：bash install.sh / Please run with bash: bash install.sh"; exit 1; fi
set -u

BUNDLE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$BUNDLE/tools"
VERSION="$(cat "$BUNDLE/VERSION" 2>/dev/null || echo "未知 unknown")"
SHARE="$HOME/.local/share/recording-tools"   # 图标、终端启动器、安装记录 / icons, terminal launcher, install log
APPS="$HOME/.local/share/applications"         # 应用菜单 / application menu
BIN="$HOME/.local/bin"
TS="$(date +%Y%m%d-%H%M%S)"
LOG="$SHARE/install.log"
IBM_URL='https://cloud.ibm.com/login?redirect=%2Fobjectstorage%2Fcrn%253Av1%253Abluemix%253Apublic%253Acloud%2Dobject%2Dstorage%253Aglobal%253Aa%252F8a3aca82a7d34df39f54ab3316031757%253Af19560f0%2D842d%2D4659%2D8627%2Df87062c70b45%253A%253A%3Fbucket%3Daeb%2Dreplay%2Dupload%26bucketRegion%3Deu%2Dde%26endpoint%3Ds3%2Eeu%2Dde%2Ecloud%2Dobject%2Dstorage%2Eappdomain%2Ecloud%26paneId%3Dbucket%5Foverview'
DING_UUIDS="ding@rastersoft.com gtk4-ding@smedius.gitlab.com desktop-icons@csoriano"   # Ubuntu 的桌面图标扩展（新旧版本）/ Ubuntu desktop-icons extensions (old and new)

if [ "$(id -u)" -eq 0 ]; then
    echo "❌ 请不要用 sudo 运行本脚本。"
    echo "   Please do not run this script with sudo."
    echo "   用 sudo 会装到 root 用户下面，你自己的桌面上看不到图标。"
    echo "   With sudo everything goes to the root user, and no icons appear on your own desktop."
    echo "   请直接运行：bash install.sh（需要安装软件时，脚本会自己请你输入密码）"
    echo "   Just run: bash install.sh (the script asks for your password itself when it needs to install software)"
    exit 1
fi
if [ ! -d "$SRC" ]; then
    echo "❌ 找不到「tools」文件夹。请先把整个 zip 解压出来，再在解压出来的文件夹里运行本脚本。"
    echo "   The \"tools\" folder is missing. Extract the whole zip first, then run this script inside the extracted folder."
    exit 1
fi

# ---------------- 小工具函数 / Helper functions ----------------
ok()   { echo "  ✅ $*"; }
warn() { echo "  ⚠  $*"; }
bad()  { echo "  ❌ $*"; }
info() { echo "     $*"; }
has()  { command -v "$1" >/dev/null 2>&1; }
pretty() { case "$1" in "$HOME") echo "~";; "$HOME"/*) echo "~/${1#"$HOME"/}";; *) echo "$1";; esac; }
join() { local sep=$1 out="" x; shift; for x in "$@"; do out+="${out:+$sep}$x"; done; echo "$out"; }

find_desktop_dir() {   # 桌面文件夹：各台电脑、各种语言的系统名字不一样 / the desktop folder name differs by computer and language
    local d="" f="${XDG_CONFIG_HOME:-$HOME/.config}/user-dirs.dirs" c
    if has xdg-user-dir; then d="$(xdg-user-dir DESKTOP 2>/dev/null)"; fi
    if { [ -z "$d" ] || [ "${d%/}" = "$HOME" ]; } && [ -f "$f" ]; then
        d="$(sed -n 's/^XDG_DESKTOP_DIR="\(.*\)"[[:space:]]*$/\1/p' "$f" | tail -n1)"
        d="${d/#\$HOME/$HOME}"
    fi
    if [ -z "$d" ] || [ "${d%/}" = "$HOME" ]; then
        d=""
        for c in Desktop 桌面 Schreibtisch Bureau Escritorio Scrivania; do
            if [ -d "$HOME/$c" ]; then d="$HOME/$c"; break; fi
        done
    fi
    d="${d%/}"
    echo "${d:-$HOME/Desktop}"
}

find_terminal() {
    local t
    for t in gnome-terminal kgx ptyxis konsole xfce4-terminal mate-terminal x-terminal-emulator xterm; do
        if has "$t"; then echo "$t"; return 0; fi
    done
    return 1
}

pyqt_ok() { python3 -c 'import PyQt5.QtWidgets' >/dev/null 2>&1; }

ding_installed() {   # 看文件，不依赖桌面会话（通过 SSH 运行时也能判断）/ checks files, so it also works over SSH without a desktop session
    local u d
    for u in $DING_UUIDS; do
        for d in "$HOME/.local/share/gnome-shell/extensions" /usr/share/gnome-shell/extensions; do
            if [ -d "$d/$u" ]; then echo "$u"; return 0; fi
        done
    done
    return 1
}

ding_enabled() { gnome-extensions list --enabled 2>/dev/null | grep -qxF "$1"; }

gs_list_edit() {   # 键名 add|remove 扩展UUID：修改 org.gnome.shell 里的扩展列表 / key add|remove UUID: edit an extension list in org.gnome.shell
    has gsettings || return 1
    local cur new
    cur="$(gsettings get org.gnome.shell "$1" 2>/dev/null)" || return 1
    new="$(python3 -I -c '
import ast, sys
v, op, u = sys.argv[1], sys.argv[2], sys.argv[3]
v = v[4:] if v.startswith("@as ") else v
items = [x for x in ast.literal_eval(v) if x != u]
if op == "add":
    items.append(u)
print("[" + ", ".join(repr(x) for x in items) + "]")
' "$cur" "$2" "$3")" || return 1
    gsettings set org.gnome.shell "$1" "$new"
}

apt_install() {   # 一次装齐；失败就更新软件列表重试；还不行就逐个装，能装多少装多少
                  # install all at once; on failure update the package lists and retry; then install one by one
    local p failed=()
    local apt=(sudo apt-get -o DPkg::Lock::Timeout=180 install -y)
    if "${apt[@]}" "$@"; then return 0; fi
    echo "     第一次没装上，更新软件列表后重试… / First attempt failed, updating package lists and retrying…"
    sudo apt-get -o DPkg::Lock::Timeout=180 update
    if "${apt[@]}" "$@"; then return 0; fi
    for p in "$@"; do "${apt[@]}" "$p" || failed+=("$p"); done
    [ ${#failed[@]} -eq 0 ] && return 0
    bad "这些没装上 / Not installed: ${failed[*]}"
    return 1
}

# 写一个启动图标：应用菜单一份、桌面一份
# Write a launcher: one copy in the application menu, one on the desktop
#   mk 桌面上的文件名 菜单里的文件名 名称 说明 图标 工作目录 搜索关键词 命令 [参数...]
#   mk desktop-file menu-file name comment icon workdir keywords command [args...]
mk() {
    local desk_file=$1 menu_file=$2 name=$3 comment=$4 icon=$5 dir=$6 kw=$7
    shift 7
    local exec="" a f body
    for a in "$@"; do
        case "$a" in
            *[\"\`\$\\]*) bad "$name：路径里有 \" \` \$ \\ 这类字符，没法写进图标 / the path contains \" \` \$ \\ and cannot go into a launcher: $a"; return 1 ;;
        esac
        if [[ "$a" =~ ^[A-Za-z0-9_./=+-]+$ ]]; then exec+="${exec:+ }$a"; else exec+="${exec:+ }\"${a//%/%%}\""; fi
    done
    body="[Desktop Entry]
Version=1.0
Type=Application
Name=$name
Comment=$comment
Exec=$exec
Icon=$icon
Terminal=false
Categories=Utility;
Keywords=$kw"
    if [ -n "$dir" ]; then body+=$'\n'"Path=$dir"; fi
    for f in "$APPS/$menu_file" "$DESK/$desk_file"; do
        printf '%s\n' "$body" > "$f" && chmod 755 "$f" || { bad "$name：写不进 / cannot write $(pretty "$f")"; return 1; }
        if has desktop-file-validate; then
            local v; v="$(desktop-file-validate "$f" 2>&1 | grep -v -i 'hint:')"
            if [ -n "$v" ]; then warn "$name 的图标文件格式检查有提示 / launcher format check reported: $v"; fi
        fi
    done
    if [ "$GUI" = 1 ] && has gio; then
        gio set "$DESK/$desk_file" metadata::trusted true 2>/dev/null || true
    fi
    ok "$name"
}

# 旧版安装程序在桌面上用中文文件名创建过图标；换成英文文件名后删掉旧的，避免桌面上出现两个
# Older installers created desktop launchers with Chinese file names; remove them after the
# English-named ones exist so the desktop does not show duplicates.
#   drop_legacy 旧文件 Exec 里要包含的内容 / old-file text-its-Exec-must-contain
drop_legacy() {
    [ -f "$1" ] || return 0
    grep -q "^Exec=.*$2" "$1" 2>/dev/null || return 0
    rm -f "$1" && info "已删除旧图标 / Removed old launcher: $(pretty "$1")"
}

# 安装后检查一个工具：程序在不在、两个图标在不在、需要的软件有没有
# After installing, check one tool: program present, both launchers present, required software present
#   verify 名称 桌面文件 菜单文件 程序文件 需要的东西（pyqt term ssh nmcli open）
#   verify name desktop-file menu-file program needs (pyqt term ssh nmcli open)
verify() {
    local name=$1 df=$2 mf=$3 prog=$4 needs=$5 why=() n
    [ -e "$prog" ] || why+=("程序文件不存在 / program file missing: $(pretty "$prog")")
    [ -f "$mf" ] || why+=("应用菜单里没有图标 / no launcher in the application menu")
    [ -f "$df" ] || why+=("桌面上没有图标 / no launcher on the desktop")
    if [ -f "$df" ] && [ "$GUI" = 1 ] && has gio \
        && ! gio info -a metadata::trusted "$df" 2>/dev/null | grep -q 'trusted: true'; then
        why+=("桌面图标还没设成允许启动：第一次双击前右键图标 → 允许启动 / desktop launcher not yet trusted: before the first double-click, right-click it → Allow Launching")
    fi
    for n in $needs; do
        case $n in
            pyqt)  pyqt_ok        || why+=("缺少 PyQt5 / PyQt5 missing") ;;
            term)  find_terminal >/dev/null || why+=("缺少终端程序 / no terminal program") ;;
            ssh)   has ssh        || why+=("缺少 ssh / ssh missing") ;;
            nmcli) has nmcli      || why+=("缺少 nmcli（NetworkManager），板子不在同一网段时没法临时加地址 / nmcli (NetworkManager) missing: cannot add a temporary address when the board is on another subnet") ;;
            open)  has xdg-open || has google-chrome || why+=("缺少 xdg-open，打不开网页 / xdg-open missing: cannot open web pages") ;;
        esac
    done
    if [ ${#why[@]} -eq 0 ]; then
        RESULTS+=("✅ $name")
    else
        RESULTS+=("❌ $name：$(join '；' "${why[@]}")")
        FAILED=1
    fi
}

stage_tool() {   # 复制到临时文件夹，并把说明文档里原来那台电脑的路径换成这台电脑的
                 # copy to a temp folder and replace the original computer's paths in the docs with this computer's
    local f home_esc
    cp -R "$SRC/$1" "$STAGE/$1" || return 1
    find "$STAGE/$1" -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null
    home_esc="$(printf '%s' "$HOME" | sed -e 's/[\\|&]/\\&/g')"
    grep -rlI --include='*.html' --include='*.md' --include='*.txt' '/home/chuyun' "$STAGE/$1" 2>/dev/null |
        while IFS= read -r f; do sed -i "s|/home/chuyun|$home_esc|g" "$f"; done
}

install_dir() {   # 整理好的文件夹 目标文件夹：内容相同就跳过，不同就把旧版改名保留
                  # staged-folder target-folder: skip if identical, otherwise keep the old one under a new name
    local name; name="$(basename "$2")"
    if [ -d "$2" ] && diff -rq -x __pycache__ "$1" "$2" >/dev/null 2>&1; then
        ok "$name：已是最新 / up to date"; return 0
    fi
    if [ -e "$2" ]; then
        mv "$2" "$2.old-$TS" && info "原来的 $name 改名为 $name.old-$TS 保留（确认新版能用后可以删掉）/ Kept the previous $name as $name.old-$TS (delete it once the new version works)"
    fi
    cp -R "$1" "$2" && ok "$name → $(pretty "$2")"
}

install_file() {   # 源文件 目标文件 / source target
    if [ -f "$2" ] && cmp -s "$1" "$2"; then chmod 755 "$2"; ok "$(basename "$2")：已是最新 / up to date"; return 0; fi
    if [ -f "$2" ]; then cp -p "$2" "$2.old-$TS" && info "原来的 $(basename "$2") 备份为 / Backed up the previous file as $(basename "$2").old-$TS"; fi
    install -m 755 "$1" "$2" && ok "$(basename "$2") → $(pretty "$2")"
}

find_in_home() {   # 在家目录里找厂商软件（跳过隐藏文件夹、snap、旧版备份），多个时取版本号最大的
                   # find vendor software in the home folder (skipping hidden folders, snap and old backups); if several, take the highest version
    # 按路径里的版本号（如 XMT2-4.0.0.0 里的 4.0.0.0）比大小，不按整条路径排序：
    # 整条路径排序时 ~/Downloads 会排在 ~/Desktop 后面，结果选到旧版本。
    # Compare the version number in the path (e.g. 4.0.0.0 in XMT2-4.0.0.0), not the whole path:
    # sorting whole paths puts ~/Downloads after ~/Desktop and picks an older version.
    local p
    find "$HOME" -maxdepth 7 \( -path "$HOME/.*" -o -path "$HOME/snap" -o -name '*.旧版-*' -o -name '*.old-*' \) -prune \
        -o -type f -path "$1" -print 2>/dev/null |
        while IFS= read -r p; do
            printf '%s\t%s\n' "$(grep -oE '[0-9]+(\.[0-9]+)+' <<<"$p" | head -n1)" "$p"
        done | sort -t $'\t' -k1,1V | tail -n1 | cut -f2-
}

existing_target() {   # 桌面上已有的图标指向的脚本：文件还在、而且是要找的那个程序，就沿用（尊重原来的选择）
                      # if an existing desktop launcher points to a script that still exists and is the right program, reuse it
    local line p
    [ -f "$1" ] || return 1
    line="$(grep -m1 '^Exec=' "$1")" || return 1
    p="${line#Exec=}"; p="${p#* }"; p="${p#\"}"; p="${p%\"}"
    case "$p" in $2) [ -f "$p" ] && echo "$p" ;; *) return 1 ;; esac
}

# ---------------- 主流程 / Main ----------------
main() {
    local os de session PKGS=() WHY=() t
    RESULTS=()
    FAILED=0
    PENDING=0
    GUI=0
    if [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then GUI=1; fi
    DESK="$(find_desktop_dir)"
    os="$(. /etc/os-release 2>/dev/null; echo "${PRETTY_NAME:-未知系统 unknown OS}")"
    de="${XDG_CURRENT_DESKTOP:-}"
    session="${XDG_SESSION_TYPE:-}"
    NEED_DING=0
    case "$de" in
        *GNOME*) NEED_DING=1 ;;
        "") if [ "$GUI" = 0 ] && has gnome-shell; then NEED_DING=1; fi ;;
    esac

    echo "======== 安装录制工具合集（版本 $VERSION）/ Installing Recording Toolkit (version $VERSION) ========"
    echo
    echo "[1/5] 这台电脑 / This computer"
    info "系统 OS: $os    桌面 Desktop: ${de:-未检测到 not detected}${session:+ ($session)}    用户 User: $(id -un)"
    info "桌面文件夹 / Desktop folder: $(pretty "$DESK")"
    if [ "$GUI" = 0 ]; then
        warn "没有检测到图形桌面（可能是通过 SSH 运行的）。程序照常安装，"
        info "但「允许启动」和桌面图标扩展要在这台电脑的桌面上打开终端，再运行一次本脚本才能设置好。"
        info "No graphical desktop detected (probably running over SSH). Programs are installed as usual,"
        info "but \"Allow Launching\" and the desktop-icons extension can only be set up by running this script again in a terminal on this computer's desktop."
    fi

    echo
    echo "[2/5] 检查需要的软件 / Checking required software"
    if ! has python3; then PKGS+=(python3); WHY+=("python3"); fi
    if ! pyqt_ok; then PKGS+=(python3-pyqt5); WHY+=("PyQt5（录制数据管理工具、磁盘空间监控 / Recording Data Manager, Disk Space Monitor）"); fi
    if ! has ssh; then PKGS+=(openssh-client); WHY+=("ssh（域控参数修改、摄像头开防火墙 / Controller Parameter Tool, Camera Firewall）"); fi
    if ! find_terminal >/dev/null; then PKGS+=(gnome-terminal); WHY+=("终端 terminal（域控参数修改、摄像头开防火墙 / Controller Parameter Tool, Camera Firewall）"); fi
    if ! has xdg-open; then PKGS+=(xdg-utils); WHY+=("xdg-open（打开网页 / opening web pages）"); fi
    if ! has notify-send; then PKGS+=(libnotify-bin); WHY+=("notify-send（磁盘空间监控的桌面提醒 / Disk Space Monitor notifications）"); fi
    if ! has paplay; then PKGS+=(pulseaudio-utils); WHY+=("paplay（磁盘空间监控的提示音 / Disk Space Monitor alert sound）"); fi
    if ! has lsof; then PKGS+=(lsof); WHY+=("lsof（录制数据管理工具判断文件是否还在录制 / Recording Data Manager checks whether a file is still being recorded）"); fi
    if [ "$NEED_DING" = 1 ] && ! ding_installed >/dev/null; then
        PKGS+=(gnome-shell-extension-desktop-icons-ng); WHY+=("桌面图标扩展（没有它，桌面上不显示任何图标）/ desktop-icons extension (without it no icons show on the desktop)")
    fi
    if [ ${#PKGS[@]} -eq 0 ]; then
        ok "都有了 / All present"
    else
        warn "缺少 / Missing: $(join '、' "${WHY[@]}")"
        if has apt-get; then
            info "现在安装 / Installing now: ${PKGS[*]}"
            info "需要联网；如果要求输入密码，请输入这台电脑的开机密码（输入时屏幕上不显示，是正常的）"
            info "Needs internet. If asked for a password, enter this computer's login password (nothing is shown while typing; that is normal)."
            if apt_install "${PKGS[@]}"; then
                ok "安装完成 / Installed"
            else
                warn "有软件没装上：请联网后重新运行本脚本（其他工具照常安装）"
                info "Some software was not installed: connect to the internet and run this script again (the other tools are installed as usual)."
            fi
        else
            bad "这台电脑没有 apt，请手动安装 / This computer has no apt, please install manually: ${PKGS[*]}"
        fi
    fi
    if ! has nmcli; then
        warn "没有 nmcli（NetworkManager）：域控参数修改在板子不在同一网段时，没法临时添加网口地址"
        info "nmcli (NetworkManager) missing: the Controller Parameter Tool cannot add a temporary interface address when the board is on another subnet."
    fi

    echo
    echo "[3/5] 复制程序 / Copying programs"
    for t in mcap-upload-tracker disk-monitor board-param-tool recording-workflow; do
        if stage_tool "$t"; then install_dir "$STAGE/$t" "$HOME/$t"; else bad "$t：复制失败 / copy failed"; fi
    done
    rm -rf "$STAGE"
    chmod 755 "$HOME/mcap-upload-tracker/run.sh" "$HOME/mcap-upload-tracker/mcap_tool.py" \
              "$HOME/disk-monitor/disk_monitor.py" "$HOME/board-param-tool/board_param_tool.py" 2>/dev/null
    if [ -d "$HOME/录制工作流程" ]; then
        info "录制工作流程网页现在装在 ~/recording-workflow；旧的 ~/录制工作流程 不再使用，可以删掉"
        info "The Recording Workflow page now lives in ~/recording-workflow; the old ~/录制工作流程 is no longer used and can be deleted."
    fi
    NEW_DESK=0
    if [ ! -d "$DESK" ]; then NEW_DESK=1; fi
    mkdir -p "$BIN" "$SHARE/icons" "$APPS" "$DESK"
    install_file "$SRC/camera-firewall/camera-firewall.sh" "$BIN/camera-firewall.sh"
    if [ -x "$BIN/rclone" ]; then
        ok "rclone：这台电脑已经有了，保留原来的 / already on this computer, keeping it"
    elif [ "$(uname -m)" = x86_64 ]; then
        install -m 755 "$SRC/rclone/rclone" "$BIN/rclone" && ok "rclone → ~/.local/bin/（备份硬盘、上传云端要用 / used for drive backup and cloud upload）"
    else
        warn "这台电脑不是 x86_64（$(uname -m)），合集里的 rclone 用不了：请装对应版本的 rclone 到 ~/.local/bin/rclone"
        info "This computer is not x86_64 ($(uname -m)), so the bundled rclone cannot run: install a matching rclone to ~/.local/bin/rclone"
    fi
    cp -f "$SRC/common/icons/"*.png "$SHARE/icons/" && install -m 755 "$SRC/common/run-in-terminal.sh" "$SHARE/run-in-terminal.sh" \
        && echo "$VERSION" > "$SHARE/version" && ok "图标、终端启动器 / icons, terminal launcher → $(pretty "$SHARE")"

    echo
    echo "[4/5] 创建图标（桌面 + 应用菜单）/ Creating launchers (desktop + application menu)"
    local I="$SHARE/icons" T="$SHARE/run-in-terminal.sh" BROWSER=xdg-open
    if has google-chrome; then BROWSER=google-chrome; fi
    mk mcap-upload-tracker.desktop mcap-upload-tracker.desktop "录制数据管理工具 / Recording Data Manager" \
        "整理录制数据、备份到移动硬盘、上传 IBM 云存储 / Organize recordings, back up to an external drive, upload to IBM Cloud Object Storage" \
        "$I/mcap-upload-tracker.png" "$HOME/mcap-upload-tracker" "录制;数据;备份;上传;mcap;recording;data;backup;upload;" \
        bash "$HOME/mcap-upload-tracker/run.sh"
    mk Disk-Monitor.desktop disk-monitor.desktop "磁盘空间监控 / Disk Space Monitor" \
        "实时显示系统盘剩余空间，快满时提醒 / Shows free space on the system disk live and warns when it is nearly full" \
        "$I/disk-monitor.png" "$HOME/disk-monitor" "磁盘;空间;监控;disk;space;monitor;" \
        python3 "$HOME/disk-monitor/disk_monitor.py"
    mk board-param-tool.desktop board-param-tool.desktop "域控参数修改 / Controller Parameter Tool" \
        "修改、检查、还原 TDA4 域控 v27hl 的 FCTB 测试参数 / Change, check and restore the FCTB test parameters of the TDA4 domain controller v27hl" \
        "$I/board-param-tool.png" "$HOME/board-param-tool" "域控;参数;TDA4;FCTB;controller;parameter;" \
        bash "$T" "域控参数修改 / Controller Parameter Tool" python3 "$HOME/board-param-tool/board_param_tool.py"
    mk camera-firewall.desktop camera-firewall.desktop "摄像头开防火墙 / Camera Firewall" \
        "登录摄像头板子 172.168.2.60，打开防火墙（XMT 连不上时用；刚刷完 IDC 软件选 2）/ Log in to the camera board 172.168.2.60 and open its firewall (use when XMT cannot connect; choose 2 right after flashing IDC software)" \
        "$I/camera-firewall.png" "$HOME" "摄像头;防火墙;XMT;camera;firewall;" \
        bash "$T" "摄像头开防火墙 / Camera Firewall" bash "$BIN/camera-firewall.sh"
    mk recording-workflow.desktop recording-workflow.desktop "录制工作流程 / Recording Workflow" \
        "每天录数据的步骤说明（网页）/ Step-by-step guide for daily data recording (web page)" \
        "$I/recording-workflow.png" "" "录制;流程;说明;recording;workflow;guide;" \
        "$BROWSER" "$HOME/recording-workflow/index.html"
    mk IBM-COS-Login.desktop ibm-cos-login.desktop "IBM 对象存储登录 / IBM Object Storage Login" \
        "打开 IBM Cloud 上传数据的存储桶页面 / Opens the IBM Cloud bucket page for uploaded data" \
        "$I/cloud-login.png" "" "IBM;云;上传;登录;cloud;upload;login;" \
        "$BROWSER" "$IBM_URL"
    drop_legacy "$DESK/摄像头开防火墙.desktop" "camera-firewall.sh"
    drop_legacy "$DESK/录制工作流程.desktop" "录制工作流程/index.html"
    update-desktop-database "$APPS" >/dev/null 2>&1 || true

    echo
    echo "     厂商软件的快捷方式（要先把厂商软件拷到这台电脑的家目录里）："
    echo "     Vendor software shortcuts (copy the vendor software into this computer's home folder first):"
    local J3 XMT d icon
    J3="$(existing_target "$DESK/ADAS-Client.desktop" '*/adas-client-ui.sh' || find_in_home '*/matrix-client*/adas-client-ui.sh')"
    if [ -n "$J3" ]; then
        d="$(dirname "$J3")"
        icon="$d/clayer_res/car1.png"; [ -f "$icon" ] || icon="$I/horizon-j3.png"
        mk ADAS-Client.desktop horizon-j3.desktop "地平线J3 / Horizon J3" "地平线 J3 客户端（matrix-client-v3）/ Horizon J3 client (matrix-client-v3)" \
            "$icon" "$d" "地平线;J3;ADAS;Horizon;" bash "$J3" && info "（用的是 / using: $(pretty "$J3")）"
    else
        info "没找到地平线J3（matrix-client-v3），跳过。拷到这台电脑后重新运行本脚本即可。"
        info "Horizon J3 (matrix-client-v3) not found, skipped. Copy it to this computer and run this script again."
    fi
    XMT="$(existing_target "$DESK/XMT-Record.desktop" '*/xmt2target/start.sh' || find_in_home '*/xmt2target/start.sh')"
    if [ -n "$XMT" ]; then
        mk XMT-Record.desktop xmt-record.desktop "XMT录制 / XMT Recording" "XMT2 录制 / XMT2 recording" \
            "$I/xmt-record.png" "$(dirname "$XMT")" "XMT;录制;recording;" sh "$XMT" && info "（用的是 / using: $(pretty "$XMT")）"
    else
        info "没找到 XMT（xmt2target/start.sh），跳过。拷到这台电脑后重新运行本脚本即可。"
        info "XMT (xmt2target/start.sh) not found, skipped. Copy it to this computer and run this script again."
    fi

    echo
    echo "[5/5] 让桌面显示图标 / Making the desktop show icons"
    local DING_STATUS uuid i
    if [ "$NEED_DING" = 0 ]; then
        if [ -n "$de" ]; then
            DING_STATUS="ℹ  桌面环境是 $de，不是 GNOME：桌面图标由它自己显示。桌面上看不到的话，用应用菜单启动 / The desktop environment is $de, not GNOME: it shows desktop icons itself. If you cannot see them, start the tools from the application menu"
        else
            DING_STATUS="⚠  没有检测到桌面环境，没法检查桌面图标 / No desktop environment detected, cannot check desktop icons"
        fi
    elif ! uuid="$(ding_installed)"; then
        DING_STATUS="❌ 桌面图标扩展没装上，桌面上不会显示图标：先从应用菜单启动；联网后重新运行本脚本会再装一次 / The desktop-icons extension is not installed, so no icons show on the desktop: use the application menu for now; run this script again when online to retry"
        FAILED=1
    elif [ "$GUI" = 0 ] || ! has gnome-extensions; then
        DING_STATUS="⚠  没在图形桌面里运行，没法检查桌面图标扩展：请在这台电脑的桌面上打开终端，再运行一次 bash install.sh / Not running in a graphical desktop, cannot check the desktop-icons extension: open a terminal on this computer's desktop and run bash install.sh again"
    elif ding_enabled "$uuid"; then
        DING_STATUS="✅ 桌面图标扩展已开启 / Desktop-icons extension is on ($uuid)"
    else
        gnome-extensions enable "$uuid" >/dev/null 2>&1
        for i in 1 2 3; do ding_enabled "$uuid" && break; sleep 1; done
        if ding_enabled "$uuid"; then
            DING_STATUS="✅ 桌面图标扩展原来没开（所以桌面上不显示图标），已经帮你打开 / The desktop-icons extension was off (that is why no icons showed) and has been turned on ($uuid)"
        elif gs_list_edit enabled-extensions add "$uuid" && gs_list_edit disabled-extensions remove "$uuid"; then
            DING_STATUS="⚠  桌面图标扩展刚装好，要【注销并重新登录】后桌面才会显示图标（应用菜单里现在就能用）/ The desktop-icons extension was just installed: log out and back in to see desktop icons (the application menu works now)"
        else
            DING_STATUS="❌ 没能打开桌面图标扩展：请打开「扩展」应用，把 Desktop Icons NG (DING) 打开 / Could not turn on the desktop-icons extension: open the Extensions app and enable Desktop Icons NG (DING)"
            FAILED=1
        fi
    fi
    echo "  $DING_STATUS"
    case "$DING_STATUS" in "⚠"*) PENDING=1 ;; esac

    verify "录制数据管理工具 / Recording Data Manager"     "$DESK/mcap-upload-tracker.desktop" "$APPS/mcap-upload-tracker.desktop" "$HOME/mcap-upload-tracker/mcap_tool.py"       "pyqt"
    verify "磁盘空间监控 / Disk Space Monitor"             "$DESK/Disk-Monitor.desktop"        "$APPS/disk-monitor.desktop"        "$HOME/disk-monitor/disk_monitor.py"           "pyqt"
    verify "域控参数修改 / Controller Parameter Tool"      "$DESK/board-param-tool.desktop"    "$APPS/board-param-tool.desktop"    "$HOME/board-param-tool/board_param_tool.py"   "term ssh nmcli"
    verify "摄像头开防火墙 / Camera Firewall"              "$DESK/camera-firewall.desktop"     "$APPS/camera-firewall.desktop"     "$BIN/camera-firewall.sh"                      "term ssh"
    verify "录制工作流程 / Recording Workflow"             "$DESK/recording-workflow.desktop"  "$APPS/recording-workflow.desktop"  "$HOME/recording-workflow/index.html"          "open"
    verify "IBM 对象存储登录 / IBM Object Storage Login"   "$DESK/IBM-COS-Login.desktop"       "$APPS/ibm-cos-login.desktop"       "$SHARE/icons/cloud-login.png"                 "open"
    if [ -n "$J3" ];  then verify "地平线J3 / Horizon J3"   "$DESK/ADAS-Client.desktop" "$APPS/horizon-j3.desktop" "$J3" ""; fi
    if [ -n "$XMT" ]; then verify "XMT录制 / XMT Recording" "$DESK/XMT-Record.desktop"  "$APPS/xmt-record.desktop" "$XMT" ""; fi

    if [ "$GUI" = 0 ]; then
        RESULTS+=("⚠  桌面图标还没设成「允许启动」：在这台电脑的桌面上打开终端，再运行一次 bash install.sh / Desktop launchers are not yet set to Allow Launching: open a terminal on this computer's desktop and run bash install.sh again")
        PENDING=1
    fi
    case "$DING_STATUS" in "✅"*) ;; *) RESULTS+=("$DING_STATUS") ;; esac

    echo
    if [ "$FAILED" = 1 ]; then
        echo "======== 安装完成，但有问题（见下面 ❌）/ Installed, but with problems (see ❌ below) ========"
    elif [ "$PENDING" = 1 ]; then
        echo "======== 程序已装好，还差一步（见下面 ⚠）/ Programs installed, one step left (see ⚠ below) ========"
    else
        echo "======== 安装完成，检查全部通过 / Installed, all checks passed ========"
    fi
    for i in "${RESULTS[@]}"; do echo "  $i"; done
    echo
    echo "  图标在两个地方 / Launchers are in two places:"
    echo "    · 桌面 / Desktop ($(pretty "$DESK"))"
    if [ "$NEW_DESK" = 1 ]; then
        echo "      桌面文件夹是这次新建的：如果桌面上没看到图标，注销并重新登录一次"
        echo "      The desktop folder was just created: if you see no icons, log out and back in once"
    fi
    echo "    · 应用菜单：按 Super 键（Windows 键），输入「录制」「域控」「磁盘」等就能搜到；"
    echo "      右键 → 添加到收藏夹，可以固定在左边的 Dock 上"
    echo "    · Application menu: press the Super (Windows) key and type e.g. \"recording\", \"controller\" or \"disk\";"
    echo "      right-click → Add to Favorites pins it to the Dock on the left"
    echo "  录制数据管理工具：第一次使用请在「设置」页填写数据目录、硬盘和 IBM 云存储密钥。"
    echo "  Recording Data Manager: before first use, fill in the data folder, drive and IBM Cloud Object Storage keys on the Settings tab."
    echo "  安装记录 / Install log: $(pretty "$LOG")"
    return "$FAILED"
}

mkdir -p "$SHARE"
{ echo; echo "===== $(date '+%F %T') 安装版本 / installing version $VERSION（从 / from $BUNDLE）====="; } >> "$LOG"
STAGE="$(mktemp -d)"            # 复制程序时用的临时文件夹（trap 放在这里：放进 main 会吞掉退出码）
                                # temp folder for copying programs (trap set here: inside main it would swallow the exit code)
trap 'rm -rf "$STAGE"' EXIT
main "$@" 2>&1 | tee -a "$LOG"
exit "${PIPESTATUS[0]}"
