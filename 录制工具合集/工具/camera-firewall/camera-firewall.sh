#!/usr/bin/env bash
# =============================================================
# 一键：SSH 进摄像头开发板，执行 iptables -P INPUT ACCEPT 打开其防火墙。
# 全程显示：连接 → 命令发出 → 板子返回状态 → 当前防火墙策略(验证)。
# 由桌面图标「摄像头开防火墙」调用，也可在终端直接运行本文件。
# 要改 IP / 用户名，改下面两行即可。
# =============================================================
BOARD_USER="root"
BOARD_IP="172.168.2.60"

echo "=================================================="
echo "   摄像头板子 · 一键开防火墙"
echo "   目标: ${BOARD_USER}@${BOARD_IP}"
echo "=================================================="
echo
echo "[本机] → 正在连接 ${BOARD_USER}@${BOARD_IP} ..."
echo "        (板子无需密码；若偶尔提示 password，输入 root 密码即可)"
echo

# 远端命令：用绝对路径(板子非交互 PATH 不含 /usr/sbin)，并逐步回显状态。
ssh -o HostKeyAlgorithms=+ssh-rsa \
    -o StrictHostKeyChecking=accept-new \
    -o ConnectTimeout=10 \
    "${BOARD_USER}@${BOARD_IP}" '
IPT=/usr/sbin/iptables
[ -x "$IPT" ] || IPT=/sbin/iptables
[ -x "$IPT" ] || IPT=iptables
echo "[板子] 已登录   : $(whoami)@$(hostname)"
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
RC=$?

echo
echo "--------------------------------------------------"
if [ "$RC" -eq 0 ]; then
    echo "✅ 完成：板子防火墙已打开 (INPUT 策略 = ACCEPT)。"
elif [ "$RC" -eq 255 ]; then
    echo "❌ 连不上板子 (ssh 退出码 255)。请检查："
    echo "   • 板子是否已上电、网线/网络是否连好"
    echo "   • 本机能否连到 ${BOARD_IP}"
else
    echo "❌ 命令在板子上执行失败 (退出码 ${RC})。见上方板子返回信息。"
fi
echo "--------------------------------------------------"
echo
read -n1 -r -p "按任意键关闭本窗口…" _ 2>/dev/null
echo
