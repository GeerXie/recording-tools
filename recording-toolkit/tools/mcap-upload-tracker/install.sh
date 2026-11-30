#!/usr/bin/env bash
# 一键安装：检查依赖 + 在桌面和应用菜单放一个启动图标。
# One-step install: check dependencies + add a launcher to the desktop and the app menu.
# 用法 / Usage:  bash install.sh
set -e
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "==> 检查 Python3 / Checking Python3"
command -v python3 >/dev/null || { echo "缺少 python3，请先安装 / python3 is missing, please install it first"; exit 1; }

echo "==> 检查 PyQt5 / Checking PyQt5"
if ! python3 -c "import PyQt5" 2>/dev/null; then
  echo "未检测到 PyQt5，尝试安装... / PyQt5 not found, trying to install it..."
  if command -v apt >/dev/null; then
    echo "   运行 / Running： sudo apt install -y python3-pyqt5"
    sudo apt install -y python3-pyqt5 || pip3 install --user PyQt5
  else
    pip3 install --user PyQt5
  fi
fi

chmod +x "$DIR/run.sh" "$DIR/mcap_tool.py"

# 生成 .desktop（路径按当前文件夹动态填入）
# Generate the .desktop file (paths are filled in from the current folder)
DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
APP_DIR="$HOME/.local/share/applications"
mkdir -p "$APP_DIR"
TMP="$(mktemp)"
cat > "$TMP" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=Recording Data Manager
Name[zh_CN]=录制数据管理工具
Comment=Organize / Back up to external drive / Upload to cloud
Comment[zh_CN]=整理 / 备份硬盘 / 上传云端
Exec=bash "$DIR/run.sh"
Path=$DIR
Icon=drive-harddisk
Terminal=false
Categories=Utility;
EOF

for dst in "$DESKTOP_DIR/mcap-upload-tracker.desktop" "$APP_DIR/mcap-upload-tracker.desktop"; do
  cp "$TMP" "$dst"
  chmod +x "$dst"
  gio set "$dst" metadata::trusted true 2>/dev/null || true
done
rm -f "$TMP"
update-desktop-database "$APP_DIR" 2>/dev/null || true

echo "==> 完成！桌面与应用菜单已添加 “录制数据管理工具” 图标。"
echo "    Done! A \"Recording Data Manager\" launcher was added to the desktop and the app menu."
echo "    也可直接运行 / Or run it directly： bash \"$DIR/run.sh\""
