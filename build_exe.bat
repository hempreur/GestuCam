@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Generation de GestureCam.exe

if not exist ".venv\Scripts\python.exe" (
    echo Lancez d'abord install.bat
    pause
    exit /b 1
)
call ".venv\Scripts\activate.bat"

echo Installation de PyInstaller...
python -m pip install -r requirements-dev.txt >nul || (echo [ERREUR] pip & pause & exit /b 1)

echo Integration du modele de main dans l'executable...
python tools\download_model.py --assets || (echo [ERREUR] modele & pause & exit /b 1)

echo Construction (plusieurs minutes)...
pyinstaller gesturecam.spec --noconfirm --clean || (echo [ERREUR] PyInstaller & pause & exit /b 1)

echo.
echo ============================================================
echo  Executable : dist\GestureCam\GestureCam.exe
echo  Copiez tout le dossier dist\GestureCam (ou creez un
echo  installateur avec installer\gesturecam.iss et Inno Setup).
echo ============================================================
pause
