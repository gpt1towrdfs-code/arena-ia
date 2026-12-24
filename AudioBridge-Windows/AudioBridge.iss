; Instalador (Setup.exe) do AudioBridge para Windows — Inno Setup 6
; Antes de instalar, remove a instalação antiga inteira (processo em execução,
; desinstalador, pasta — inclusive se estava em outro caminho —, atalhos,
; autostart e registro), fecha o servidor adb antigo (senão o adb.exe fica
; em uso e a cópia falha igual, com "código 5") e instala a nova limpa no lugar.
; A limpeza roda no início e de novo logo antes de copiar os arquivos; se o
; .exe antigo continuar em uso, o instalador avisa e cancela em vez de falhar
; no meio da cópia ("DeleteFile falhou; código 5. Acesso negado").
; Só os dados do usuário em %LOCALAPPDATA%\AudioBridge (log e config) ficam.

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
  OLD_UNINSTALL_KEY_32 = 'Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\{B7E2C1A4-5D3F-4E8A-9C21-AB1D0E0E0001}_is1';
  RUN_KEY = 'Software\Microsoft\Windows\CurrentVersion\Run';

// Encerra qualquer AudioBridge.exe em execução.
// Repete algumas vezes: a versão antiga precisa ter saído de vez antes de
// apagar os arquivos dela (arquivo em uso não deixa substituir o programa).
procedure KillAudioBridge;
var
  rc, i: Integer;
begin
  for i := 1 to 4 do
  begin
    Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /T /IM AudioBridge.exe', '',
         SW_HIDE, ewWaitUntilTerminated, rc);
    Sleep(300);
  end;
end;

// Fecha o servidor adb usando o adb de um caminho da instalação antiga, se houver
procedure TryKillAdbAt(const AdbPath: String);
var
  rc: Integer;
begin
  if FileExists(AdbPath) then
    Exec(AdbPath, 'kill-server', '', SW_HIDE, ewWaitUntilTerminated, rc);
end;

// Fecha o servidor do ADB: ele continua rodando em segundo plano mesmo com o
// AudioBridge fechado, segurando o adb.exe (e as DLLs ao lado). Sem fechar,
// apagar/substituir a pasta adb\ falha com "código 5. Acesso negado".
procedure KillAdbServer;
var
  rc: Integer;
begin
  TryKillAdbAt(ExpandConstant('{autopf}\AudioBridge\adb\adb.exe'));
  TryKillAdbAt(ExpandConstant('{pf}\AudioBridge\adb\adb.exe'));
  TryKillAdbAt(ExpandConstant('{localappdata}\Programs\AudioBridge\adb\adb.exe'));
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM adb.exe', '',
       SW_HIDE, ewWaitUntilTerminated, rc);
  Sleep(300);
end;

// Remove a pasta antiga à força, tentando de novo se o Windows estiver segurando algum arquivo
procedure ForceRemoveFolder(const Dir: String);
var
  rc, i: Integer;
begin
  if (Dir = '') or (Length(Dir) <= 3) then Exit;  // nunca apagar a raiz de um disco por engano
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

// Apaga um AudioBridge.exe antigo insistindo: enquanto o arquivo existir,
// fecha o programa de novo e tenta apagar. É este arquivo em uso que fazia
// a cópia falhar no meio da instalação com "código 5. Acesso negado".
procedure DeleteOldExe(const Path: String);
var
  i: Integer;
begin
  for i := 1 to 8 do
  begin
    if not FileExists(Path) then Exit;
    KillAudioBridge;
    DeleteFile(Path);
    if not FileExists(Path) then Exit;
    Sleep(500);
  end;
end;

// Se houver uma instalação antiga registrada nesta chave: guarda a pasta dela
// (InstallLocation, antes que o desinstalador apague a chave) e roda o
// desinstalador antigo, quando ele ainda existir.
procedure TryRunOldUninstaller(const RootKey: Integer; const SubKey: String;
                               var InstallDir: String);
var
  uninst, loc: String;
  rc: Integer;
begin
  if InstallDir = '' then
  begin
    if RegQueryStringValue(RootKey, SubKey, 'InstallLocation', loc) then
      InstallDir := RemoveQuotes(loc);
  end;
  if RegQueryStringValue(RootKey, SubKey, 'UninstallString', uninst) then
  begin
    uninst := RemoveQuotes(uninst);
    if FileExists(uninst) then
      Exec(uninst, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', '',
           SW_HIDE, ewWaitUntilTerminated, rc);
  end;
end;

// Apaga a instalação antiga inteira e deixa o caminho livre para a versão
// nova entrar no lugar. Os atalhos/autostart novos são criados em seguida,
// na própria instalação.
procedure RemoveOldInstallations;
var
  oldDir: String;
