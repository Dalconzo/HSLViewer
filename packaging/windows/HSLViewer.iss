#define MyAppName "HSLViewer"
#define MyAppPublisher "David Dalconzo"
#define MyAppURL "https://github.com/Dalconzo/HSLViewer"
#define MyAppExeName "HSLViewer.exe"
#define MyAppProgID "HSLViewer.Trace.1"

#ifndef MyAppVersion
  #define MyAppVersion GetEnv("HSLVIEWER_VERSION")
#endif
#ifndef MyAppSourceDir
  #define MyAppSourceDir GetEnv("HSLVIEWER_APP_DIR")
#endif
#ifndef MyNumericVersion
  #define MyNumericVersion GetEnv("HSLVIEWER_NUMERIC_VERSION")
#endif
#ifndef MyOutputDir
  #define MyOutputDir GetEnv("HSLVIEWER_OUTPUT_DIR")
#endif

#if MyAppVersion == ""
  #error HSLVIEWER_VERSION is required
#endif
#if MyAppSourceDir == ""
  #error HSLVIEWER_APP_DIR is required
#endif
#if MyNumericVersion == ""
  #error HSLVIEWER_NUMERIC_VERSION is required
#endif
#if MyOutputDir == ""
  #error HSLVIEWER_OUTPUT_DIR is required
#endif

[Setup]
AppId={{D1CE1BBF-545A-45D5-920E-C91250313C79}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}/issues
AppUpdatesURL={#MyAppURL}/releases
DefaultDirName={localappdata}\Programs\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
LicenseFile=..\..\LICENSE
OutputDir={#MyOutputDir}
OutputBaseFilename=HSLViewer-{#MyAppVersion}-windows-x64-setup
UninstallDisplayIcon={app}\{#MyAppExeName}
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ChangesAssociations=yes
CloseApplications=yes
RestartApplications=no
SetupLogging=yes
VersionInfoVersion={#MyNumericVersion}
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription={#MyAppName} installer
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppVersion}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked
Name: "defaultapps"; Description: "Choose HSLViewer as the default app for .trc files"; GroupDescription: "File associations:"; Flags: checkedonce

[Files]
Source: "{#MyAppSourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\HSLViewer"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall HSLViewer"; Filename: "{uninstallexe}"
Name: "{autodesktop}\HSLViewer"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
; Register a versioned ProgID and an Open With option without overwriting Windows UserChoice.
Root: HKCU; Subkey: "Software\Classes\{#MyAppProgID}"; ValueType: string; ValueName: ""; ValueData: "Hamilton trace log"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\{#MyAppProgID}"; ValueType: string; ValueName: "FriendlyTypeName"; ValueData: "Hamilton trace log"
Root: HKCU; Subkey: "Software\Classes\{#MyAppProgID}"; ValueType: string; ValueName: "PerceivedType"; ValueData: "text"
Root: HKCU; Subkey: "Software\Classes\{#MyAppProgID}\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#MyAppExeName},0"
Root: HKCU; Subkey: "Software\Classes\{#MyAppProgID}\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" ""%1"""

; Make HSLViewer discoverable through Open With and the Windows Default Apps UI.
Root: HKCU; Subkey: "Software\Classes\.trc\OpenWithProgids"; ValueType: string; ValueName: "{#MyAppProgID}"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\Applications\{#MyAppExeName}"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "{#MyAppName}"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\Applications\{#MyAppExeName}\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\Applications\{#MyAppExeName}\SupportedTypes"; ValueType: string; ValueName: ".trc"; ValueData: ""
Root: HKCU; Subkey: "Software\HSLViewer\Capabilities"; ValueType: string; ValueName: "ApplicationName"; ValueData: "{#MyAppName}"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\HSLViewer\Capabilities"; ValueType: string; ValueName: "ApplicationDescription"; ValueData: "Local desktop viewer for Hamilton automation trace logs"
Root: HKCU; Subkey: "Software\HSLViewer\Capabilities\FileAssociations"; ValueType: string; ValueName: ".trc"; ValueData: "{#MyAppProgID}"
Root: HKCU; Subkey: "Software\RegisteredApplications"; ValueType: string; ValueName: "HSLViewer"; ValueData: "Software\HSLViewer\Capabilities"; Flags: uninsdeletevalue

; App Paths lets Windows and automation locate the per-user executable reliably.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\App Paths\{#MyAppExeName}"; ValueType: string; ValueName: ""; ValueData: "{app}\{#MyAppExeName}"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\App Paths\{#MyAppExeName}"; ValueType: string; ValueName: "Path"; ValueData: "{app}"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch HSLViewer"; Flags: nowait postinstall skipifsilent unchecked
Filename: "ms-settings:defaultapps?registeredAppUser=HSLViewer"; Description: "Open Windows settings to confirm the .trc default"; Flags: shellexec nowait postinstall skipifsilent; Tasks: defaultapps
