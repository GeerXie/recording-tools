#!/usr/bin/env bash
# =============================================================
# 摄像头板子 · 开防火墙
#   1) 开防火墙：SSH 进板子执行 iptables -P INPUT ACCEPT（平时用，直接回车）
#   2) 刚刷完 IDC 软件：先删掉电脑里存的旧板子密钥，再开防火墙
#      （刷机后板子会换一把新的 SSH 密钥，电脑里的旧密钥会导致
#        「Host key verification failed」。不需要重新申请任何密钥。）
#   选 1 时如果发现密钥变了，也会问你要不要重置，不用记该选哪个。
# 全程显示：连接 → 命令发出 → 板子返回状态 → 当前防火墙策略(验证)。
# 由桌面图标「摄像头开防火墙」调用，也可在终端直接运行本文件。
# 要改 IP / 用户名，改下面两行即可。
#
# Camera board · Camera Firewall (open the firewall)
#   1) Open the firewall: SSH into the board and run iptables -P INPUT ACCEPT (normal use, just press Enter)
#   2) Just flashed the IDC software: first delete the old board key stored on this PC, then open the firewall
#      (after flashing, the board has a new SSH host key and the old one stored on this PC causes
#       "Host key verification failed". No new key needs to be requested.)
#   If option 1 finds that the key has changed, it also offers to reset it, so you don't need to remember which to pick.
# Shows every step: connect → command sent → status returned by the board → current firewall policy (check).
# Started by the desktop icon "摄像头开防火墙 / Camera Firewall"; this file can also be run directly in a terminal.
# To change the IP / user name, edit the two lines below.
# =============================================================
BOARD_USER="root"
BOARD_IP="${CAMFW_IP:-172.168.2.60}"

KNOWN_HOSTS="${CAMFW_KNOWN_HOSTS:-$HOME/.ssh/known_hosts}"   # 两个 CAMFW_ 变量只在测试时用 / the two CAMFW_ variables are for testing only
# 文件名是旧版本已在用的，不要改 / file name already used by earlier versions; do not rename (= "board ID of the last connection")
STATE_FILE="$HOME/.config/camera-firewall/上次连接的板子编号"
TMP=$(mktemp -d) || exit 1
trap 'rm -rf "$TMP"' EXIT
RESET_DONE=0

pause_exit() {
    echo
    read -n1 -r -p "按任意键关闭本窗口… / Press any key to close this window…" _ 2>/dev/null
    echo
    exit "$1"
}

# 删掉电脑里存的这块板子的旧密钥（ssh-keygen 会自动把原文件备份成 known_hosts.old）
# Delete the old key of this board stored on this PC (ssh-keygen backs up the original file as known_hosts.old)
reset_key() {
    echo "[本机 / PC] → 删除电脑里存的旧板子密钥 / Deleting the old board key stored on this PC (${BOARD_IP}) ..."
    if ssh-keygen -F "$BOARD_IP" -f "$KNOWN_HOSTS" >/dev/null 2>&1; then
        if ssh-keygen -f "$KNOWN_HOSTS" -R "$BOARD_IP" >/dev/null 2>&1; then
            echo "        已删除（原文件备份为 $(basename "$KNOWN_HOSTS").old），下面连接时会自动记住新密钥"
            echo "        Deleted (original file backed up as $(basename "$KNOWN_HOSTS").old); the new key will be remembered on connect"
        else
            echo "❌ 删除旧密钥失败。可以在终端里手动运行："
            echo "   Failed to delete the old key. You can run this manually in a terminal:"
            echo "   ssh-keygen -f \"$KNOWN_HOSTS\" -R $BOARD_IP"
            return 1
        fi
    else
        echo "        电脑里没有存这块板子的密钥，不用删 / No key stored for this board on this PC; nothing to delete"
    fi
    RESET_DONE=1
    echo
}

# 远端命令：用绝对路径(板子非交互 PATH 不含 /usr/sbin)，并逐步回显状态。
# Remote command: uses absolute paths (the board's non-interactive PATH lacks /usr/sbin) and echoes each step.
# 注意 / Note:「板子编号: 」这一行的格式会被下面的 sed 解析，不能改；这段文字里不能出现单引号。
#   The "板子编号: " line is parsed by the sed below and must keep its format; no single quotes allowed in this text.
REMOTE='
IPT=/usr/sbin/iptables
[ -x "$IPT" ] || IPT=/sbin/iptables
[ -x "$IPT" ] || IPT=iptables
SN=$(cat /sys/block/mmcblk0/device/serial 2>/dev/null)
echo "[板子] 已登录   : $(whoami)@$(hostname)   板子编号: ${SN:-未知}"
echo "[Board] Logged in : $(whoami)@$(hostname)   board ID: ${SN:-unknown}"
echo "[板子 / Board] 发送命令 / Sending command : iptables -P INPUT ACCEPT"
$IPT -P INPUT ACCEPT
rc=$?
if [ "$rc" -eq 0 ]; then
    echo "[板子 / Board] 返回状态 / Result : 成功 / success (退出码 / exit code 0)"
else
    echo "[板子 / Board] 返回状态 / Result : 失败 / failed (退出码 / exit code $rc)"
fi
echo "[板子 / Board] 当前策略 / Current policy : $($IPT -S INPUT 2>/dev/null | head -n1)"
exit $rc
'

