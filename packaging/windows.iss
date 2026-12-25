[Setup]
AppId={{6E0B6C5B-3D0C-4E7E-9C0E-5B1C6E0A7F42}
AppName=CleanSweep Vault
AppVersion={#AppVersion}
AppPublisher=Semiki93
DefaultDirName={localappdata}\Programs\CleanSweepVault
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
AppMutex=CleanSweepVault
SetupIconFile=..\build\icon.ico
UninstallDisplayIcon={app}\CleanSweepVault.exe
OutputDir=..\release
OutputBaseFilename=CleanSweepVault-{#AppVersion}-windows-setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: desktopicon; Description: "Create a desktop shortcut"; Flags: unchecked

[Registry]
; Takes the optional reminder away when the app is uninstalled.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "CleanSweepVault"; Flags: uninsdeletevalue

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\CleanSweepVault\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"

[Icons]
Name: "{autoprograms}\CleanSweep Vault"; Filename: "{app}\CleanSweepVault.exe"
Name: "{autodesktop}\CleanSweep Vault"; Filename: "{app}\CleanSweepVault.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\CleanSweepVault.exe"; Description: "Open CleanSweep Vault"; Flags: nowait postinstall skipifsilent
