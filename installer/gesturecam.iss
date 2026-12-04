; Installateur Windows de GestureCam (Inno Setup 6 : https://jrsoftware.org/isinfo.php)
; Prérequis : build_exe.bat doit avoir produit dist\GestureCam
#define AppName "GestureCam"
#define AppVersion "1.0.0"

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
PrivilegesRequiredOverridesAllowed=dialog
WizardStyle=modern

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "Créer un raccourci sur le Bureau"; Flags: unchecked

[Files]
Source: "..\dist\GestureCam\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "..\tools\install_virtualcam.bat"; DestDir: "{app}\tools"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\GestureCam.exe"
Name: "{group}\Installer un pilote de caméra virtuelle"; Filename: "{app}\tools\install_virtualcam.bat"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\GestureCam.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\GestureCam.exe"; Description: "Lancer GestureCam"; Flags: nowait postinstall skipifsilent
