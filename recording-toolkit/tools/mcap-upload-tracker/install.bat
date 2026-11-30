@echo off
setlocal
REM This file is UTF-8. cmd only reads Chinese text in a batch file reliably when it starts
REM in code page 65001; a "chcp 65001" inside the running file is not enough (later lines can
REM be misread). So: switch the console to UTF-8, run this same file again in a fresh cmd, then
REM restore the original code page. Keep everything above ":main" ASCII-only.
if defined MCAP_INSTALL_UTF8 goto main
set "MCAP_INSTALL_UTF8=1"
for /f "tokens=2 delims=:." %%a in ('chcp') do set "OLDCP=%%a"
chcp 65001 >nul
cmd /d /c call "%~f0"
set "RC=%errorlevel%"
if defined OLDCP chcp %OLDCP% >nul
exit /b %RC%

:main
REM 一键安装（Windows）：检查 Python、装 PyQt5、在桌面创建快捷方式
REM One-step install (Windows): check Python, install PyQt5, create a desktop shortcut
cd /d "%~dp0"

echo ==^> 检查 Python / Checking Python
where python >nul 2>nul
if errorlevel 1 (
  where py >nul 2>nul
  if errorlevel 1 (
    echo 没找到 Python。请先从 https://www.python.org/downloads/ 安装，
    echo 安装时务必勾选「Add python.exe to PATH」，然后重新运行本脚本。
    echo Python was not found. Please install it from https://www.python.org/downloads/ first,
    echo making sure to tick "Add python.exe to PATH" during setup, then run this script again.
    pause
    exit /b 1
  )
)

echo ==^> 安装 PyQt5 / Installing PyQt5
python -m pip install --user PyQt5
if errorlevel 1 py -m pip install --user PyQt5

echo ==^> 在桌面创建快捷方式 / Creating the desktop shortcut
set "SCRIPT=%~dp0mcap_tool.py"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ws = New-Object -ComObject WScript.Shell;" ^
  "$lnk = $ws.CreateShortcut([Environment]::GetFolderPath('Desktop') + '\Recording Data Manager.lnk');" ^
  "$pw = (Get-Command pythonw -ErrorAction SilentlyContinue).Source; if (-not $pw) { $pw = (Get-Command python).Source }" ^
  "$lnk.TargetPath = $pw;" ^
  "$lnk.Arguments = '\"%SCRIPT%\"';" ^
  "$lnk.WorkingDirectory = '%~dp0';" ^
  "$lnk.Save()"

echo.
echo 完成！桌面已创建「Recording Data Manager」快捷方式。
echo 也可直接双击 run.bat 运行。
echo Done! A "Recording Data Manager" shortcut was created on the desktop.
echo You can also just double-click run.bat to start it.
pause
