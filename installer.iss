[Setup]
AppId=VisualXcodeStudio
AppName=Visual Xcode Studio
AppVersion=1.0-rc2
DefaultDirName={localappdata}\Programs\VisualXcodeStudio
DefaultGroupName=Visual Xcode Studio
PrivilegesRequired=lowest
OutputDir=dist\installer
OutputBaseFilename=VisualXcodeStudio-Setup
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\VisualXcodeStudio.exe
SetupIconFile=app.ico
CloseApplications=yes
RestartApplications=no
DisableProgramGroupPage=yes
[Files]
Source: "dist\VisualXcodeStudio\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked
[Icons]
Name: "{group}\Visual Xcode Studio"; Filename: "{app}\VisualXcodeStudio.exe"
Name: "{userdesktop}\Visual Xcode Studio"; Filename: "{app}\VisualXcodeStudio.exe"; Tasks: desktopicon
[Run]
Filename: "{app}\VisualXcodeStudio.exe"; Description: "Launch Visual Xcode Studio"; Flags: nowait postinstall skipifsilent
; Intentionally no UninstallDelete for user projects or settings.
