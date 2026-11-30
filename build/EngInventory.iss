#ifndef AppVersion
  #error Pass AppVersion from pyproject.toml or run build-windows.ps1
#endif

[Setup]
AppId={{ADB894AB-DA13-4109-BDC2-8AAC82611BD3}
AppName=EngInventory
AppVersion={#AppVersion}
AppVerName=EngInventory {#AppVersion}
DefaultDirName={autopf}\EngInventory
DefaultGroupName=EngInventory
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
DisableProgramGroupPage=yes
OutputDir=..\dist\installer
OutputBaseFilename=EngInventory_Setup_{#AppVersion}
UninstallDisplayIcon={app}\EngInventory.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Files]
Source: "..\dist\EngInventory\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\EngInventory"; Filename: "{app}\EngInventory.exe"; WorkingDir: "{app}"

[Run]
Filename: "{app}\EngInventory.exe"; Description: "Launch EngInventory"; WorkingDir: "{app}"; Flags: nowait postinstall skipifsilent runasoriginaluser
