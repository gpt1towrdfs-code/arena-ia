; Instalador (Setup.exe) do AudioBridge para Windows — Inno Setup 6
; Compile com:  ISCC.exe AudioBridge.iss   (ou use o workflow do GitHub Actions)

#define AppName "AudioBridge"
#define AppVersion "1.0"
#define AppExe "AudioBridge.exe"

[Setup]
AppId={{B7E2C1A4-5D3F-4E8A-9C21-AB1D0E0E0001}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=AudioBridge
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=installer
OutputBaseFilename=AudioBridge-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
CloseApplications=force
CloseApplicationsFilter=*.exe
RestartApplications=no
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\{#AppExe}

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[InstallDelete]
Type: filesandordirs; Name: "{app}\adb"

[Tasks]
Name: "desktopicon"; Description: "Criar atalho na área de trabalho"; GroupDescription: "Atalhos:"

[Files]
Source: "dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion
; Ferramenta ADB (platform-tools). Incluída se existir a pasta adb\ na hora de compilar.
Source: "adb\*"; DestDir: "{app}\adb"; Flags: ignoreversion recursesubdirs createallsubdirs skipifsourcedoesntexist

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\Desinstalar {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "Abrir {#AppName}"; Flags: nowait postinstall skipifsilent
