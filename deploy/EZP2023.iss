#define MyAppName "EZP2023+"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "EZP2023+"
#define MyAppExeName "EZP2023-Native.exe"

[Setup]
AppId={{A7A2C0E8-8A4F-4F48-A9F8-7A2023A1D8B1}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\EZP2023+
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64
OutputDir=..
OutputBaseFilename=EZP2023-Setup
SetupIconFile=..\native\EZP2023.ico
UninstallDisplayIcon={app}\EZP2023.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
Uninstallable=yes

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Files]
Source: "..\native\dist\EZP2023-Native\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\native\EZP2023.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autodesktop}\EZP2023+"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\EZP2023.ico"
Name: "{group}\EZP2023+"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\EZP2023.ico"
Name: "{group}\Удалить EZP2023+"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Запустить EZP2023+"; Flags: postinstall nowait skipifsilent
