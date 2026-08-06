#define MyAppName "Surena Download Manager"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Surena Download Manager contributors"
#define MyAppExeName "SDM.exe"

[Setup]
AppId={{8F839EAC-731D-4FD5-9836-5FC641D76862}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\Surena Download Manager
DefaultGroupName=Surena Download Manager
AllowNoIcons=yes
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog commandline
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=SDM-Setup-1.0.0-x64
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
Name: "browserintegration"; Description: "Register Chrome/Edge browser integration"; GroupDescription: "Browser integration:"; Flags: unchecked

[Files]
Source: "..\dist\SDM.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dist\SDMNativeHost.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\browser_extension\manifest.json"; DestDir: "{app}\browser_extension"; Flags: ignoreversion
Source: "..\browser_extension\background.js"; DestDir: "{app}\browser_extension"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Surena Download Manager"; Filename: "{app}\SDM.exe"
Name: "{group}\Uninstall Surena Download Manager"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Surena Download Manager"; Filename: "{app}\SDM.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Google\Chrome\NativeMessagingHosts\com.surena.sdm"; ValueType: string; ValueName: ""; ValueData: "{localappdata}\SurenaDownloadManager\browser\com.surena.sdm.json"; Tasks: browserintegration; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Microsoft\Edge\NativeMessagingHosts\com.surena.sdm"; ValueType: string; ValueName: ""; ValueData: "{localappdata}\SurenaDownloadManager\browser\com.surena.sdm.json"; Tasks: browserintegration; Flags: uninsdeletekey

[Run]
Filename: "{app}\SDM.exe"; Description: "Launch Surena Download Manager"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: files; Name: "{localappdata}\SurenaDownloadManager\browser\com.surena.sdm.json"
Type: dirifempty; Name: "{localappdata}\SurenaDownloadManager\browser"

[Code]
var
  ExtensionPage: TInputQueryWizardPage;

procedure InitializeWizard;
begin
  ExtensionPage := CreateInputQueryPage(wpSelectTasks,
    'Browser extension identifier',
    'Connect the unpacked Chrome/Edge extension',
    'If browser integration is selected, paste the extension ID shown by chrome://extensions or edge://extensions.');
  ExtensionPage.Add('Extension ID:', False);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  ManifestDir, ManifestPath, HostPath, Json: string;
begin
  if (CurStep = ssPostInstall) and WizardIsTaskSelected('browserintegration') then
  begin
    if ExtensionPage.Values[0] = '' then
      RaiseException('Browser integration requires the unpacked extension ID.');
    ManifestDir := ExpandConstant('{localappdata}\SurenaDownloadManager\browser');
    ForceDirectories(ManifestDir);
    ManifestPath := ManifestDir + '\com.surena.sdm.json';
    HostPath := ExpandConstant('{app}\SDMNativeHost.exe');
    StringChangeEx(HostPath, '\', '\\', True);
    Json := '{"name":"com.surena.sdm","description":"Surena Download Manager native host","path":"' +
      HostPath + '","type":"stdio","allowed_origins":["chrome-extension://' + ExtensionPage.Values[0] + '/"]}';
    SaveStringToFile(ManifestPath, Json, False);
  end;
end;
