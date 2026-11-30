# 录制数据管理工具 / Recording Data Manager (mcap-tool)

[English](#english) · [简体中文](#简体中文)

## English

A desktop tool that turns the daily **organize, back up to an external drive, and upload to the cloud** routine for recording data into a "click through, confirm the key steps" workflow. Works on Windows and Ubuntu.

Main program: `mcap_tool.py` (four tabs). The current version is shown in the window title and the bottom-right corner; click "更新记录 / Changelog" to see what changed in each version, or read [CHANGELOG.md](CHANGELOG.md).

> When you change features: bump `VERSION` at the top of `mcap_tool.py` and add an entry with the same version at the top of `CHANGELOG`; `package.sh` regenerates `CHANGELOG.md` automatically.

### The four tabs

#### ① Organize
Moves the raw data that the recording software writes into the root of `Data` into the day folders, split by high/low speed.
- mcap: each recording = `mcapWriter_record_<date>-<time>.mcap` + a folder with the same name (containing `camera.mp4`); they are moved together.
- J3: `ADAS_<date>-<time>_*.pack`.
- **High/low speed sorting**: this can't be detected from the files, so there are three ways:
  - **By cutoff time**: enter a time; recordings before and after it go into different classes (choose "before cutoff = low speed / high speed")
  - **All day low / all day high**: pick this when a day has only one speed
  - After scanning you can still **adjust each row by hand**
- **Files still being recorded are skipped automatically** (detected with lsof); problems such as a missing video, 0-byte files or orphan folders are **highlighted in yellow** for you to decide; if a target already exists, **you are asked for each one** whether to overwrite.
- First "Preview" to see what goes into high and what into low, then "Organize" (move).

#### ② Back up
Copies one day's mcap or J3 data to an external drive and verifies it. **Local data is never deleted automatically.**
- Choose data type / date / speed (both / low only / high only).
- "Pre-check": computes the total size, checks whether the drive has enough space, and checks whether same-named folders already exist.
- "Copy + verify": rclone copy → `rclone check` verifies every file.
- Not enough space / verification fails → stops with an error. You are asked about each duplicate file.

#### ③ Upload (IBM COS bucket aeb-replay-upload)
- Pick a date + speed and scan **this computer and any plugged-in external drive / USB stick** for that day's recordings (a same-named day folder in the drive's root, e.g. `EU2-20261127Highspeed`), then **tick** what to upload (all by default; you can pick individual recordings).
- If the data has already been backed up to a drive and deleted locally, just plug in the drive and upload; no need to copy it back. The "Source" column shows whether a recording comes from this computer or which drive; a recording found in both places is uploaded only once (the local copy is preferred).
- "Check cloud + total size": **shows the total size of the selection before uploading**, compares with the objects already in the cloud (by name) and marks each as "exists" or "new".
- If the day folder **already exists in the cloud, files go into it; otherwise it is created** (named `EU2-<date>Highspeed` / `EU2-<date>lowspeed`, clean names).
- If some recordings are already in the cloud, **you are asked** whether to overwrite / skip / cancel.
- Whole recordings are uploaded (.mcap + video), and sizes are verified afterwards.

#### ⚙ Settings (for setting up colleagues' machines)
Data folder, J3 subfolder, day folder prefix, drive folder, rclone path, and the **IBM COS keys** (bucket / endpoint / access_key / secret_key). Saving writes the rclone config automatically. Use "Test cloud connection" to check.

### Requirements
- Python 3 + PyQt5
- **rclone** (for backup/upload): on Linux in this repository it is installed at `~/.local/bin/rclone`; on other machines run `bash install.sh` or install it yourself.

### Running
- Linux: `bash run.sh` (or the "录制数据管理工具 / Recording Data Manager" desktop icon)
- Windows: double-click `run.bat`

### Setting it up for a colleague
1. Install Python 3 + PyQt5 + rclone.
2. Open the tool → **Settings tab**: fill in your own data folder, drive and COS HMAC keys (IBM COS instance → Service credentials, tick "Include HMAC Credential", role Writer/Manager).
3. Save (writes the rclone config) → once "Test cloud connection" succeeds, all three functions are ready to use.

### Safety
- **Nothing is ever deleted automatically.** After a backup the tool only says you "can delete manually"; deleting is always your own action.
- Organize skips files that are **still being recorded**.
- Problem data (missing video, etc.) is flagged for you to decide; the tool doesn't handle it on its own.
- Every operation has a **preview / pre-check / confirmation** first.

### Config and data
- Config: `~/.config/mcap-tool/config.json` (Windows: `%APPDATA%\mcap-tool\config.json`)
- rclone config: `~/.config/rclone/rclone.conf`

