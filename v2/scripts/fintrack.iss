#define AppVersion "2.0.0"
[Setup]
AppId={{FB326341-44DF-474A-A3DA-29DC3CB60286}
AppName=Fintrack V2
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\Fintrack V2
DefaultGroupName=Fintrack V2
PrivilegesRequired=lowest
OutputDir=..\release
OutputBaseFilename=Fintrack-V2-Setup
SetupIconFile=..\src-tauri\icons\icon.ico
Compression=lzma2
SolidCompression=yes
[Files]
Source: "..\src-tauri\target\release\fintrack-v2.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\src-tauri\target\release\fintrack-worker.exe"; DestDir: "{app}"; Flags: ignoreversion
[Icons]
Name: "{group}\Fintrack V2"; Filename: "{app}\fintrack-v2.exe"
Name: "{group}\Uninstall Fintrack V2"; Filename: "{uninstallexe}"
[Run]
Filename: "{app}\fintrack-v2.exe"; Description: "Launch Fintrack V2"; Flags: nowait postinstall skipifsilent
