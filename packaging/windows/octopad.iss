; Per-user installer: no administrator rights, so in-app updates need no UAC.
; Build: ISCC.exe /DMyVersion=<version> packaging\windows\octopad.iss

#ifndef MyVersion
  #error Pass /DMyVersion=<version>
#endif

[Setup]
AppId={{E93CE4FD-F696-4F3E-BDE7-486D2AC57427}
AppName=OctoPad
AppVersion={#MyVersion}
AppPublisher=SamVivan and the OctoPad contributors
AppPublisherURL=https://github.com/SamVivan1/octopad
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\OctoPad
DisableProgramGroupPage=yes
DisableDirPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no
SetupIconFile=..\..\windows-app\octopad.ico
UninstallDisplayIcon={app}\OctoPad.exe
Compression=lzma2
SolidCompression=yes
OutputDir=Output
OutputBaseFilename=OctoPad-Setup-{#MyVersion}

[Files]
Source: "..\..\windows-app\dist\OctoPad.exe"; DestDir: "{app}"; Flags: ignoreversion

[Tasks]
Name: "autostart"; Description: "Start OctoPad in the tray when I sign in"

[Icons]
Name: "{userprograms}\OctoPad"; Filename: "{app}\OctoPad.exe"

[Registry]
Root: HKCU; Subkey: "Software\OctoPad"; ValueType: string; ValueName: "InstallDir"; ValueData: "{app}"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "OctoPad"; ValueData: """{app}\OctoPad.exe"" --hidden"; Tasks: autostart; Flags: uninsdeletevalue

[Run]
; No skipifsilent: this is what restarts the app after an in-app update.
Filename: "{app}\OctoPad.exe"; Flags: nowait
