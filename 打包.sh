#!/bin/bash
# 把「录制工具合集」文件夹打包成 录制工具合集.zip（放在本文件旁边）。
#   bash 打包.sh
# 1) 用 PyQt5 把 工具/公共/icons/*.svg 渲染成 256x256 的 PNG（桌面图标用 PNG，各种系统都能显示）
# 2) 打包：中文文件名带 UTF-8 标记（Ubuntu「提取到此处」不会乱码），保留可执行权限，不打包 __pycache__
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$HERE/录制工具合集"
OUT="$HERE/录制工具合集.zip"
[ -d "$SRC/工具" ] || { echo "❌ 找不到 $SRC"; exit 1; }
cd "$HERE"   # python 从仓库根目录运行：这里没有 .py 文件，不会误加载别的模块。
             # 不用 python3 -I：-I 会跳过用户目录，用 pip --user 装的 PyQt5 就找不到了。

echo "== 渲染图标"
QT_QPA_PLATFORM=offscreen python3 - "$SRC/工具/公共/icons" <<'PY'
import glob, os, sys
from PyQt5 import QtCore, QtGui, QtSvg, QtWidgets
app = QtWidgets.QApplication([])
for svg in sorted(glob.glob(os.path.join(sys.argv[1], "*.svg"))):
    r = QtSvg.QSvgRenderer(svg)
    if not r.isValid():
        sys.exit(f"SVG 无法解析：{svg}")
    img = QtGui.QImage(256, 256, QtGui.QImage.Format_ARGB32)
    img.fill(QtCore.Qt.transparent)
    p = QtGui.QPainter(img)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    r.render(p)
    p.end()
    png = svg[:-4] + ".png"
    if not img.save(png, "PNG"):
        sys.exit(f"保存失败：{png}")
    print("  ", os.path.basename(png))
PY

echo "== 生成录制数据管理工具的更新记录"
T="$SRC/工具/mcap-upload-tracker"
python3 "$T/mcap_tool.py" --changelog > "$T/更新记录.md"
echo "   v$(python3 "$T/mcap_tool.py" --version) → 工具/mcap-upload-tracker/更新记录.md"

date +%Y-%m-%d > "$SRC/VERSION"
echo "== 打包（版本 $(cat "$SRC/VERSION")）"
python3 - "$SRC" "$OUT" <<'PY'
import os, sys, time, zipfile
src, out = sys.argv[1], sys.argv[2]
base = os.path.dirname(src)
tmp = out + ".tmp"
n = 0
with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
    for root, dirs, files in os.walk(src):
        dirs[:] = sorted(d for d in dirs if d != "__pycache__")
        rel_root = os.path.relpath(root, base)
        zi = zipfile.ZipInfo(rel_root + "/", time.localtime(os.stat(root).st_mtime)[:6])
        zi.external_attr = (0o40755 << 16) | 0x10
        z.writestr(zi, b"")
        for f in sorted(files):
            if f.endswith((".pyc", ".tmp")):
                continue
            p = os.path.join(root, f)
            st = os.stat(p)
            zi = zipfile.ZipInfo(os.path.join(rel_root, f), time.localtime(st.st_mtime)[:6])
            zi.external_attr = ((0o100755 if st.st_mode & 0o111 else 0o100644) << 16)
            zi.compress_type = zipfile.ZIP_DEFLATED
            with open(p, "rb") as fh:
                z.writestr(zi, fh.read())
            n += 1
os.replace(tmp, out)
print(f"   {n} 个文件 → {out}（{os.path.getsize(out) / 1e6:.1f} MB）")
PY
