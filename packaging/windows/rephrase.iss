; Builds RephraseSetup.exe with Inno Setup 6, from the output of PyInstaller.
[Setup]
AppId=io.github.rephrase.Rephrase
AppName=Rephrase
AppVersion=0.1.0
AppPublisher=Aman Agarwal
DefaultDirName={autopf}\Rephrase
DisableProgramGroupPage=yes
; Installs for the current user only, so it asks for no administrator rights.
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=..\..\LICENSE
SetupIconFile=..\..\data\rephrase.ico
UninstallDisplayIcon={app}\Rephrase.exe
OutputDir=..\..\dist
OutputBaseFilename=RephraseSetup
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: autostart; Description: "Start Rephrase when I sign in"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\..\dist\Rephrase\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "..\..\LICENSE"; DestDir: "{app}"
Source: "..\..\THIRD_PARTY.md"; DestDir: "{app}"

[Icons]
Name: "{autoprograms}\Rephrase"; Filename: "{app}\Rephrase.exe"

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Rephrase"; ValueData: """{app}\Rephrase.exe"" --background"; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\Rephrase.exe"; Description: "Start Rephrase"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: files; Name: "{userappdata}\rephrase\api-key"

[UninstallRun]
Filename: "{app}\Rephrase.exe"; Parameters: "--quit"; RunOnceId: "QuitRephrase"

[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  { Files of a running copy cannot be replaced. }
  if FileExists(ExpandConstant('{app}\Rephrase.exe')) then
  begin
    Exec(ExpandConstant('{app}\Rephrase.exe'), '--quit', '', SW_HIDE, ewWaitUntilTerminated, Code);
    Sleep(1000);
  end;
  Result := '';
end;
