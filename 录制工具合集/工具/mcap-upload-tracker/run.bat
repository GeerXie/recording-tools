@echo off
cd /d "%~dp0"
where pythonw >nul 2>nul
if %errorlevel%==0 ( start "" pythonw "%~dp0mcap_tool.py" %* ) else ( python "%~dp0mcap_tool.py" %* )
