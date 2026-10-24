; SDM Desktop (Electron UI + Python engine). Same AppId and folder as 1.x, so it
; upgrades the old Tk version in place and the unpacked browser extension path
; (<app>\browser_extension) the browser already knows keeps working.
#ifndef MyAppVersion
  #define MyAppVersion "2.1.2"
#endif
#define MyAppName "Surena Download Manager"
#define MyAppPublisher "Surena Download Manager contributors"
#define Unpacked "..\desktop\release\win-unpacked"

[Setup]
AppId={{8F839EAC-731D-4FD5-9836-5FC641D76862}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\Surena Download Manager
DefaultGroupName=Surena Download Manager
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=SDM-Desktop-Setup-{#MyAppVersion}-x64
SetupIconFile=..\assets\icons\sdm.ico
UninstallDisplayIcon={app}\SDM.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional shortcuts:"
Name: "startup"; Description: "Start SDM in the tray when Windows starts"; GroupDescription: "Startup:"; Flags: unchecked

[InstallDelete]
; Files from the 1.x Tk build that the Electron layout no longer uses.
Type: files; Name: "{app}\SDMNativeHost.exe"

[Files]
Source: "{#Unpacked}\*"; DestDir: "{app}"; Excludes: "browser_extension\*"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\browser_extension\*"; DestDir: "{app}\browser_extension"; Excludes: "__pycache__,*.py,*.template"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Surena Download Manager"; Filename: "{app}\SDM.exe"
Name: "{group}\Browser extension folder"; Filename: "{app}\browser_extension"
Name: "{group}\Activate browser integration"; Filename: "{app}\browser_extension\install.html"
Name: "{group}\Uninstall Surena Download Manager"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Surena Download Manager"; Filename: "{app}\SDM.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Google\Chrome\NativeMessagingHosts\com.surena.sdm"; ValueType: string; ValueName: ""; ValueData: "{app}\browser_extension\native_host\chromium.json"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Microsoft\Edge\NativeMessagingHosts\com.surena.sdm"; ValueType: string; ValueName: ""; ValueData: "{app}\browser_extension\native_host\chromium.json"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\BraveSoftware\Brave-Browser\NativeMessagingHosts\com.surena.sdm"; ValueType: string; ValueName: ""; ValueData: "{app}\browser_extension\native_host\chromium.json"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Chromium\NativeMessagingHosts\com.surena.sdm"; ValueType: string; ValueName: ""; ValueData: "{app}\browser_extension\native_host\chromium.json"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Vivaldi\NativeMessagingHosts\com.surena.sdm"; ValueType: string; ValueName: ""; ValueData: "{app}\browser_extension\native_host\chromium.json"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Mozilla\NativeMessagingHosts\com.surena.sdm"; ValueType: string; ValueName: ""; ValueData: "{app}\browser_extension\native_host\firefox.json"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "SurenaDownloadManager"; ValueData: """{app}\SDM.exe"" --hidden"; Tasks: startup; Flags: uninsdeletevalue

[Run]
; SDM opens its setup wizard on first launch to activate the browser extension.
; install.html stays in the Start menu as a fallback guide.
Filename: "{app}\SDM.exe"; Description: "Launch SDM and activate browser integration"; Flags: nowait postinstall skipifsilent

[Code]
// Write native-messaging manifests with an absolute host path. The app
// rewrites them on every start too; this makes the browser hand-off work
// before the first launch.
function JsonEscape(const Value: String): String;
begin
  Result := Value;
  StringChangeEx(Result, '\', '\\', True);
  StringChangeEx(Result, '"', '\"', True);
end;

procedure WriteManifest(const FileName, Origins: String);
var
  Text: String;
begin
  Text := '{' + #13#10 +
    '  "name": "com.surena.sdm",' + #13#10 +
    '  "description": "Surena Download Manager native host",' + #13#10 +
    '  "path": "' + JsonEscape(ExpandConstant('{app}\resources\backend\SDMNativeHost.exe')) + '",' + #13#10 +
    '  "type": "stdio",' + #13#10 +
    Origins + #13#10 + '}' + #13#10;
  SaveStringToFile(ExpandConstant('{app}\browser_extension\native_host\') + FileName, Text, False);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    WriteManifest('chromium.json', '  "allowed_origins": ["chrome-extension://kakebklddibdphkjnlpggjhdiclodpnh/"]');
    WriteManifest('firefox.json', '  "allowed_extensions": ["sdm@surena.local"]');
  end;
end;
