; ============================================================
;  RebootCom v1.0 - Inno Setup Script
;  Letakkan file ini di folder yang sama dengan build_installer.bat
; ============================================================

#define MyAppName      "RebootCom"
#define MyAppVersion   "1.0"
#define MyAppPublisher "RebootCom"
#define MyAppExeName   "rebootcom.exe"
#define MyAppURL       "https://rebootcom.id"
#define MySourceDir    "dist\rebootcom"
#define MyOutputDir    "installer_output"

[Setup]
; -- Identitas aplikasi --
AppId={{E4A7C2B1-3F8D-4A9E-B6C5-1D2E3F4A5B6C}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
AppPublisher={#MyAppPublisher}
AppCopyright=Copyright (C) 2025 {#MyAppPublisher}

; -- Output installer --
OutputDir={#MyOutputDir}
OutputBaseFilename=RebootCom_v1.0_Setup
SetupIconFile=Reboot_logo.ico
UninstallDisplayIcon={app}\{#MyAppExeName}

; -- Kompresi --
Compression=lzma2/ultra64
SolidCompression=yes
LZMAUseSeparateProcess=yes

; -- Instalasi --
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=no
DisableDirPage=no
AllowNoIcons=no

; -- Tampilan --
WizardStyle=modern
WizardResizable=no
ShowLanguageDialog=no

; -- Hak akses --
; Ganti "admin" ke "lowest" jika tidak butuh hak admin
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog

; -- Arsitektur --
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

; -- Uninstall --
UninstallDisplayName={#MyAppName} v{#MyAppVersion}
CreateUninstallRegKey=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon";     Description: "Buat shortcut di Desktop";        GroupDescription: "Shortcut:"; Flags: unchecked
Name: "quicklaunchicon"; Description: "Buat shortcut di Quick Launch";   GroupDescription: "Shortcut:"; Flags: unchecked; OnlyBelowVersion: 6.1; Check: not IsAdminInstallMode

[Files]
; -- Semua file dari folder dist\rebootcom --
Source: "{#MySourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

; -- File Python tambahan (auth & activation) --
; Sudah dicopy ke dist\rebootcom oleh build_installer.bat step 5/6

[Icons]
; Start Menu
Name: "{group}\{#MyAppName}";             Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall {#MyAppName}";   Filename: "{uninstallexe}"

; Desktop (opsional)
Name: "{autodesktop}\{#MyAppName}";       Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

; Quick Launch (opsional, Windows XP/Vista)
Name: "{userappdata}\Microsoft\Internet Explorer\Quick Launch\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: quicklaunchicon

[Run]
; Jalankan aplikasi setelah install selesai
Filename: "{app}\{#MyAppExeName}"; \
    Description: "Jalankan {#MyAppName} sekarang"; \
    Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Hapus folder data aplikasi saat uninstall (opsional)
; Type: filesandordirs; Name: "{userappdata}\{#MyAppName}"

[Registry]
; Daftarkan aplikasi di registry (untuk Add/Remove Programs)
Root: HKLM; Subkey: "Software\{#MyAppPublisher}\{#MyAppName}"; \
    ValueType: string; ValueName: "InstallPath"; ValueData: "{app}"; \
    Flags: uninsdeletekey

Root: HKLM; Subkey: "Software\{#MyAppPublisher}\{#MyAppName}"; \
    ValueType: string; ValueName: "Version"; ValueData: "{#MyAppVersion}"; \
    Flags: uninsdeletekey

[Code]
// ============================================================
//  Cek apakah RebootCom sudah terinstall sebelumnya
// ============================================================
function GetUninstallString(): String;
var
  sUnInstPath: String;
  sUnInstallString: String;
begin
  sUnInstPath := ExpandConstant('Software\Microsoft\Windows\CurrentVersion\Uninstall\{#emit SetupSetting("AppId")}_is1');
  sUnInstallString := '';
  if not RegQueryStringValue(HKLM, sUnInstPath, 'UninstallString', sUnInstallString) then
    RegQueryStringValue(HKCU, sUnInstPath, 'UninstallString', sUnInstallString);
  Result := sUnInstallString;
end;

function IsUpgrade(): Boolean;
begin
  Result := (GetUninstallString() <> '');
end;

function UnInstallOldVersion(): Integer;
var
  sUnInstallString: String;
  iResultCode: Integer;
begin
  Result := 0;
  sUnInstallString := GetUninstallString();
  if sUnInstallString <> '' then begin
    sUnInstallString := RemoveQuotes(sUnInstallString);
    if Exec(sUnInstallString, '/SILENT /NORESTART /SUPPRESSMSGBOXES', '', SW_HIDE, ewWaitUntilTerminated, iResultCode) then
      Result := 3
    else
      Result := 2;
  end else
    Result := 1;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssInstall then begin
    if IsUpgrade() then
      UnInstallOldVersion();
  end;
end;
