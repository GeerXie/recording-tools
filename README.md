# 录制工具合集 · Recording Toolkit

[English](#english) · [简体中文](#简体中文)

## English

- **Ubuntu**: go to the `recording-toolkit` folder and run `bash install.sh` to install the whole toolkit. See the [usage notes](recording-toolkit/README.txt).
- **Windows**: go to `recording-toolkit\tools\mcap-upload-tracker`, run `install.bat` to install the Recording Data Manager, and `run.bat` to start it. Set up `rclone.exe`, which backup and upload need, separately. See the [Recording Data Manager user guide](recording-toolkit/tools/mcap-upload-tracker/user-guide.md).
- **Version**: the toolkit's version is its packaging date (`recording-toolkit/VERSION`). The Recording Data Manager has its own version number, shown in the window title and bottom-right corner. See its [changelog](recording-toolkit/tools/mcap-upload-tracker/CHANGELOG.md).
- **Recording workflow**: [open the workflow page](recording-toolkit/tools/recording-workflow/index.html).

On Ubuntu, run `bash package.sh` from the repository root to build `recording-toolkit.zip`. Packaging needs Python 3 and PyQt5.

### License

Copyright © 2026 Geer Xie for original contributions in which Geer Xie holds rights. The [project license](LICENSE) permits personal learning, noncommercial research, and internal training and evaluation among colleagues in a non-production setting without client deliverables. **Commercial use is not permitted**: paid sale, paid licensing, bundling in a paid product or service, and other for-profit use require prior written permission. Adaptations can be shared under its terms with attribution, a copy of the license, and a clear record of the changes. Third-party components, such as the bundled rclone, have [their own terms](THIRD_PARTY_NOTICES.md).

## 简体中文

- **Ubuntu**：进入 `recording-toolkit` 目录，执行 `bash install.sh` 安装整套工具。见[使用说明](recording-toolkit/README.txt)。
- **Windows**：进入 `recording-toolkit\tools\mcap-upload-tracker`，运行 `install.bat` 安装录制数据管理工具，运行 `run.bat` 启动。备份和上传所需的 `rclone.exe` 单独配置。见[录制数据管理工具使用指南](recording-toolkit/tools/mcap-upload-tracker/user-guide.md)。
- **版本**：合集的版本是打包日期（`recording-toolkit/VERSION`）。录制数据管理工具有自己的版本号，显示在工具窗口标题和右下角，更新记录见 [CHANGELOG.md](recording-toolkit/tools/mcap-upload-tracker/CHANGELOG.md)。
- **录制流程**：[打开工作流程](recording-toolkit/tools/recording-workflow/index.html)。

在 Ubuntu 上从仓库根目录运行 `bash package.sh`，可生成 `recording-toolkit.zip`。打包需要 Python 3 和 PyQt5。

### 许可

© 2026 Geer Xie，保留其对原创贡献依法享有的权利。[项目许可](LICENSE)覆盖个人学习、非商业研究，以及同事之间的非生产性内部培训与评估，内部用途不得涉及客户交付。**不得商用**：有偿销售、有偿许可、捆绑进付费产品或服务以及其他营利性使用，须事先取得书面许可。可以按许可分享修改版本，须保留署名和许可文本，并明确标注改动。随附的 rclone 等第三方组件适用[各自许可](THIRD_PARTY_NOTICES.md)。
