# 录制数据管理工具 · 使用指南<br>Recording Data Manager · User Guide

> 排版：每段中文后紧跟对应的英文。界面按钮/标签按工具里的写法「中文 / English」引用。截图为中文界面。<br>
> Layout: each Chinese passage is followed by its English counterpart. Buttons and tabs are quoted the way the tool shows them, "中文 / English". Screenshots show the Chinese UI.

本工具把每天录制数据的 **整理 → 备份硬盘 → 上传云端** 做成"点几下、关键步骤确认"的流程，面向需要日常处理 mcap / J3 数据的同事。全程**不会自动删除**任何数据。

This tool turns the daily routine for recorded data — **Organize → Back up to an external drive → Upload to the cloud** — into a few clicks, with a confirmation at every important step. It is meant for colleagues who handle mcap / J3 data every day. It **never deletes any data automatically**.

当前版本显示在工具窗口标题和右下角，点「更新记录 / Changelog」可看每个版本改了什么（也可看同目录的 [CHANGELOG.md](CHANGELOG.md)）。

The current version is shown in the window title and in the bottom-right corner. Click "更新记录 / Changelog" to see what changed in each version (or read [CHANGELOG.md](CHANGELOG.md) in the same folder).

---

## 目录 / Contents
1. [准备（依赖） / Preparation (dependencies)](#prep)
2. [第一步：在 IBM Cloud 申请上传凭证（只需"写入"权限） / Step 1: Get upload credentials in IBM Cloud (write access only)](#cred)
3. [第二步：在工具"设置"页填写 / Step 2: Fill in the tool's Settings tab](#settings)
4. [三大功能怎么用（流程图 + 步骤） / Using the three main functions (flowcharts + steps)](#funcs)
5. [常见问题 / FAQ](#faq)

---

<a id="prep"></a>
## 1. 准备（依赖） / Preparation (dependencies)

- **Python 3**（建议 3.8+ / 3.8+ recommended）
- **PyQt5**：`pip install PyQt5`
- **rclone**（备份/上传用）：见下方安装指令<br>
  **rclone** (used for backup / upload): see the install commands below

### 安装 rclone / Install rclone

**Linux（免 sudo，推荐，装到 `~/.local/bin`，与工具默认路径一致）**<br>
**Linux (no sudo, recommended; installs to `~/.local/bin`, which matches the tool's default path)**
```bash
mkdir -p ~/.local/bin
cd /tmp
wget -O rclone.zip https://downloads.rclone.org/rclone-current-linux-amd64.zip
unzip rclone.zip
cp rclone-*-linux-amd64/rclone ~/.local/bin/rclone
chmod +x ~/.local/bin/rclone
~/.local/bin/rclone version      # 能打印版本号即成功 / success if it prints a version number
```
> 也可以直接在本工具目录执行 `bash install.sh`，它会自动完成上面步骤。<br>
> You can also run `bash install.sh` in this tool's folder; it does the steps above for you.

**Linux（用系统包，需要 sudo） / Linux (system package, needs sudo)**
```bash
sudo apt install rclone          # Debian/Ubuntu
```

**Windows**
1. 下载 / Download https://downloads.rclone.org/rclone-current-windows-amd64.zip
2. 解压，把里面的 `rclone.exe` 放到一个固定文件夹，例如 `C:\rclone\rclone.exe`<br>
   Unzip it and put `rclone.exe` in a permanent folder, e.g. `C:\rclone\rclone.exe`
3. 打开工具 → **⚙ 设置 / Settings** → 把「rclone 路径」填成 `C:\rclone\rclone.exe`<br>
   Open the tool → **⚙ 设置 / Settings** → set "rclone 路径 / rclone path" to `C:\rclone\rclone.exe`

**macOS**
```bash
brew install rclone              # 或从官网下载 macOS 版 / or download the macOS build from rclone.org
```

> 验证：任意终端执行 `rclone version` 能看到版本号即安装成功。<br>
> Check: run `rclone version` in any terminal; if it prints a version number, rclone is installed.
>
> 工具「设置」页的「rclone 路径」要填成 rclone 可执行文件的实际位置（Linux 默认 `~/.local/bin/rclone`）。<br>
> In the tool's Settings tab, "rclone 路径 / rclone path" must point to the actual rclone executable (Linux default: `~/.local/bin/rclone`).

### 启动工具 / Start the tool
- Linux：`bash run.sh`（或桌面图标「录制数据管理工具」 / or the "Recording Data Manager" desktop icon）
- Windows：双击 / double-click `run.bat`

---

<a id="cred"></a>
## 2. 第一步：在 IBM Cloud 申请上传凭证（只需"写入"权限）<br>Step 1: Get upload credentials in IBM Cloud (write access only)

工具用 **IBM Cloud Object Storage (COS)** 的 **HMAC 密钥**上传。下面创建一个**只有写入权限**的凭证——**不需要、也不要申请管理员权限**。

The tool uploads with an **HMAC key** for **IBM Cloud Object Storage (COS)**. The steps below create a credential with **write access only** — you **do not need, and should not request, administrator access**.

> ⚠️ **权限只选 `Writer`（写入者）。** 它能"列举 + 读 + 写"，上传足够了。<br>
> ⚠️ **Choose the `Writer` role only.** It can list, read and write, which is all an upload needs.
> - **不要选 `Manager`（管理员）** —— 那是管理员权限，上传用不到。<br>
>   **Do not choose `Manager`** — that is administrator access, which uploading does not need.
> - **也不要选 `Object Writer`（对象写入者）** —— 它**不能列举对象**，工具会报 `403 AccessDenied`（实测踩过的坑）。<br>
>   **Do not choose `Object Writer` either** — it **cannot list objects**, so the tool fails with `403 AccessDenied` (we learned this the hard way).

### 步骤 / Steps

1. 登录 IBM Cloud → 左上角 **☰ 菜单** → **资源列表（Resource list）**。<br>
   Log in to IBM Cloud → **☰ menu** (top left) → **Resource list**.
2. 展开 **存储（Storage）** → 点开你们的 **Cloud Object Storage 实例**（例如 `AEB Replay test`）。<br>
   Expand **Storage** → open your team's **Cloud Object Storage instance** (e.g. `AEB Replay test`).
3. 左侧菜单 → **服务凭证（Service credentials）** → 右上角 **新建凭证（New credential）**。<br>
   Left menu → **Service credentials** → **New credential** (top right).
4. 在弹窗里 / In the dialog:

   | 项 / Field | 怎么设 / Setting |
   |---|---|
   | 名称 / Name | 随便起，如 `upload-写你名字`<br>Anything, e.g. `upload-<your-name>` |
   | 受控于 Secrets Manager / Managed by Secrets Manager | **关闭 / Off** |
   | **角色（Role）** | **选 `Writer`（写入者）** ← 关键<br>**Choose `Writer`** ← important |
   | 选择服务标识 / Service ID | 保持「自动生成」<br>Leave as "Auto generate" |
   | **包含 HMAC 凭证 / Include HMAC credential** | **打开 / On** ← 关键 / important |

5. 点 **添加（Add）** 创建。<br>
   Click **Add** to create it.
6. 在凭证列表里点新凭证左侧的 **展开箭头 `∨`**，看到一段 JSON，里面有：<br>
   In the credential list, click the **expand arrow `∨`** to the left of the new credential. You will see JSON that contains:

   ```json
   "cos_hmac_keys": {
       "access_key_id": "……",
       "secret_access_key": "……"
   }
   ```

   记下这两个值，下一步要填进工具。<br>
   Note down these two values; you will enter them in the tool in the next step.

> 另外还需要知道你们桶的 **名称** 和 **端点(endpoint)**：<br>
> You also need your bucket's **name** and **endpoint**:
> - 桶名：例如 `aeb-replay-upload`<br>
>   Bucket name: e.g. `aeb-replay-upload`
> - 端点：在 COS 控制台「端点(Endpoints)」里，按桶所在区域选，例如 `eu-de` 区域是 `s3.eu-de.cloud-object-storage.appdomain.cloud`<br>
>   Endpoint: in the COS console under "Endpoints", pick the one for your bucket's region, e.g. for `eu-de` it is `s3.eu-de.cloud-object-storage.appdomain.cloud`

---

<a id="settings"></a>
## 3. 第二步：在工具"设置"页填写<br>Step 2: Fill in the tool's Settings tab

打开工具 → **⚙ 设置 / Settings** 标签，按下表填写，然后 **💾 保存设置 / Save settings** → **测试云端连接 / Test cloud connection**（显示能访问桶即成功）。

Open the tool → **⚙ 设置 / Settings** tab, fill in the fields below, then click **💾 保存设置 / Save settings** → **测试云端连接 / Test cloud connection** (it succeeds when it reports that the bucket is reachable).

| 字段 / Field | 填什么 / What to enter | 示例 / Example |
|---|---|---|
| 数据目录 / Data folder | 录制数据所在根目录<br>Root folder of the recorded data | `/home/chuyun/Data` |
| J3 子目录 / J3 subfolder | J3 数据的子文件夹名<br>Name of the J3 data subfolder | `J3` |
| 当天文件夹前缀 / Day folder prefix | 你们的命名前缀<br>Your team's naming prefix | `EU2` |
| 移动硬盘目录 / External drive folder | 备份用的硬盘路径（也可在备份页「检测」）<br>Path of the backup drive (or use "检测 / Detect" on the Backup tab) | `/media/你的用户名/硬盘名`<br>`/media/<your-user>/<drive-name>` |
| rclone 路径 / rclone path | rclone 可执行文件位置<br>Location of the rclone executable | `~/.local/bin/rclone` |
| 桶 bucket | COS 桶名<br>COS bucket name | `aeb-replay-upload` |
| 端点 endpoint | COS 端点<br>COS endpoint | `s3.eu-de.cloud-object-storage.appdomain.cloud` |
| rclone remote 名 / rclone remote name | 随意，保持默认即可<br>Any name; the default is fine | `cos` |
| access_key_id | 上一步 HMAC 的<br>From the HMAC key in step 1 | `你自己的 HMAC 值 / your own HMAC value` |
| secret_access_key | 上一步 HMAC 的<br>From the HMAC key in step 1 | `你自己的 HMAC 值 / your own HMAC value` |

> 保存后工具会自动写入 rclone 配置（`~/.config/rclone/rclone.conf`），之后上传就能用了。<br>
> When you save, the tool writes the rclone config (`~/.config/rclone/rclone.conf`) for you; uploading works from then on.
>
> 密钥是机密，只存在你自己电脑上，不要外发。<br>
> The keys are secret. They are stored only on your own computer — do not share them.

---

<a id="funcs"></a>
## 4. 三大功能怎么用（流程图 + 步骤）<br>Using the three main functions (flowcharts + steps)

### 每日总流程 / Daily overview

```
  录制软件产出
  ├─ mcap：  Data根目录下   mcapWriter_record_日期-时间.mcap  +  同名文件夹/camera.mp4
  └─ J3：    Data/J3 下      ADAS_日期-时间_xxx.pack
        │
        ▼
 ┌───────────────┐     整理到当天文件夹
 │  ① 整理        │ ──► EU2-日期Highspeed / EU2-日期Lowspeed
 └───────────────┘        （J3 → J3/EU2-J3-日期High/Lowspeed）
        │
        ├─────────────► ┌───────────────┐  复制+校验(不删本地)
        │                │ ② 备份硬盘     │ ──► 移动硬盘
        │                └───────────────┘
        │
        └─────────────► ┌───────────────┐  上传(去重+校验)
                         │ ③ 上传云端     │ ──► IBM COS 桶
                         └───────────────┘
```

```
  Output of the recording software
  ├─ mcap:  in the Data root   mcapWriter_record_<date>-<time>.mcap  +  same-name folder/camera.mp4
  └─ J3:    in Data/J3         ADAS_<date>-<time>_xxx.pack
        │
        ▼
 ┌───────────────┐     sorted into the day's folders
 │  ① Organize   │ ──► EU2-<date>Highspeed / EU2-<date>Lowspeed
 └───────────────┘        (J3 → J3/EU2-J3-<date>High/Lowspeed)
        │
        ├─────────────► ┌───────────────┐  copy + verify (local data kept)
        │                │  ② Back up    │ ──► external drive
        │                └───────────────┘
        │
        └─────────────► ┌───────────────┐  upload (dedupe + verify)
                         │  ③ Upload     │ ──► IBM COS bucket
                         └───────────────┘
```

---

### ① 整理 / Organize

把根目录里零散的原始数据，按高/低速归到当天文件夹。

Sorts the loose raw recordings in the root folder into the day's high-speed / low-speed folders.

![整理页 / Organize tab](images/tool-organize.png)

```
 选类型(mcap/J3)
   → 选日期(默认今天)
     → 选归类方式 ┬ 按分界时间(填时间,之前/之后各一类)
                 ├ 全天低速
                 └ 全天高速
       → 🔍扫描
         → 核对表格里每行"高/低"(可逐行改)
           → 👁预览(看清谁进high/谁进low)
             → ✅执行整理(移动)
```

```
 Choose type (mcap/J3)
   → Choose date (default: today)
     → Choose sorting mode ┬ By cut-off time (enter a time; before / after go to different speeds)
                           ├ All day low speed
                           └ All day high speed
       → 🔍 Scan
         → Check "high/low" on each table row (editable per row)
           → 👁 Preview (see exactly what goes to high / to low)
             → ✅ Run organize (moves the files)
```

**要点 / Key points**
- 高/低速**无法从文件自动判断**，所以由你定：整天同一种就选「全天低速/高速」；一天里有高有低就用「分界时间」再逐行微调。<br>
  High vs. low speed **cannot be detected from the files**, so you decide: if the whole day is one speed, choose "全天低速 / All day low" or "全天高速 / All day high"; if a day has both, use "按分界时间 / By cutoff" and then fine-tune row by row.
- **正在录制**的文件会自动跳过（不会动还没录完的）。<br>
  Files that are **still being recorded** are skipped automatically (unfinished recordings are never touched).
- 缺视频 / 0 字节 / 孤立文件夹等**异常会标黄**列出，由你决定，不擅自处理。<br>
  **Problems** such as a missing video, 0-byte files or orphan folders are **highlighted in yellow** for you to decide; the tool does not act on them by itself.
- 目标已有同名文件时会**逐个问你**是否覆盖。<br>
  If a file with the same name already exists at the destination, the tool **asks you file by file** whether to overwrite.

---

### ② 备份硬盘（复制 + 校验，**不自动删除**）<br>Back up to drive (copy + verify, **no automatic deletion**)

![备份硬盘页 / Back up to drive tab](images/tool-backup.png)

```
 选类型(mcap/J3)
   → 选日期 → 选速度(两者都/仅低/仅高)
     → [检测] 自动填硬盘目录(或手动浏览)
       → ① 预检(算总大小 / 查硬盘空间 / 查是否已有)
         → ② 复制+校验
             ├ 发现硬盘已有同名 → 弹窗问你(跳过/覆盖/取消)
             ├ 空间不足 → 停止报错
             └ 复制完成 → 校验(默认按大小;勾"深度校验"则逐文件sha256)
```

```
 Choose type (mcap/J3)
   → Choose date → Choose speed (both / low only / high only)
     → [Detect] fills in the drive folder (or Browse manually)
       → ① Pre-check (total size / free space on drive / already there?)
         → ② Copy + verify
             ├ same name already on the drive → dialog asks you (skip / overwrite / cancel)
             ├ not enough space → stops with an error
             └ copy finished → verify (by size by default; tick "Deep verify" for per-file sha256)
```

**要点 / Key points**
- **永远不删本地**。校验通过后只提示"可手动删除"，删不删你自己决定。<br>
  **Local data is never deleted.** After a successful verify the tool only tells you it "can be deleted manually"; whether to delete is up to you.
- 已在硬盘上的文件按大小**秒跳过**，不会重复传。<br>
  Files already on the drive (same size) are **skipped instantly** and not copied again.
- 右侧有 **⏹ 停止 / Stop** 按钮，可随时中断。<br>
  The **⏹ 停止 / Stop** button on the right interrupts at any time.

---

### ③ 上传云端（IBM COS） / Upload to cloud (IBM COS)

![上传云端页 / Upload to cloud tab](images/tool-upload.png)

```
 选日期 → 选速度(高速/低速)
   → 🔍扫描（本机 + 硬盘）(列出本机和插着的硬盘里当天该速度的录制)
     → 勾选要传的(默认全选,可只选个别)
       → ① 查云端重复 + 算总大小
           ├ 显示"选中N段 | 总大小X GB"   ← 上传前就知道要传多少
           ├ 标出每段"新 / 已存在"
           └ 云端当天文件夹:已存在就传进去,没有就新建
         → ② 上传
             ├ 有云端重复 → 弹窗问你(覆盖/跳过/取消)
             └ 上传完成 → 自动校验(数量+大小)
```

```
 Choose date → Choose speed (high / low)
   → 🔍 Scan (local + drives) (lists that day's recordings of that speed on this computer and on plugged-in drives)
     → Tick what to upload (all ticked by default; you can pick individual ones)
       → ① Check cloud duplicates + total size
           ├ shows "N selected | total X GB"   ← you know the size before uploading
           ├ marks each recording "new / already exists"
           └ day folder in the cloud: uploads into it if it exists, creates it if not
         → ② Upload
             ├ duplicates in the cloud → dialog asks you (overwrite / skip / cancel)
             └ upload finished → automatic verify (count + size)
```

**要点 / Key points**
- **本机删了、只在硬盘上的数据也能传**：插上移动硬盘 / U 盘再扫描，硬盘根目录里同名的当天文件夹（如 `EU2-20261127Highspeed`）会一起列出来。「来源」列显示来自本机还是哪块硬盘，两边都有的只传一份。上传和校验完成之前不要拔硬盘。<br>
  **Data that is only on a drive (already deleted locally) can be uploaded too**: plug in the external drive / USB stick and scan; a day folder with the same name in the drive's root (e.g. `EU2-20261127Highspeed`) is listed as well. The "来源 / Source" column shows whether each recording comes from this computer or which drive; recordings found in both places are uploaded only once. Do not unplug the drive until upload and verification are finished.
- **上传前会显示选中的总大小**，心里有数再传。<br>
  **The total size of the selection is shown before uploading**, so you know what you are about to send.
- **去重**：已在云端的会标「已存在」，默认跳过只传新的（也可选覆盖）。<br>
  **Deduplication**: recordings already in the cloud are marked "已存在 / exists" and skipped by default, so only new ones are uploaded (you can choose to overwrite).
- 命名干净：`EU2-日期Highspeed/录制.mcap` + `录制/camera.mp4`。<br>
  Clean naming in the cloud: `EU2-<date>Highspeed/<recording>.mcap` + `<recording>/camera.mp4`.
- 大批量传可用 **⏹ 停止 / Stop** 中断，已传的不会重复。<br>
  Large uploads can be interrupted with **⏹ 停止 / Stop**; files already uploaded are not uploaded again.

---

<a id="faq"></a>
## 5. 常见问题 / FAQ

| 现象 / Symptom | 原因 / 解决 / Cause / Fix |
|---|---|
| 上传报 `403 AccessDenied` 或列不出云端<br>Upload fails with `403 AccessDenied`, or the cloud cannot be listed | 凭证角色选错了。必须是 **Writer**，不能是 **Object Writer**。重建一个 Writer 角色的凭证。<br>Wrong credential role. It must be **Writer**, not **Object Writer**. Create a new credential with the Writer role. |
| 「测试云端连接」失败<br>"测试云端连接 / Test cloud connection" fails | 检查 access_key / secret_key / 端点 / 桶名是否填对；网络是否正常。<br>Check that access_key / secret_key / endpoint / bucket name are correct, and that the network works. |
| 找不到 rclone<br>rclone not found | 在设置页把「rclone 路径」填成实际位置；或按[rclone 官网](https://rclone.org/downloads/)安装。<br>Set "rclone 路径 / rclone path" on the Settings tab to the actual location, or install it from the [rclone website](https://rclone.org/downloads/). |
| 备份时「硬盘无效」<br>"硬盘无效 / Invalid drive" when backing up | 先插好硬盘，点备份页的「检测」自动填，或「浏览」手动选。<br>Plug in the drive first, then click "检测 / Detect" on the Backup tab to fill it in, or "浏览… / Browse…" to pick it manually. |
| 整理后某段没被移动<br>A recording was not moved after organizing | 它可能正在录制（会跳过），或数据异常（标黄）。等录完 / 处理异常后再整理。<br>It may still be recording (skipped), or have a problem (highlighted yellow). Organize again once recording has finished / the problem is fixed. |

---

## 安全须知 / Safety notes

- **全程无自动删除**。删除任何数据都要你自己单独操作。<br>
  **Nothing is ever deleted automatically.** Deleting any data is always a separate action you take yourself.
- 云端只申请 **Writer（写入）** 权限，不要用管理员。<br>
  Request only the **Writer** role for the cloud — never administrator access.
- 密钥只存本机，不要分享或提交到代码库。<br>
  Keep the keys on your own computer only; never share them or commit them to a repository.