KEY_CHANGED=0
open_fw() {
    KEY_CHANGED=0
    echo "[本机 / PC] → 正在连接 / Connecting to ${BOARD_USER}@${BOARD_IP} ..."
    echo "        (板子无需密码；若偶尔提示 password，输入 root 密码即可)"
    echo "        (No password is needed; if a password prompt appears, enter the root password)"
    echo
    # -n：不让 ssh 读走键盘输入（密码提示走终端，不受影响）
    # -n: keep ssh from reading keyboard input (the password prompt uses the terminal and still works)
    ssh -n -o HostKeyAlgorithms=+ssh-rsa \
        -o UserKnownHostsFile="$KNOWN_HOSTS" \
        -o StrictHostKeyChecking=accept-new \
        -o ConnectTimeout=10 \
        "${BOARD_USER}@${BOARD_IP}" "$REMOTE" 2>"$TMP/err" | tee "$TMP/out"
    RC=${PIPESTATUS[0]}
    if [ "$RC" -eq 255 ] && grep -qE 'REMOTE HOST IDENTIFICATION HAS CHANGED|Host key verification failed' "$TMP/err"; then
        KEY_CHANGED=1
        return
    fi
    grep -q '^Warning: Permanently added' "$TMP/err" && echo "[本机 / PC] 已记住板子的新密钥 / Remembered the board's new key"
    grep -v '^Warning: Permanently added' "$TMP/err" >&2
}

echo "=================================================="
echo "   摄像头板子 · 一键开防火墙"
echo "   Camera board · One-click firewall opening"
echo "   目标 / Target: ${BOARD_USER}@${BOARD_IP}"
echo "=================================================="
echo
echo "请选择 / Choose:"
echo "  1) 开防火墙                              ← 平时用这个，直接按回车"
echo "     Open the firewall                     ← normal use, just press Enter"
echo "  2) 刚刷完 IDC 软件：重置板子密钥 + 开防火墙"
echo "     Just flashed IDC software: reset the board key + open the firewall"
echo
while :; do
    CHOICE=""
    read -r -p "输入 1 或 2 后回车 / Enter 1 or 2 [默认 / default 1]: " CHOICE
    case "$CHOICE" in
        ""|1|１) break ;;
        2|２)    echo; reset_key || pause_exit 1; break ;;
        *)      echo "  没看懂「$CHOICE」，请输入 1 或 2 / Did not understand \"$CHOICE\"; please enter 1 or 2" ;;
    esac
done
echo

open_fw

if [ "$KEY_CHANGED" -eq 1 ]; then
    echo "⚠ 板子的 SSH 密钥和电脑里存的不一样，所以没连上（还没有改动任何东西）。"
    echo "  通常是因为刚刷过 IDC 软件：刷机后板子会换一把新密钥，不需要重新申请。"
    echo "  The board's SSH key differs from the one stored on this PC, so the connection was refused (nothing has been changed yet)."
    echo "  Usually this is because the IDC software was just flashed: the board gets a new key; no new key needs to be requested."
    echo
    YN=""
    read -r -p "现在重置密钥并重试？/ Reset the key and retry now? [Y/n] " YN
    case "$YN" in
        n|N|no|NO|否) echo "已取消。下次刷完软件后，启动时选 2 即可。 / Cancelled. Next time after flashing, choose 2 at startup."; pause_exit 1 ;;
    esac
    echo
    reset_key || pause_exit 1
    open_fw
fi

# 刚重置过密钥时，核对板子编号是否还是上次那块（只作提示，不拦截）
# After a key reset, check whether the board ID matches the last connected board (warning only, does not block)
SN=$(sed -n 's/.*板子编号: \(0x[0-9A-Fa-f]*\).*/\1/p' "$TMP/out" | head -n1)
if [ "$RC" -eq 0 ] && [ -n "$SN" ]; then
    LAST=$(cat "$STATE_FILE" 2>/dev/null)
    if [ "$RESET_DONE" -eq 1 ]; then
        if [ -z "$LAST" ]; then
            echo "[本机 / PC] 板子编号 / Board ID $SN（第一次记录 / first record）"
        elif [ "$LAST" = "$SN" ]; then
            echo "[本机 / PC] 板子编号 $SN，和上次连接的一致，是同一块板子"
            echo "            Board ID $SN matches the last connection; it is the same board"
        else
            echo "⚠ 注意：板子编号 $SN 和上次连接的 $LAST 不一样。"
            echo "  换了车/板子时这是正常的；否则请确认网线接的是哪台设备。"
            echo "  Note: board ID $SN differs from the last connected board $LAST."
            echo "  This is normal if you changed car/board; otherwise check which device the cable is connected to."
        fi
    fi
    mkdir -p "$(dirname "$STATE_FILE")" && echo "$SN" > "$STATE_FILE"
fi

echo
echo "--------------------------------------------------"
if [ "$RC" -eq 0 ]; then
    echo "✅ 完成：板子防火墙已打开 (INPUT 策略 = ACCEPT)。"
    echo "   Done: the board's firewall is open (INPUT policy = ACCEPT)."
elif [ "$KEY_CHANGED" -eq 1 ]; then
    echo "❌ 重置密钥后仍然提示密钥不对。请把上面的信息拍照发给负责的同事。"
    echo "   The key is still reported as wrong after the reset. Please take a photo of the messages above and send it to the colleague in charge."
elif [ "$RC" -eq 255 ]; then
    echo "❌ 连不上板子 (ssh 退出码 255)。请检查："
    echo "   Cannot connect to the board (ssh exit code 255). Please check:"
    echo "   • 板子是否已上电、网线/网络是否连好 / the board is powered on and the cable/network is connected"
    echo "   • 本机能否连到 ${BOARD_IP} / this PC can reach ${BOARD_IP}"
else
    echo "❌ 命令在板子上执行失败 (退出码 ${RC})。见上方板子返回信息。"
    echo "   The command failed on the board (exit code ${RC}). See the board's output above."
fi
echo "--------------------------------------------------"
pause_exit "$RC"
