录制工具合集 · 使用说明
Recording Toolkit · Usage notes
================================

  English: see the second half of this file. 中文在前，英文在后。

  © 2026 Geer Xie。仅限个人学习、非商业研究和非生产性内部培训与评估，不得商用。详见 LICENSE。
  Copyright © 2026 Geer Xie. Personal learning, noncommercial research and non-production
  internal training and evaluation only; no commercial use. See LICENSE.


================================  简体中文  ================================

里面包含的工具（装好后桌面上和应用菜单里都会有图标）：

  录制数据管理工具   整理当天的 mcap / J3 数据、备份到移动硬盘、上传 IBM 云存储
                     （插着的移动硬盘里的数据也能直接上传；窗口右下角显示版本号和更新记录）
  磁盘空间监控       实时显示系统盘剩余空间，快满时弹窗 + 提示音提醒，避免录数据时写满
  域控参数修改       修改 / 检查 / 还原 TDA4 域控 v27hl 的 FCTB 测试参数（详见工具里的 README.txt）
  摄像头开防火墙     一键登录 172.168.2.60 执行 iptables -P INPUT ACCEPT（XMT 连不上时用）
                     刚刷完 IDC 软件后选 2：自动重置板子密钥再开防火墙（平时直接回车选 1）
  录制工作流程       每天录数据的步骤说明（网页）
  IBM 对象存储登录   打开 IBM Cloud 上传数据的存储桶页面

  另外：如果这台电脑上已经有厂商软件「地平线J3」（matrix-client-v3）和「XMT」（xmt2target），
  安装时会自动在家目录里找到它们，并创建快捷方式。厂商软件本身不在这个合集里（体积很大），
  需要另外拷贝；拷好后重新运行一次「install.sh」就会补上快捷方式。


【安装】每台电脑只需一次（适用于 Ubuntu 22.04 / 24.04 及更新版本）
  1. 把「recording-toolkit.zip」拷到这台电脑上（例如桌面），右键 → 提取到此处，
     得到一个「recording-toolkit」文件夹。
  2. 打开这个文件夹，在空白处右键 → 在终端中打开，输入下面这行后按回车：
         bash install.sh
     · 不要加 sudo。需要安装软件时，脚本会自己请你输入开机密码（输入时屏幕上不显示，是正常的）。
     · 缺少的软件（PyQt5、终端、桌面图标扩展等）会自动安装，这一步需要联网。
  3. 脚本最后会逐项列出检查结果：全是 ✅ 就装好了；有 ❌ 的，按后面写的原因处理，
     处理完再运行一次 bash install.sh 即可。
  4. 装好后，zip 和解压出来的文件夹都可以删掉。


【不同电脑之间的差异，安装脚本会自动处理】
  · 用户名不同（/home/chuyun、/home/jun …）：程序都装在当前用户的家目录下，
    说明文档里原来那台电脑的路径也会换成这台电脑的。
  · 桌面文件夹名字不同（Desktop / 桌面 / Schreibtisch …）：按系统设置找到真正的桌面文件夹。
  · 桌面图标扩展没开：Ubuntu 的桌面图标是靠「Desktop Icons NG (DING)」扩展显示的，
    它没开时桌面上什么都不显示。脚本会检查，没开就帮你打开，没装就帮你装上。
  · 图标主题不同：图标是合集自带的，不会变成灰色或显示不出来。
  · 终端程序不同：「域控参数修改」「摄像头开防火墙」会自动用这台电脑上有的终端打开。


【桌面上看不到图标怎么办】
  1. 先从应用菜单启动：按 Super 键（Windows 键），输入「域控」「录制」「磁盘」等搜索。
     右键图标 → 添加到收藏夹，可以固定在左边的 Dock 上。
  2. 再运行一次 bash install.sh，看最后「让桌面显示图标」那一行写的是什么：
       · 「刚装好，要注销并重新登录」→ 注销后重新登录
       · 「没在图形桌面里运行」→ 在这台电脑的桌面上打开终端再运行（不要通过 SSH 运行）
  3. 桌面图标双击没反应：右键图标 → 允许启动。


【装到了哪里】
  ~/mcap-upload-tracker/           录制数据管理工具
  ~/disk-monitor/                  磁盘空间监控
  ~/board-param-tool/              域控参数修改
  ~/.local/bin/camera-firewall.sh  摄像头开防火墙
  ~/.local/bin/rclone              备份 / 上传用（这台电脑已有 rclone 时不会覆盖）
  ~/recording-workflow/            录制工作流程网页（旧版装在 ~/录制工作流程/，可以删掉）
  ~/.local/share/recording-tools/  图标、终端启动器、安装记录（install.log）
  ~/.local/share/applications/     应用菜单里的图标

  重复运行「install.sh」是安全的：内容相同的会跳过；内容不同时，旧版会改名为「….old-日期」保留。
  安装只放程序，不会动你的数据、备份和各工具的设置。


【第一次使用前】
  · 录制数据管理工具：打开后到「设置」页，填写这台电脑的数据目录、移动硬盘路径，
    以及 IBM 云存储的密钥（HMAC 的 access_key_id / secret_access_key）。
    密钥没有打包在合集里，需要在这台电脑上重新填写。
  · 磁盘空间监控：建议在它的「设置…」里勾选「开机登录后自动启动」。
  · 域控参数修改：不需要设置，直接用。


