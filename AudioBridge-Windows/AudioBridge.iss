; Instalador (Setup.exe) do AudioBridge para Windows — Inno Setup 6
; Antes de instalar, remove QUALQUER instalação antiga do AudioBridge
; (desinstalador, pasta, atalhos, registro e processos em execução).

#define AppName "AudioBridge"
#define AppVersion "1.1"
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
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\{#AppExe}
CloseApplications=force
CloseApplicationsFilter=*.exe
RestartApplications=no

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"


[InstallDelete]
Type: filesandordirs; Name: "{app}\adb"

[Registry]
; Inicia sozinho com o Windows (e espera o celular)
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "AudioBridge"; ValueData: """{app}\{#AppExe}"""; Flags: uninsdeletevalue

[Files]
Source: "dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion
; Ferramenta ADB (platform-tools). Incluída se existir a pasta adb\ na hora de compilar.
Source: "adb\*"; DestDir: "{app}\adb"; Flags: ignoreversion recursesubdirs createallsubdirs skipifsourcedoesntexist

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\Desinstalar {#AppName}"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\{#AppExe}"; Description: "Iniciar {#AppName} em segundo plano"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM {#AppExe}"; Flags: runhidden; RunOnceId: "StopAudioBridge"

[Code]
const
  OLD_UNINSTALL_KEY = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{B7E2C1A4-5D3F-4E8A-9C21-AB1D0E0E0001}_is1';

// Encerra qualquer AudioBridge.exe em execução
procedure KillAudioBridge;
var
  rc: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /T /IM AudioBridge.exe', '',
       SW_HIDE, ewWaitUntilTerminated, rc);
  Sleep(800);
end;

// Remove a pasta antiga à força, tentando de novo se o Windows estiver segurando algum arquivo
procedure ForceRemoveFolder(const Dir: String);
var
  rc, i: Integer;
begin
  for i := 1 to 10 do
  begin
    if not DirExists(Dir) then Exit;
    Exec(ExpandConstant('{sys}\cmd.exe'),
         '/c attrib -R -S -H "' + Dir + '\*" /S /D >nul 2>&1 & rd /S /Q "' + Dir + '" >nul 2>&1',
         '', SW_HIDE, ewWaitUntilTerminated, rc);
    DelTree(Dir, True, True, True);
    if not DirExists(Dir) then Exit;
    Sleep(1000);
  end;
end;

// Remove desinstalador antigo, pasta, atalhos e registro de instalações anteriores
procedure RemoveOldInstallations;
var
  uninst: String;
  rc: Integer;
begin
  KillAudioBridge;

  // 1) Roda o desinstalador antigo, se ele ainda existir
  if RegQueryStringValue(HKLM, OLD_UNINSTALL_KEY, 'UninstallString', uninst) then
  begin
    uninst := RemoveQuotes(uninst);
    if FileExists(uninst) then
      Exec(uninst, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', '',
           SW_HIDE, ewWaitUntilTerminated, rc);
  end;

  // 2) Apaga a pasta de instalação (mesmo que o desinstalador tenha sumido)
  ForceRemoveFolder(ExpandConstant('{autopf}\AudioBridge'));
  ForceRemoveFolder(ExpandConstant('{pf}\AudioBridge'));

  // 3) Apaga o arquivo .exe caso ainda reste
  DeleteFile(ExpandConstant('{autopf}\AudioBridge\AudioBridge.exe'));

  // 4) Atalhos antigos
  DeleteFile(ExpandConstant('{autodesktop}\AudioBridge.lnk'));
  DeleteFile(ExpandConstant('{commondesktop}\AudioBridge.lnk'));
  DeleteFile(ExpandConstant('{userdesktop}\AudioBridge.lnk'));
  DelTree(ExpandConstant('{commonprograms}\AudioBridge'), True, True, True);
  DelTree(ExpandConstant('{userprograms}\AudioBridge'), True, True, True);

  // 5) Registro de desinstalação antigo
  RegDeleteKeyIncludingSubkeys(HKLM, OLD_UNINSTALL_KEY);
end;

function InitializeSetup(): Boolean;
begin
  RemoveOldInstallations;
  Result := True;
end;
