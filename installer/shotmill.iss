; Shotmill - local screenshot and screen recorder.
; Copyright (C) 2026 Shotmill contributors
;
; This program is free software: you can redistribute it and/or modify
; it under the terms of the GNU General Public License as published by
; the Free Software Foundation, either version 3 of the License, or
; (at your option) any later version.
;
; This program is distributed in the hope that it will be useful,
; but WITHOUT ANY WARRANTY; without even the implied warranty of
; MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
; GNU General Public License for more details.
;
; You should have received a copy of the GNU General Public License
; along with this program.  If not, see <https://www.gnu.org/licenses/>.
;
; Per-user installer for Shotmill.exe, no administrator rights needed.
; Build with Inno Setup 6:
;   iscc /DAppVersion=1.0.0 /DSourceExe=<path to Shotmill.exe> installer\shotmill.iss
; Paths, the Run value and the mutex must match shotmill/core/install.py;
; tests/test_install.py checks this.

#ifndef AppVersion
  #error Pass the version: iscc /DAppVersion=x.y.z
#endif
#ifndef SourceExe
  #define SourceExe "..\dist\Shotmill.exe"
#endif
#ifndef OutputDir
  #define OutputDir "..\out"
#endif
#define AppGuid "08465A54-7849-4E66-8EE1-9F9DFCF0D7C6"
#define AppIdSetting "{{" + AppGuid + "}"
#define AppMutex "ShotmillRunning"
#define RunKey "Software\Microsoft\Windows\CurrentVersion\Run"

[Setup]
AppId={#AppIdSetting}
AppName=Shotmill
AppVersion={#AppVersion}
AppVerName=Shotmill {#AppVersion}
AppPublisher=Shotmill contributors
AppPublisherURL=https://github.com/shotmillapp/shotmill
AppSupportURL=https://github.com/shotmillapp/shotmill/issues
AppUpdatesURL=https://github.com/shotmillapp/shotmill/releases
AppCopyright=Copyright (C) 2026 Shotmill contributors
AppMutex={#AppMutex}
PrivilegesRequired=lowest
DefaultDirName={userpf}\Shotmill
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#OutputDir}
OutputBaseFilename=Shotmill-Setup
SetupIconFile=..\shotmill\shotmill.ico
UninstallDisplayIcon={app}\Shotmill.exe
UninstallDisplayName=Shotmill
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
CloseApplications=yes
RestartApplications=no
VersionInfoVersion={#AppVersion}
VersionInfoProductName=Shotmill
VersionInfoDescription=Shotmill Setup
SetupLogging=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "autostart"; Description: "Start Shotmill with &Windows"; GroupDescription: "Startup:"
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#SourceExe}"; DestDir: "{app}"; DestName: "Shotmill.exe"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion
Source: "..\THIRD-PARTY-NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Shotmill"; Filename: "{app}\Shotmill.exe"
Name: "{autodesktop}\Shotmill"; Filename: "{app}\Shotmill.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Shotmill"; ValueData: """{app}\Shotmill.exe"" --minimized"; Tasks: autostart

[Run]
Filename: "{app}\Shotmill.exe"; Description: "{cm:LaunchProgram,Shotmill}"; Flags: nowait postinstall skipifsilent

[Code]
var
  TasksInitialized: Boolean;

function IsUpgrade(): Boolean;
begin
  Result := RegKeyExists(HKCU,
    'Software\Microsoft\Windows\CurrentVersion\Uninstall\{' + '{#AppGuid}' + '}_is1');
end;

function RunValuePointsTo(const Dir: String): Boolean;
var
  Value: String;
begin
  Result := RegQueryStringValue(HKCU, '{#RunKey}', 'Shotmill', Value) and
    (Pos(Lowercase(AddBackslash(Dir) + 'Shotmill.exe'), Lowercase(Value)) > 0);
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  { On upgrade, start from the current Start with Windows state:
    the program may have changed it since the last setup.
    Silent installs use /TASKS or /MERGETASKS as given. }
  if (CurPageID = wpSelectTasks) and not TasksInitialized and not WizardSilent() then
  begin
    TasksInitialized := True;
    if RegValueExists(HKCU, '{#RunKey}', 'Shotmill') then
      WizardSelectTasks('autostart')
    else if IsUpgrade() then
      WizardSelectTasks('!autostart');
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and not WizardIsTaskSelected('autostart') then
    RegDeleteValue(HKCU, '{#RunKey}', 'Shotmill');
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  { The program may have enabled Start with Windows after setup.
    Leave a value that points to another copy of Shotmill. }
  if (CurUninstallStep = usPostUninstall) and RunValuePointsTo(ExpandConstant('{app}')) then
    RegDeleteValue(HKCU, '{#RunKey}', 'Shotmill');
end;