## 简体中文

一个桌面工具，把每天录制数据的**整理、备份硬盘、上传云端**做成"点一点 + 关键步骤确认"的流程。Windows / Ubuntu 通用。

主程序：`mcap_tool.py`（四个标签页）。当前版本显示在窗口标题和右下角，点「更新记录」可看每个版本改了什么，也可看 [CHANGELOG.md](CHANGELOG.md)。

> 改功能时：把 `mcap_tool.py` 开头的 `VERSION` 加一，并在 `CHANGELOG` 最上面加一条同版本号的记录；`package.sh` 会自动重新生成 `CHANGELOG.md`。

### 四个标签页

#### ① 整理
把 `Data` 根目录里录制软件直接产出的原始数据，按高/低速移动到当天文件夹。
- mcap：每段 = `mcapWriter_record_<日期>-<时间>.mcap` + 同名文件夹（含 `camera.mp4`），一起移动。
- J3：`ADAS_<日期>-<时间>_*.pack`。
- **高/低速归类**：无法从文件自动判断，提供三种方式——
  - **按分界时间**：输入一个时间，之前/之后各归一类（可选"分界前=低速/高速"）
  - **全天低速 / 全天高速**：某天只有一种速度时直接选
  - 扫描后还能**逐行手动微调**
- **正在录制的文件自动跳过**（lsof 检测）；缺视频/0 字节/孤立文件夹等**异常标黄列出**让你决定；目标已存在**逐个问你**是否覆盖。
- 先"预览"看清谁进 high / 谁进 low，再"执行整理"（移动）。

#### ② 备份硬盘
把某天的 mcap 或 J3 复制到移动硬盘并校验。**不会自动删除本地。**
- 选数据类型 / 日期 / 速度（两者都 / 仅低 / 仅高）。
- "预检"：算总大小、查硬盘空间是否够、查是否已有同名目录。
- "复制 + 校验"：rclone 复制 → `rclone check` 逐文件校验。
- 空间不足 / 校验不过 → 停下报错。重复文件逐个问你。

#### ③ 上传云端（IBM COS 桶 aeb-replay-upload）
- 选日期 + 速度，扫描**本机和插着的移动硬盘 / U 盘**里该天的录制（硬盘根目录里同名的当天文件夹，如 `EU2-20261127Highspeed`），**勾选**要传的（默认全选，可选个别文件）。
- 数据已经备份到硬盘、本机删掉了，插上硬盘照样能传，不用拷回电脑。「来源」列标明来自本机还是哪块硬盘；两边都有的只传一份（优先本机）。
- "查云端重复 + 算总大小"：**上传前显示选中总大小**；比对云端已有对象（按名字），标出"已存在/新"。
- 云端当天文件夹**已存在就传进去，没有就新建**（命名 `EU2-<日期>Highspeed` / `EU2-<日期>lowspeed`，干净名字）。
- 上传时若有云端重复，**问你**覆盖 / 跳过 / 取消。
- 整段上传（.mcap + 视频），传完校验大小。

#### ⚙ 设置（给同事配置用）
数据目录、J3 子目录、当天文件夹前缀、硬盘目录、rclone 路径，以及 **IBM COS 密钥**（桶 / 端点 / access_key / secret_key）。保存时自动写入 rclone 配置。可"测试云端连接"。

### 依赖
- Python 3 + PyQt5
- **rclone**（备份/上传用）：本仓库 Linux 下已装在 `~/.local/bin/rclone`；其它机器可 `bash install.sh` 或自行安装。

### 运行
- Linux：`bash run.sh`（或桌面图标「录制数据管理工具」）
- Windows：双击 `run.bat`

### 同事怎么用
1. 装 Python3 + PyQt5 + rclone。
2. 打开工具 → **设置页**：填自己的数据目录、硬盘、COS 的 HMAC 密钥（IBM COS 实例→服务凭证，勾选"包含 HMAC"、角色 Writer/Manager）。
3. 保存（自动写 rclone 配置）→ "测试云端连接"通过即可用三个功能。

### 关键安全点
- **全程无自动删除**。备份后只提示"可手动删除"，删除永远是你自己操作。
- 整理会跳过**正在录制**的文件。
- 异常数据（缺视频等）会标出来让你决定，不擅自处理。
- 操作前有**预览 / 预检 / 二次确认**。

### 配置与数据
- 配置：`~/.config/mcap-tool/config.json`（Windows：`%APPDATA%\mcap-tool\config.json`）
- rclone 配置：`~/.config/rclone/rclone.conf`
