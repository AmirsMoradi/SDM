#define MyAppName "Surena Download Manager"
#define MyAppVersion "1.0.2"
#define MyAppPublisher "Surena Download Manager contributors"
#define MyAppExeName "SDM.exe"

[Setup]
AppId={{8F839EAC-731D-4FD5-9836-5FC641D76862}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\Surena Download Manager
DefaultGroupName=Surena Download Manager
AllowNoIcons=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=SDM-Setup-1.0.2-x64
SetupIconFile=..\assets\icons\sdm.ico
UninstallDisplayIcon={app}\SDM.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked
Name: "browserintegration"; Description: "Prepare browser download integration (one-time extension activation required)"; GroupDescription: "Browser integration:"

[Files]
Source: "..\dist\SDM.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dist\SDMNativeHost.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\browser_extension\manifest.json"; DestDir: "{app}\browser_extension"; Flags: ignoreversion
Source: "..\browser_extension\background.js"; DestDir: "{app}\browser_extension"; Flags: ignoreversion
Source: "..\browser_extension\prompt.html"; DestDir: "{app}\browser_extension"; Flags: ignoreversion
Source: "..\browser_extension\prompt.css"; DestDir: "{app}\browser_extension"; Flags: ignoreversion
Source: "..\browser_extension\prompt.js"; DestDir: "{app}\browser_extension"; Flags: ignoreversion
Source: "..\browser_extension\install.html"; DestDir: "{app}\browser_extension"; Flags: ignoreversion
Source: "..\browser_extension\install.css"; DestDir: "{app}\browser_extension"; Flags: ignoreversion
Source: "..\browser_extension\install.js"; DestDir: "{app}\browser_extension"; Flags: ignoreversion
Source: "..\browser_extension\firefox\*"; DestDir: "{app}\browser_extension\firefox"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\browser_extension\native_host\chromium.json"; DestDir: "{app}\browser_extension\native_host"; Flags: ignoreversion
Source: "..\browser_extension\native_host\firefox.json"; DestDir: "{app}\browser_extension\native_host"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Surena Download Manager"; Filename: "{app}\SDM.exe"
Name: "{group}\Set up browser integration"; Filename: "{app}\browser_extension\install.html"; Tasks: browserintegration
Name: "{group}\Uninstall Surena Download Manager"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Surena Download Manager"; Filename: "{app}\SDM.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Google\Chrome\NativeMessagingHosts\com.surena.sdm"; ValueType: string; ValueName: ""; ValueData: "{app}\browser_extension\native_host\chromium.json"; Tasks: browserintegration; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Microsoft\Edge\NativeMessagingHosts\com.surena.sdm"; ValueType: string; ValueName: ""; ValueData: "{app}\browser_extension\native_host\chromium.json"; Tasks: browserintegration; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\BraveSoftware\Brave-Browser\NativeMessagingHosts\com.surena.sdm"; ValueType: string; ValueName: ""; ValueData: "{app}\browser_extension\native_host\chromium.json"; Tasks: browserintegration; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Chromium\NativeMessagingHosts\com.surena.sdm"; ValueType: string; ValueName: ""; ValueData: "{app}\browser_extension\native_host\chromium.json"; Tasks: browserintegration; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Vivaldi\NativeMessagingHosts\com.surena.sdm"; ValueType: string; ValueName: ""; ValueData: "{app}\browser_extension\native_host\chromium.json"; Tasks: browserintegration; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Opera Software\NativeMessagingHosts\com.surena.sdm"; ValueType: string; ValueName: ""; ValueData: "{app}\browser_extension\native_host\chromium.json"; Tasks: browserintegration; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Mozilla\NativeMessagingHosts\com.surena.sdm"; ValueType: string; ValueName: ""; ValueData: "{app}\browser_extension\native_host\firefox.json"; Tasks: browserintegration; Flags: uninsdeletekey

[Run]
Filename: "{app}\SDM.exe"; Description: "Launch Surena Download Manager"; Flags: nowait postinstall skipifsilent
Filename: "{app}\browser_extension\install.html"; Description: "Open the one-time browser extension setup guide"; Flags: shellexec postinstall skipifsilent; Tasks: browserintegration

[InstallDelete]
Type: files; Name: "{localappdata}\SurenaDownloadManager\browser\com.surena.sdm.json"

[UninstallDelete]
Type: files; Name: "{localappdata}\SurenaDownloadManager\browser\com.surena.sdm.json"
Type: dirifempty; Name: "{localappdata}\SurenaDownloadManager\browser"
