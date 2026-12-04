; Installateur Windows de GCamtools (Inno Setup 6 : https://jrsoftware.org/isinfo.php)
; Prérequis : build_exe.bat doit avoir produit dist\GCamtools
#define AppName "GCamtools"
#define AppVersion "2.0.0"

[Setup]
AppId={{6D3F2B9A-6E7C-4B8E-9C1A-3F5E7A9B1C2D}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=GCamtools
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
OutputDir=..\dist
OutputBaseFilename=GCamtools-Setup-{#AppVersion}
SetupIconFile=..\assets\icon.ico
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
WizardStyle=modern

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "Créer un raccourci sur le Bureau"; Flags: unchecked

[Files]
Source: "..\dist\GCamtools\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
; Webcam virtuelle native « GCamtools » (enregistrée dans Windows, désenregistrée à la désinstallation)
Source: "..\assets\vcam\x64\GCamtoolsVirtualCam.dll"; DestDir: "{app}\vcam\x64"; Flags: ignoreversion regserver 64bit restartreplace uninsrestartdelete
Source: "..\assets\vcam\x86\GCamtoolsVirtualCam.dll"; DestDir: "{app}\vcam\x86"; Flags: ignoreversion regserver 32bit restartreplace uninsrestartdelete
Source: "..\tools\install_virtualcam.bat"; DestDir: "{app}\tools"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion

[InstallDelete]
; fichiers de l'ancienne version (GestureCam)
Type: files; Name: "{app}\GestureCam.exe"
Type: files; Name: "{group}\GestureCam.lnk"
Type: files; Name: "{autodesktop}\GestureCam.lnk"

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\GCamtools.exe"
Name: "{group}\Pilotes de caméra virtuelle alternatifs (OBS, Unity)"; Filename: "{app}\tools\install_virtualcam.bat"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\GCamtools.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\GCamtools.exe"; Description: "Lancer GCamtools"; Flags: nowait postinstall skipifsilent
