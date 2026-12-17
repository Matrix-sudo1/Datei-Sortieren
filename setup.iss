[Setup]
AppId=Matrix-sudo1.Datei-Sortierer
AppName=Datei-Sortierer
AppVersion={#MyAppVersion}
VersionInfoVersion={#MyAppVersion}.0
AppPublisher=Matrix-sudo1
AppSupportURL=https://github.com/Matrix-sudo1/Datei-Sortieren/issues
DefaultDirName={localappdata}\Programs\Datei-Sortierer
DefaultGroupName=Datei-Sortierer
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
OutputDir=dist
OutputBaseFilename=Datei-Sortierer-{#MyAppVersion}-Setup
UninstallDisplayIcon={app}\Datei-Sortierer.exe
WizardStyle=modern
Compression=lzma2
SolidCompression=yes

[Languages]
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "dist\Datei-Sortierer-{#MyAppVersion}.exe"; DestDir: "{app}"; DestName: "Datei-Sortierer.exe"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\Datei-Sortierer"; Filename: "{app}\Datei-Sortierer.exe"
Name: "{userdesktop}\Datei-Sortierer"; Filename: "{app}\Datei-Sortierer.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Datei-Sortierer.exe"; Description: "Datei-Sortierer starten"; Flags: nowait postinstall skipifsilent
