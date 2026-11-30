# 录制工具合集

- **Ubuntu**：进入 `录制工具合集` 目录，执行 `bash 安装.sh` 安装整套工具。见[使用说明](录制工具合集/使用说明.txt)。
- **Windows**：进入 `录制工具合集\工具\mcap-upload-tracker`，运行 `install.bat` 安装录制数据管理工具，运行 `run.bat` 启动。备份和上传所需的 `rclone.exe` 单独配置。见[录制数据管理工具使用指南](录制工具合集/工具/mcap-upload-tracker/使用指南.md)。
- **版本**：合集的版本是打包日期（`录制工具合集/VERSION`）。录制数据管理工具有自己的版本号，显示在工具窗口标题和右下角，更新记录见[更新记录.md](录制工具合集/工具/mcap-upload-tracker/更新记录.md)。
- **录制流程**：[打开工作流程](录制工具合集/工具/录制工作流程/index.html)。

在 Ubuntu 上从仓库根目录运行 `bash 打包.sh`，可生成 `录制工具合集.zip`。打包需要 Python 3 和 PyQt5。
