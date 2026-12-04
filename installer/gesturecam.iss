; Installateur Windows de GestureCam (Inno Setup 6 : https://jrsoftware.org/isinfo.php)
; Prérequis : build_exe.bat doit avoir produit dist\GestureCam
#define AppName "GestureCam"
#define AppVersion "1.1.0"

[Setup]
AppId={{6D3F2B9A-6E7C-4B8E-9C1A-3F5E7A9B1C2D}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=GestureCam
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
OutputDir=..\dist
OutputBaseFilename=GestureCam-Setup-{#AppVersion}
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
Source: "..\dist\GestureCam\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
; Webcam virtuelle native « GestureCam » (enregistrée dans Windows, désenregistrée à la désinstallation)
Source: "..\assets\vcam\x64\GestureCamVirtualCam.dll"; DestDir: "{app}\vcam\x64"; Flags: ignoreversion regserver 64bit restartreplace uninsrestartdelete
Source: "..\assets\vcam\x86\GestureCamVirtualCam.dll"; DestDir: "{app}\vcam\x86"; Flags: ignoreversion regserver 32bit restartreplace uninsrestartdelete
Source: "..\tools\install_virtualcam.bat"; DestDir: "{app}\tools"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\GestureCam.exe"
Name: "{group}\Pilotes de caméra virtuelle alternatifs (OBS, Unity)"; Filename: "{app}\tools\install_virtualcam.bat"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\GestureCam.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\GestureCam.exe"; Description: "Lancer GestureCam"; Flags: nowait postinstall skipifsilent
