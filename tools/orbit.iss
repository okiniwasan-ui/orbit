; Single per-user installer. No administrator prompt or tool downloads.
#define OrbitVersion GetEnv("ORBIT_VERSION")
[Setup]
AppId=io.github.okiniwasan_ui.Orbit
AppName=Orbit
AppVersion={#OrbitVersion}
VersionInfoVersion={#OrbitVersion}.0
AppPublisher=Orbit
AppPublisherURL=https://github.com/okiniwasan-ui/orbit
DefaultDirName={localappdata}\Programs\Orbit
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=no
DisableFinishedPage=yes
OutputDir=..\dist\packages
OutputBaseFilename=Orbit-{#OrbitVersion}-Windows-x64
SetupIconFile=..\build\orbit.ico
UninstallDisplayIcon={app}\Orbit.exe
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: "desktopicon"; Description: "Create desktop shortcut"

[Files]
Source: "..\dist\Orbit\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\Orbit"; Filename: "{app}\Orbit.exe"
Name: "{userdesktop}\Orbit"; Filename: "{app}\Orbit.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Orbit.exe"; Flags: nowait skipifsilent
