; Instalador (Setup.exe) do Assistente de Voz 3.0 — Inno Setup 6
; Antes de instalar, remove QUALQUER instalação antiga do Assistente de Voz
; (desinstalador, pasta, atalhos, registro e processos em execução).

#define AppName "Assistente de Voz"
#define AppVersion "5.2"
#define AppExe "AssistenteVoz.exe"

[Setup]
AppId={{C3A9F1D2-6B44-4E77-9A31-5D0C7E8F2B10}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=JoaoVitorMelo
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=installer
OutputBaseFilename=SetupAssistenteVoz.5.2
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

[Tasks]
Name: "desktopicon"; Description: "Criar atalho na área de trabalho"; GroupDescription: "Atalhos:"
Name: "startup"; Description: "Iniciar o Jarvis junto com o Windows"; GroupDescription: "Inicialização:"; Flags: unchecked

[InstallDelete]
Type: filesandordirs; Name: "{app}\adb"

[Files]
Source: "dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion
; Ferramenta ADB (platform-tools): usada para mandar a voz para o celular (AudioBridge).
Source: "adb\*"; DestDir: "{app}\adb"; Flags: ignoreversion recursesubdirs createallsubdirs skipifsourcedoesntexist
; Pasta "modelos": prints recortados da tela para o Jarvis clicar por voz.
Source: "modelos\*"; DestDir: "{app}\modelos"; Flags: ignoreversion recursesubdirs createallsubdirs skipifsourcedoesntexist
; Tesseract (OCR): le o texto da tela para clicar em menus e botoes.
Source: "tesseract\*"; DestDir: "{app}\tesseract"; Flags: ignoreversion recursesubdirs createallsubdirs skipifsourcedoesntexist
; Ponte do navegador: extensao do Chrome/Edge que leva WhatsApp, Instagram e
; TikTok ate o assistente (e traz as respostas de volta).
Source: "ponte\*"; DestDir: "{app}\ponte"; Flags: ignoreversion recursesubdirs createallsubdirs skipifsourcedoesntexist

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\Desinstalar {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon
Name: "{userstartup}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: startup

[Run]
Filename: "{app}\{#AppExe}"; Description: "Abrir {#AppName}"; Flags: nowait postinstall skipifsilent

[Code]
const
  OLD_UNINSTALL_KEY = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{C3A9F1D2-6B44-4E77-9A31-5D0C7E8F2B10}_is1';

procedure KillApp;
var
  rc: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /T /IM AssistenteVoz.exe', '',
       SW_HIDE, ewWaitUntilTerminated, rc);
  Sleep(800);
end;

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

procedure RemoveOldInstallations;
var
  uninst: String;
  rc: Integer;
begin
  KillApp;

  if RegQueryStringValue(HKLM, OLD_UNINSTALL_KEY, 'UninstallString', uninst) then
  begin
    uninst := RemoveQuotes(uninst);
    if FileExists(uninst) then
      Exec(uninst, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', '',
           SW_HIDE, ewWaitUntilTerminated, rc);
  end;

  ForceRemoveFolder(ExpandConstant('{autopf}\Assistente de Voz'));
  ForceRemoveFolder(ExpandConstant('{pf}\Assistente de Voz'));

  DeleteFile(ExpandConstant('{autopf}\Assistente de Voz\AssistenteVoz.exe'));

  DeleteFile(ExpandConstant('{autodesktop}\Assistente de Voz.lnk'));
  DeleteFile(ExpandConstant('{commondesktop}\Assistente de Voz.lnk'));
  DeleteFile(ExpandConstant('{userdesktop}\Assistente de Voz.lnk'));
  DelTree(ExpandConstant('{commonprograms}\Assistente de Voz'), True, True, True);
  DelTree(ExpandConstant('{userprograms}\Assistente de Voz'), True, True, True);

  RegDeleteKeyIncludingSubkeys(HKLM, OLD_UNINSTALL_KEY);
end;

function InitializeSetup(): Boolean;
begin
  RemoveOldInstallations;
  Result := True;
end;
