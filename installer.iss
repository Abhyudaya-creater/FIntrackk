; installer.iss — Inno Setup script for Meta Ads Invoice Dashboard.
; Compile with: ISCC installer.iss  (produces Output\MetaAdsInvoiceDashboard_Setup.exe)
; Prerequisite: run `pyinstaller` first so dist\MetaAdsInvoiceDashboard.exe exists.

#define MyAppName "Meta Ads Invoice Dashboard"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "CA Firm Name"
#define MyAppExeName "MetaAdsInvoiceDashboard.exe"

[Setup]
AppId={{8F2C0F0E-7B6D-4C8E-9E62-3E2A6E1B6E10}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
; Per-user install under %LOCALAPPDATA% — no admin rights / UAC prompt
; required, so a non-technical CA can install on a locked-down PC.
DefaultDirName={localappdata}\Programs\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=Output
OutputBaseFilename=MetaAdsInvoiceDashboard_Setup
SetupIconFile=assets\icon.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\{#MyAppExeName}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional shortcuts:"

[Files]
Source: "dist\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Application data (database, exports) lives in %LOCALAPPDATA% and is left
; in place on uninstall so the CA does not lose invoices by accident.
