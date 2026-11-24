#!/bin/bash
# 在新的终端窗口里运行一个命令，自动使用这台电脑上有的终端程序。
# 由「录制工具合集」的桌面图标调用（域控参数修改、摄像头开防火墙），一般不需要手动运行。
#   用法：run-in-terminal.sh 名称 命令 [参数...]
# 「名称」只用在找不到终端时的错误提示里。
name=$1
shift
has() { command -v "$1" >/dev/null 2>&1; }

if   has gnome-terminal;      then exec gnome-terminal --geometry=110x42 -- "$@"
elif has kgx;                 then exec kgx -- "$@"
elif has ptyxis;              then exec ptyxis --new-window -- "$@"
elif has konsole;             then exec konsole -e "$@"
elif has xfce4-terminal;      then exec xfce4-terminal --geometry=110x42 -x "$@"
elif has mate-terminal;       then exec mate-terminal --geometry=110x42 -x "$@"
elif has x-terminal-emulator; then exec x-terminal-emulator -e "$@"
elif has xterm;               then exec xterm -geometry 110x42 -e "$@"
fi

msg="「$name」要在终端窗口里运行，但这台电脑上找不到终端程序。请安装后再试：sudo apt install gnome-terminal"
echo "$msg" >&2
has notify-send && notify-send -u critical "「$name」无法启动" "$msg"
has zenity && zenity --error --no-wrap --text="$msg" 2>/dev/null
exit 1
