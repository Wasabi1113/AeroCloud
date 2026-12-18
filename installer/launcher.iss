; Builds Aero-Cloud-Setup.exe with Inno Setup (free).
; Run:  ISCC.exe /DAppVersion=1.0.0 installer\launcher.iss

#define AppName "Aero Cloud"
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{7F1D5350-5E87-4679-B2F8-253DA6D4EB52}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Osprey Racing
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName=Osprey Racing
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=Aero-Cloud-Setup
SetupIconFile=..\osprey_launcher\web\favicon.ico
UninstallDisplayIcon={app}\osprey_launcher\web\favicon.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[InstallDelete]
Type: filesandordirs; Name: "{app}\osprey_launcher"
; Shortcuts from when this was called Osprey Launcher.
Type: files; Name: "{autoprograms}\Osprey Launcher.lnk"
Type: files; Name: "{autodesktop}\Osprey Launcher.lnk"

[Files]
Source: "..\python\*"; DestDir: "{app}\python"; Excludes: "__pycache__,*.sldprt,*.sldasm,*.step,*.stp,*.stl,*.iges,*.igs,*.obj,*.x_t,car.json,car.step"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\osprey_launcher\*"; DestDir: "{app}\osprey_launcher"; Excludes: "__pycache__,*.sldprt,*.sldasm,*.step,*.stp,*.stl,*.iges,*.igs,*.obj,*.x_t,car.json,car.step"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\run_launcher.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\catalog.json"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion

[UninstallDelete]
; Removing the launcher also removes everything it saved or downloaded.
Type: filesandordirs; Name: "{app}"
Type: filesandordirs; Name: "{localappdata}\AeroCloud"
Type: filesandordirs; Name: "{localappdata}\OspreyLauncher"

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\run_launcher.py"""; WorkingDir: "{app}"; IconFilename: "{app}\osprey_launcher\web\favicon.ico"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\run_launcher.py"""; WorkingDir: "{app}"; IconFilename: "{app}\osprey_launcher\web\favicon.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\run_launcher.py"""; WorkingDir: "{app}"; Description: "Open {#AppName}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\run_launcher.py"""; WorkingDir: "{app}"; Flags: nowait; Check: WizardSilent
