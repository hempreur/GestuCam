@echo off
chcp 65001 >nul
setlocal
title Installation de GestureCam
cd /d "%~dp0"

echo ============================================================
echo   GESTURECAM - Installation
echo ============================================================
echo.

rem --- Recherche d'un Python compatible (3.12, 3.11 ou 3.10) via le lanceur py
set "PY="
for %%V in (3.12 3.11 3.10) do (
    if not defined PY (
        py -%%V -c "import sys" >nul 2>&1 && set "PY=py -%%V"
    )
)
if not defined PY (
    python -c "import sys; assert (3,10) <= sys.version_info[:2] <= (3,12)" >nul 2>&1 && set "PY=python"
)
if not defined PY (
    echo [ERREUR] Python 3.10, 3.11 ou 3.12 ^(64 bits^) est requis.
    echo Telechargez Python 3.12 : https://www.python.org/downloads/windows/
    echo Cochez "Add python.exe to PATH" pendant l'installation, puis relancez ce script.
    pause
    exit /b 1
)
echo Python utilise : %PY%

rem --- Environnement virtuel
if not exist ".venv\Scripts\python.exe" (
    echo Creation de l'environnement virtuel...
    %PY% -m venv .venv || (echo [ERREUR] Creation du venv impossible & pause & exit /b 1)
)
call ".venv\Scripts\activate.bat"

echo Mise a jour de pip...
python -m pip install --upgrade pip >nul

echo Installation des dependances (quelques minutes)...
python -m pip install -r requirements.txt || (echo [ERREUR] Installation des dependances echouee & pause & exit /b 1)

echo.
echo Telechargement du modele de reconnaissance des mains (MediaPipe, ~7,5 Mo)...
python tools\download_model.py || echo [ATTENTION] Modele non telecharge : l'application proposera de le faire au demarrage.

echo.
echo Creation du raccourci sur le Bureau...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\GestureCam.lnk'); $s.TargetPath='%CD%\.venv\Scripts\pythonw.exe'; $s.Arguments='main.py'; $s.WorkingDirectory='%CD%'; $s.IconLocation='%CD%\assets\icon.ico'; $s.Save()" >nul 2>&1

echo.
echo ============================================================
echo   Installation terminee !
echo   - Lancez GestureCam avec launch.bat ou le raccourci du Bureau.
echo   - Camera virtuelle : installez OBS Studio (voir README.md)
echo     ou lancez tools\install_virtualcam.bat
echo ============================================================
pause
