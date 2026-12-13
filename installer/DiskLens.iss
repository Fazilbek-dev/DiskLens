; Установщик DiskLens. Версию передаёт build.ps1: ISCC /DAppVersion=0.1.0 installer\DiskLens.iss
#ifndef AppVersion
  #error Передайте версию: ISCC /DAppVersion=<версия> installer\DiskLens.iss
#endif

[Setup]
; AppId не менять никогда: по нему новая версия узнаёт уже установленную.
AppId={{AF4DE86D-FBAE-44FF-B4B0-7A760D9D9C92}
AppName=DiskLens
AppVersion={#AppVersion}
AppPublisher=Fazilbek (Fazilbek-dev)
AppPublisherURL=https://github.com/Fazilbek-dev/DiskLens
; Без прав администратора: {autopf} здесь значит %LOCALAPPDATA%\Programs
PrivilegesRequired=lowest
DefaultDirName={autopf}\DiskLens
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
; Программа держит этот мьютекс, пока открыта: переносить или удалять файлы на ходу нельзя.
AppMutex=DiskLensRunning
OutputDir=..\dist
OutputBaseFilename=DiskLens-Setup-{#AppVersion}
SetupIconFile=..\app.ico
UninstallDisplayIcon={app}\DiskLens.exe
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
; Язык установщика - язык Windows. Если его нет в списке, берётся первый, английский.
ShowLanguageDialog=no
UsePreviousLanguage=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "french"; MessagesFile: "compiler:Languages\French.isl"
Name: "german"; MessagesFile: "compiler:Languages\German.isl"
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"
Name: "ukrainian"; MessagesFile: "compiler:Languages\Ukrainian.isl"
Name: "japanese"; MessagesFile: "compiler:Languages\Japanese.isl"

[CustomMessages]
english.DesktopIcon=Create a desktop shortcut
russian.DesktopIcon=Создать ярлык на рабочем столе
spanish.DesktopIcon=Crear un acceso directo en el escritorio
brazilianportuguese.DesktopIcon=Criar um atalho na área de trabalho
french.DesktopIcon=Créer un raccourci sur le bureau
german.DesktopIcon=Verknüpfung auf dem Desktop erstellen
turkish.DesktopIcon=Masaüstünde kısayol oluştur
ukrainian.DesktopIcon=Створити ярлик на робочому столі
japanese.DesktopIcon=デスクトップにショートカットを作成する
english.Launch=Launch DiskLens
russian.Launch=Запустить DiskLens
spanish.Launch=Iniciar DiskLens
brazilianportuguese.Launch=Abrir o DiskLens
french.Launch=Lancer DiskLens
german.Launch=DiskLens starten
turkish.Launch=DiskLens’i başlat
ukrainian.Launch=Запустити DiskLens
japanese.Launch=DiskLens を起動する
english.RemoveData=Delete the scan history and settings? Folders you moved to another drive will stay where they are and keep working.
russian.RemoveData=Удалить историю сканов и настройки? Папки, которые вы перенесли на другой диск, останутся на месте и продолжат работать.
spanish.RemoveData=¿Eliminar el historial de análisis y la configuración? Las carpetas que movió a otra unidad se quedarán donde están y seguirán funcionando.
brazilianportuguese.RemoveData=Excluir o histórico de análises e as configurações? As pastas movidas para outra unidade continuarão onde estão e funcionando.
french.RemoveData=Supprimer l’historique des analyses et les paramètres ? Les dossiers déplacés vers un autre disque resteront à leur place et continueront de fonctionner.
german.RemoveData=Scanverlauf und Einstellungen löschen? Auf ein anderes Laufwerk verschobene Ordner bleiben, wo sie sind, und funktionieren weiter.
turkish.RemoveData=Tarama geçmişi ve ayarlar silinsin mi? Başka bir sürücüye taşıdığınız klasörler yerinde kalır ve çalışmaya devam eder.
ukrainian.RemoveData=Видалити історію сканувань і параметри? Папки, які ви перенесли на інший диск, залишаться на місці й працюватимуть далі.
japanese.RemoveData=スキャン履歴と設定を削除しますか？別のドライブに移動したフォルダーはそのまま残り、引き続き使えます。

[Tasks]
Name: "desktopicon"; Description: "{cm:DesktopIcon}"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\DiskLens\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\DiskLens"; Filename: "{app}\DiskLens.exe"
Name: "{autodesktop}\DiskLens"; Filename: "{app}\DiskLens.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\DiskLens.exe"; Description: "{cm:Launch}"; Flags: nowait postinstall skipifsilent

; После обновления из программы (ключ /UPDATE) открываем новую версию сами
Filename: "{app}\DiskLens.exe"; Flags: nowait; Check: IsUpdate

[Code]
function IsUpdate: Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), '/UPDATE') = 0 then
      Result := True;
end;

// При обновлении ждём до минуты, пока программа закроется. Не закрылась - ничего не трогаем.
function InitializeSetup: Boolean;
var
  I: Integer;
begin
  Result := True;
  if not IsUpdate then
    Exit;
  for I := 1 to 120 do
  begin
    if not CheckForMutexes('DiskLensRunning') then
      Exit;
    Sleep(500);
  end;
  Result := False;
end;

// Журнал переносов moved.json не удаляем никогда: без него новая установка
// не сможет вернуть перенесённые папки на место.
procedure CurUninstallStepChanged(Step: TUninstallStep);
var
  Data: String;
begin
  if Step <> usPostUninstall then
    Exit;
  Data := GetEnv('USERPROFILE') + '\.disklens';
  DelTree(Data + '\update', True, True, True);
  if DirExists(Data) and (SuppressibleMsgBox(CustomMessage('RemoveData'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES) then
  begin
    DelTree(Data + '\snapshots', True, True, True);
    DeleteFile(Data + '\settings.json');
    RemoveDir(Data);
  end;
end;
