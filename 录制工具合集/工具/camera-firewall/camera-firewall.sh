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
# =============================================================
BOARD_USER="root"
BOARD_IP="${CAMFW_IP:-172.168.2.60}"

KNOWN_HOSTS="${CAMFW_KNOWN_HOSTS:-$HOME/.ssh/known_hosts}"   # 两个 CAMFW_ 变量只在测试时用
STATE_FILE="$HOME/.config/camera-firewall/上次连接的板子编号"
TMP=$(mktemp -d) || exit 1
trap 'rm -rf "$TMP"' EXIT
RESET_DONE=0

pause_exit() {
    echo
    read -n1 -r -p "按任意键关闭本窗口…" _ 2>/dev/null
    echo
    exit "$1"
}

# 删掉电脑里存的这块板子的旧密钥（ssh-keygen 会自动把原文件备份成 known_hosts.old）
reset_key() {
    echo "[本机] → 删除电脑里存的旧板子密钥 (${BOARD_IP}) ..."
    if ssh-keygen -F "$BOARD_IP" -f "$KNOWN_HOSTS" >/dev/null 2>&1; then
        if ssh-keygen -f "$KNOWN_HOSTS" -R "$BOARD_IP" >/dev/null 2>&1; then
            echo "        已删除（原文件备份为 $(basename "$KNOWN_HOSTS").old），下面连接时会自动记住新密钥"
        else
            echo "❌ 删除旧密钥失败。可以在终端里手动运行："
            echo "   ssh-keygen -f \"$KNOWN_HOSTS\" -R $BOARD_IP"
            return 1
        fi
    else
        echo "        电脑里没有存这块板子的密钥，不用删"
    fi
    RESET_DONE=1
    echo
}

# 远端命令：用绝对路径(板子非交互 PATH 不含 /usr/sbin)，并逐步回显状态。
REMOTE='
IPT=/usr/sbin/iptables
[ -x "$IPT" ] || IPT=/sbin/iptables
[ -x "$IPT" ] || IPT=iptables
SN=$(cat /sys/block/mmcblk0/device/serial 2>/dev/null)
echo "[板子] 已登录   : $(whoami)@$(hostname)   板子编号: ${SN:-未知}"
echo "[板子] 发送命令 : iptables -P INPUT ACCEPT"
$IPT -P INPUT ACCEPT
rc=$?
if [ "$rc" -eq 0 ]; then
    echo "[板子] 返回状态 : 成功 (退出码 0)"
else
    echo "[板子] 返回状态 : 失败 (退出码 $rc)"
fi
echo "[板子] 当前策略 : $($IPT -S INPUT 2>/dev/null | head -n1)"
exit $rc
'

KEY_CHANGED=0
open_fw() {
    KEY_CHANGED=0
    echo "[本机] → 正在连接 ${BOARD_USER}@${BOARD_IP} ..."
    echo "        (板子无需密码；若偶尔提示 password，输入 root 密码即可)"
    echo
    # -n：不让 ssh 读走键盘输入（密码提示走终端，不受影响）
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
    grep -q '^Warning: Permanently added' "$TMP/err" && echo "[本机] 已记住板子的新密钥"
    grep -v '^Warning: Permanently added' "$TMP/err" >&2
}

echo "=================================================="
echo "   摄像头板子 · 一键开防火墙"
echo "   目标: ${BOARD_USER}@${BOARD_IP}"
echo "=================================================="
echo
echo "请选择："
echo "  1) 开防火墙                              ← 平时用这个，直接按回车"
echo "  2) 刚刷完 IDC 软件：重置板子密钥 + 开防火墙"
echo
while :; do
    CHOICE=""
    read -r -p "输入 1 或 2 后回车 [默认 1]: " CHOICE
    case "$CHOICE" in
        ""|1|１) break ;;
        2|２)    echo; reset_key || pause_exit 1; break ;;
        *)      echo "  没看懂「$CHOICE」，请输入 1 或 2" ;;
    esac
done
echo

open_fw

if [ "$KEY_CHANGED" -eq 1 ]; then
    echo "⚠ 板子的 SSH 密钥和电脑里存的不一样，所以没连上（还没有改动任何东西）。"
    echo "  通常是因为刚刷过 IDC 软件：刷机后板子会换一把新密钥，不需要重新申请。"
    echo
    YN=""
    read -r -p "现在重置密钥并重试？[Y/n] " YN
    case "$YN" in
        n|N|no|NO|否) echo "已取消。下次刷完软件后，启动时选 2 即可。"; pause_exit 1 ;;
    esac
    echo
    reset_key || pause_exit 1
    open_fw
fi

# 刚重置过密钥时，核对板子编号是否还是上次那块（只作提示，不拦截）
SN=$(sed -n 's/.*板子编号: \(0x[0-9A-Fa-f]*\).*/\1/p' "$TMP/out" | head -n1)
if [ "$RC" -eq 0 ] && [ -n "$SN" ]; then
    LAST=$(cat "$STATE_FILE" 2>/dev/null)
    if [ "$RESET_DONE" -eq 1 ]; then
        if [ -z "$LAST" ]; then
            echo "[本机] 板子编号 $SN（第一次记录）"
        elif [ "$LAST" = "$SN" ]; then
            echo "[本机] 板子编号 $SN，和上次连接的一致，是同一块板子"
        else
            echo "⚠ 注意：板子编号 $SN 和上次连接的 $LAST 不一样。"
            echo "  换了车/板子时这是正常的；否则请确认网线接的是哪台设备。"
        fi
    fi
    mkdir -p "$(dirname "$STATE_FILE")" && echo "$SN" > "$STATE_FILE"
fi

echo
echo "--------------------------------------------------"
if [ "$RC" -eq 0 ]; then
    echo "✅ 完成：板子防火墙已打开 (INPUT 策略 = ACCEPT)。"
elif [ "$KEY_CHANGED" -eq 1 ]; then
    echo "❌ 重置密钥后仍然提示密钥不对。请把上面的信息拍照发给负责的同事。"
elif [ "$RC" -eq 255 ]; then
    echo "❌ 连不上板子 (ssh 退出码 255)。请检查："
    echo "   • 板子是否已上电、网线/网络是否连好"
    echo "   • 本机能否连到 ${BOARD_IP}"
else
    echo "❌ 命令在板子上执行失败 (退出码 ${RC})。见上方板子返回信息。"
fi
echo "--------------------------------------------------"
pause_exit "$RC"
