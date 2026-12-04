@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    echo GestureCam n'est pas installe. Lancement de install.bat...
    call install.bat
)
rem  launch.bat --debug  : affiche la console et les journaux detailles
if /I "%~1"=="--debug" (
    ".venv\Scripts\python.exe" main.py --debug
    pause
) else (
    start "" ".venv\Scripts\pythonw.exe" main.py %*
)
