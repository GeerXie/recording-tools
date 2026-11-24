@echo off
REM 一键安装（Windows）：检查 Python、装 PyQt5、在桌面创建快捷方式
setlocal
cd /d "%~dp0"

echo ==^> 检查 Python
where python >nul 2>nul
if errorlevel 1 (
  where py >nul 2>nul
  if errorlevel 1 (
    echo 没找到 Python。请先从 https://www.python.org/downloads/ 安装，
    echo 安装时务必勾选 "Add python.exe to PATH"，然后重新运行本脚本。
    pause
    exit /b 1
  )
)

echo ==^> 安装 PyQt5
python -m pip install --user PyQt5
if errorlevel 1 py -m pip install --user PyQt5

echo ==^> 在桌面创建快捷方式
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
echo 完成！桌面已创建 "Recording Data Manager" 快捷方式。
echo 也可直接双击 run.bat 运行。
pause
