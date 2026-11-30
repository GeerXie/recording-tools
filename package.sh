#!/bin/bash
# 把「recording-toolkit」文件夹打包成 recording-toolkit.zip（放在本文件旁边）。
# Packages the "recording-toolkit" folder as recording-toolkit.zip (next to this file).
#   bash package.sh
# 1) 用 PyQt5 把 tools/common/icons/*.svg 渲染成 256x256 的 PNG（桌面图标用 PNG，各种系统都能显示）
#    Render tools/common/icons/*.svg to 256x256 PNG with PyQt5 (desktop launchers use PNG, which every system can show)
# 2) 打包：文件名带 UTF-8 标记（Ubuntu「提取到此处」不会乱码），保留可执行权限，不打包 __pycache__
#    Zip: file names carry the UTF-8 flag (no garbled names with Ubuntu "Extract Here"), keep executable bits, skip __pycache__
# 3) 附带 LICENSE 和 THIRD_PARTY_NOTICES.md（版权、许可和第三方声明）
#    Include LICENSE and THIRD_PARTY_NOTICES.md (copyright, license and third-party notices)
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$HERE/recording-toolkit"
OUT="$HERE/recording-toolkit.zip"
[ -d "$SRC/tools" ] || { echo "❌ 找不到 / Not found: $SRC"; exit 1; }
for f in LICENSE THIRD_PARTY_NOTICES.md; do
    [ -f "$HERE/$f" ] || { echo "❌ 找不到 / Not found: $HERE/$f"; exit 1; }
done
cd "$HERE"   # python 从仓库根目录运行：这里没有 .py 文件，不会误加载别的模块。
             # Python runs from the repo root: there are no .py files here, so no stray module gets loaded.
             # 不用 python3 -I：-I 会跳过用户目录，用 pip --user 装的 PyQt5 就找不到了。
             # No python3 -I: -I skips the user site directory, so a PyQt5 installed with pip --user would not be found.

echo "== 渲染图标 / Rendering icons"
QT_QPA_PLATFORM=offscreen python3 - "$SRC/tools/common/icons" <<'PY'
import glob, os, sys
from PyQt5 import QtCore, QtGui, QtSvg, QtWidgets
app = QtWidgets.QApplication([])
for svg in sorted(glob.glob(os.path.join(sys.argv[1], "*.svg"))):
    r = QtSvg.QSvgRenderer(svg)
    if not r.isValid():
        sys.exit(f"SVG 无法解析 / cannot parse SVG: {svg}")
    img = QtGui.QImage(256, 256, QtGui.QImage.Format_ARGB32)
    img.fill(QtCore.Qt.transparent)
    p = QtGui.QPainter(img)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    r.render(p)
    p.end()
    png = svg[:-4] + ".png"
    if not img.save(png, "PNG"):
        sys.exit(f"保存失败 / save failed: {png}")
    print("  ", os.path.basename(png))
PY

echo "== 生成录制数据管理工具的更新记录 / Generating the Recording Data Manager changelog"
T="$SRC/tools/mcap-upload-tracker"
python3 "$T/mcap_tool.py" --changelog > "$T/CHANGELOG.md"
echo "   v$(python3 "$T/mcap_tool.py" --version) → tools/mcap-upload-tracker/CHANGELOG.md"

date +%Y-%m-%d > "$SRC/VERSION"
echo "== 打包（版本 $(cat "$SRC/VERSION")）/ Packaging (version $(cat "$SRC/VERSION"))"
python3 - "$SRC" "$OUT" "$HERE/LICENSE" "$HERE/THIRD_PARTY_NOTICES.md" <<'PY'
import os, sys, time, zipfile
src, out, notices = sys.argv[1], sys.argv[2], sys.argv[3:]
base = os.path.dirname(src)
tmp = out + ".tmp"
n = 0

def add_file(z, p, arcname):
    st = os.stat(p)
    zi = zipfile.ZipInfo(arcname, time.localtime(st.st_mtime)[:6])
    zi.external_attr = ((0o100755 if st.st_mode & 0o111 else 0o100644) << 16)
    zi.compress_type = zipfile.ZIP_DEFLATED
    with open(p, "rb") as fh:
        z.writestr(zi, fh.read())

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
            add_file(z, os.path.join(root, f), os.path.join(rel_root, f))
            n += 1
    for p in notices:
        add_file(z, p, os.path.join(os.path.basename(src), os.path.basename(p)))
        n += 1
os.replace(tmp, out)
print(f"   {n} 个文件 / files → {out} ({os.path.getsize(out) / 1e6:.1f} MB)")
PY