【注意】
  · IBM 登录请使用获授权的账号。上传凭证请按录制数据管理工具的使用指南在本机配置。
  · 目前只支持 Ubuntu（Linux）。Windows 版以后再做。


================================  English  ================================

Tools included (after installing, each has a launcher on the desktop and in the application menu):

  Recording Data Manager       Organize the day's mcap / J3 data, back it up to an external drive,
                               upload it to IBM Cloud Object Storage
                               (data on a connected external drive can be uploaded directly; the
                               bottom-right corner of the window shows the version and changelog)
  Disk Space Monitor           Shows free space on the system disk live; warns with a pop-up and a
                               sound when it is nearly full, so recording never fills the disk
  Controller Parameter Tool    Change / check / restore the FCTB test parameters of the TDA4 domain
                               controller v27hl (see the tool's README.txt)
  Camera Firewall              Logs in to 172.168.2.60 and runs iptables -P INPUT ACCEPT in one step
                               (use when XMT cannot connect). Right after flashing IDC software choose 2:
                               it resets the board's key first, then opens the firewall
                               (normally just press Enter for 1)
  Recording Workflow           Step-by-step guide for daily data recording (web page)
  IBM Object Storage Login     Opens the IBM Cloud bucket page for uploaded data

  Also: if the vendor software Horizon J3 (matrix-client-v3) and XMT (xmt2target) is already on this
  computer, the installer finds it in the home folder and creates shortcuts. The vendor software
  itself is not in this toolkit (it is large) and has to be copied separately; after copying it,
  run install.sh once more to add the shortcuts.


[Install] Once per computer (Ubuntu 22.04 / 24.04 and later)
  1. Copy recording-toolkit.zip to this computer (for example to the desktop), right-click →
     Extract Here. You get a "recording-toolkit" folder.
  2. Open that folder, right-click an empty area → Open in Terminal, type this line and press Enter:
         bash install.sh
     · Do not add sudo. When software has to be installed, the script asks for your login password
       itself (nothing is shown while typing; that is normal).
     · Missing software (PyQt5, a terminal, the desktop-icons extension, …) is installed
       automatically. This step needs internet access.
  3. At the end the script lists every check: all ✅ means done. For each ❌, fix the reason shown,
     then run bash install.sh again.
  4. Afterwards you can delete both the zip and the extracted folder.


[Differences between computers are handled by the installer]
  · Different user names (/home/chuyun, /home/jun, …): programs go into the current user's home
    folder, and the original computer's paths in the docs are replaced with this computer's.
  · Different desktop folder names (Desktop / 桌面 / Schreibtisch, …): the real desktop folder is
    found from the system settings.
  · Desktop-icons extension off: Ubuntu shows desktop icons through the "Desktop Icons NG (DING)"
    extension; when it is off, the desktop shows nothing. The script checks it, turns it on, and
    installs it if missing.
  · Different icon themes: the icons are bundled, so they never turn grey or go missing.
  · Different terminal programs: Controller Parameter Tool and Camera Firewall open in whichever
    terminal this computer has.


[No icons on the desktop?]
  1. Start from the application menu first: press the Super (Windows) key and search for e.g.
     "recording", "controller" or "disk". Right-click → Add to Favorites pins it to the Dock.
  2. Run bash install.sh again and read the "Making the desktop show icons" line at the end:
       · "just installed, log out and back in" → log out and log in again
       · "not running in a graphical desktop" → open a terminal on this computer's desktop and run
         it there (not over SSH)
  3. Double-clicking a desktop launcher does nothing: right-click it → Allow Launching.


[Where things are installed]
  ~/mcap-upload-tracker/           Recording Data Manager
  ~/disk-monitor/                  Disk Space Monitor
  ~/board-param-tool/              Controller Parameter Tool
  ~/.local/bin/camera-firewall.sh  Camera Firewall
  ~/.local/bin/rclone              for backup / upload (an existing rclone on this computer is kept)
  ~/recording-workflow/            Recording Workflow page (older versions used ~/录制工作流程/,
                                   which can be deleted)
  ~/.local/share/recording-tools/  icons, terminal launcher, install log (install.log)
  ~/.local/share/applications/     application menu launchers

  Running install.sh again is safe: identical content is skipped; when content differs, the old
  version is kept under the name "….old-<date>".
  The installer only adds programs; it never touches your data, backups or tool settings.


[Before first use]
  · Recording Data Manager: open it, go to the Settings tab and fill in this computer's data folder,
    the external drive path, and the IBM Cloud Object Storage keys (HMAC access_key_id /
    secret_access_key). The keys are not packaged in the toolkit and must be entered on each computer.
  · Disk Space Monitor: in its "Settings…", tick "start automatically after login".
  · Controller Parameter Tool: no setup needed.


[Notes]
  · Log in to IBM only with an authorized account. Configure upload credentials on this computer as
    described in the Recording Data Manager user guide.
  · Only Ubuntu (Linux) is supported for now. A Windows version may follow later.