begin
  oldDir := '';
  KillAudioBridge;
  KillAdbServer;   // o servidor adb antigo também precisa sair (segura o adb.exe)

  // 1) Guarda a pasta registrada e roda o desinstalador da versão antiga,
  //    em todas as vistas do registro (HKLM/HKCU, 64 e 32 bits)
  TryRunOldUninstaller(HKLM, OLD_UNINSTALL_KEY, oldDir);
  TryRunOldUninstaller(HKLM, OLD_UNINSTALL_KEY_32, oldDir);
  TryRunOldUninstaller(HKCU, OLD_UNINSTALL_KEY, oldDir);
  TryRunOldUninstaller(HKCU, OLD_UNINSTALL_KEY_32, oldDir);

  // 2) Fecha de novo: pode haver um AudioBridge.exe rodando fora da pasta
  //    instalada (ex.: o .exe avulso), que também precisa sair do caminho;
  //    e o servidor adb de novo, para a pasta adb\ poder ser apagada
  KillAudioBridge;
  KillAdbServer;

  // 3) Apaga a pasta da versão antiga: a que estava registrada (mesmo se o
  //    usuário instalou em outro caminho) e as pastas conhecidas
  if (oldDir <> '') and (Length(oldDir) > 3) and DirExists(oldDir) then
    ForceRemoveFolder(oldDir);
  ForceRemoveFolder(ExpandConstant('{autopf}\AudioBridge'));
  ForceRemoveFolder(ExpandConstant('{pf}\AudioBridge'));
  ForceRemoveFolder(ExpandConstant('{localappdata}\Programs\AudioBridge'));

  // 4) Apaga o .exe antigo caso ainda reste algum (fechando o programa de
  //    novo a cada tentativa, até o arquivo sair de vez)
  if oldDir <> '' then
    DeleteOldExe(oldDir + '\AudioBridge.exe');
  DeleteOldExe(ExpandConstant('{autopf}\AudioBridge\AudioBridge.exe'));
  DeleteOldExe(ExpandConstant('{pf}\AudioBridge\AudioBridge.exe'));
  DeleteOldExe(ExpandConstant('{localappdata}\Programs\AudioBridge\AudioBridge.exe'));

  // 5) Atalhos antigos (os novos são criados pela instalação logo depois)
  DeleteFile(ExpandConstant('{autodesktop}\AudioBridge.lnk'));
  DeleteFile(ExpandConstant('{commondesktop}\AudioBridge.lnk'));
  DeleteFile(ExpandConstant('{userdesktop}\AudioBridge.lnk'));
  DelTree(ExpandConstant('{commonprograms}\AudioBridge'), True, True, True);
  DelTree(ExpandConstant('{userprograms}\AudioBridge'), True, True, True);
  DelTree(ExpandConstant('{autoprograms}\AudioBridge'), True, True, True);

  // 6) Autostart antigo — o novo é recriado em [Registry] já com o caminho novo
  RegDeleteValue(HKCU, RUN_KEY, 'AudioBridge');
  RegDeleteValue(HKLM, RUN_KEY, 'AudioBridge');

  // 7) Registro de desinstalação antigo, em todas as vistas
  RegDeleteKeyIncludingSubkeys(HKLM, OLD_UNINSTALL_KEY);
  RegDeleteKeyIncludingSubkeys(HKLM, OLD_UNINSTALL_KEY_32);
  RegDeleteKeyIncludingSubkeys(HKCU, OLD_UNINSTALL_KEY);
  RegDeleteKeyIncludingSubkeys(HKCU, OLD_UNINSTALL_KEY_32);

  // Não apagar {localappdata}\AudioBridge: lá ficam o log e a config
  // (o celular escolhido). Isso é dado do usuário, não o programa antigo.
end;

function InitializeSetup(): Boolean;
begin
  RemoveOldInstallations;
  Result := True;
  // Se o .exe antigo continua preso (em uso), melhor cancelar aqui com um
  // aviso claro do que falhar no meio da cópia dos arquivos.
  if FileExists(ExpandConstant('{autopf}\AudioBridge\AudioBridge.exe')) or
     FileExists(ExpandConstant('{pf}\AudioBridge\AudioBridge.exe')) or
     FileExists(ExpandConstant('{localappdata}\Programs\AudioBridge\AudioBridge.exe')) or
     FileExists(ExpandConstant('{autopf}\AudioBridge\adb\adb.exe')) or
     FileExists(ExpandConstant('{pf}\AudioBridge\adb\adb.exe')) then
  begin
    MsgBox('Não foi possível fechar o AudioBridge antigo, e os arquivos continuam em uso'
           + ' (o programa ou o servidor adb continua rodando).'
           + ' Cancele a instalação, clique com o botão direito no ícone do AudioBridge na bandeja'
           + ' (perto do relógio) e escolha Sair — ou encerre AudioBridge.exe e adb.exe no Gerenciador de Tarefas'
           + ' — e depois rode o instalador de novo.', mbError, MB_OK);
    Result := False;
  end;
end;

// Logo antes de copiar os arquivos, limpa de novo: se o programa antigo
// voltou a rodar enquanto o assistente do instalador estava aberto, ele é
// fechado e a pasta antiga apagada outra vez, na hora da cópia.
procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssInstall then
    RemoveOldInstallations;
end;
