@echo off
chcp 65001 >nul
title GestureCam - Pilote de camera virtuelle
cd /d "%~dp0"

echo ============================================================
echo   GESTURECAM - Installation d'un pilote de camera virtuelle
echo ============================================================
echo.
echo GestureCam envoie son image finale (zoom, filtres, animations)
echo vers un pilote de camera virtuelle Windows. Deux choix :
echo.
echo   1. OBS Virtual Camera  (recommande : Zoom, Teams, Discord,
echo      Google Meet, navigateurs)  - installe OBS Studio
echo   2. Unity Capture       (pilote DirectShow leger, sans OBS)
echo   3. Quitter
echo.
set /p CHOIX="Votre choix [1/2/3] : "

if "%CHOIX%"=="1" goto OBS
if "%CHOIX%"=="2" goto UNITY
exit /b 0

:OBS
if exist "%ProgramFiles%\obs-studio\bin\64bit\obs64.exe" (
    echo OBS Studio est deja installe.
    goto OBS_DONE
)
where winget >nul 2>&1
if errorlevel 1 (
    echo winget indisponible : ouverture de la page de telechargement d'OBS Studio...
    start "" "https://obsproject.com/download"
    goto OBS_DONE
)
echo Installation d'OBS Studio via winget...
winget install --id OBSProject.OBSStudio -e --accept-source-agreements --accept-package-agreements
:OBS_DONE
echo.
echo Si GestureCam indique "Aucun pilote de camera virtuelle" :
echo   ouvrez OBS une fois, cliquez "Demarrer la camera virtuelle",
echo   puis "Arreter la camera virtuelle" et fermez OBS.
echo Dans vos applications, choisissez la webcam "OBS Virtual Camera".
pause
exit /b 0

:UNITY
set "DEST=%LOCALAPPDATA%\GestureCam\UnityCapture"
echo Telechargement de Unity Capture (github.com/schellingb/UnityCapture)...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $z=Join-Path $env:TEMP 'unitycapture.zip'; Invoke-WebRequest 'https://github.com/schellingb/UnityCapture/archive/refs/heads/master.zip' -OutFile $z; Expand-Archive $z -DestinationPath (Join-Path $env:TEMP 'unitycapture') -Force; New-Item -ItemType Directory -Force '%DEST%' | Out-Null; Copy-Item (Join-Path $env:TEMP 'unitycapture\UnityCapture-master\Install\*') '%DEST%' -Recurse -Force"
if errorlevel 1 (
    echo [ERREUR] Telechargement impossible.
    pause
    exit /b 1
)
echo Enregistrement du pilote (une fenetre d'autorisation administrateur va s'ouvrir)...
powershell -NoProfile -Command "Start-Process -Verb RunAs -FilePath '%DEST%\Install.bat' -WorkingDirectory '%DEST%' -Wait"
echo.
echo Dans GestureCam : Parametres ^> Sortie ^& camera virtuelle ^> Pilote = Unity Capture.
echo Dans vos applications, choisissez la webcam "Unity Video Capture".
echo Desinstallation : %DEST%\Uninstall.bat (en administrateur).
pause
exit /b 0
