; Inno Setup 6 script. Built by build_release.py
#ifndef AppVerison
    #define AppVerison "0.0.2"
#endif

[Setup]
AppId={B6F1D0A2-5C73-4E0B-9B1A-6F3E2D8C4A71}
AppName=Wavvy
AppVerison={#AppVerison}
AppPublisher=rnaleya
; Per-user install: no admin prompt, works on any Windows 10 & 11 PC.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DefaultDirName={autopf}\Wavvy
DefaultGroupName=Wavvy
DisableProgramGroupPage=yes
DisableDirPage=no
OutputDir=installer_output
OutputBaseFilename=Wavvy-Setup-{#AppVersion}
SetupIconFile=assets\icon.ico
UninstallDisplayIcon={app}\Wavvy.exe
Compression=lzma2
SolidCompression=yes
ArchitectureAllowed=x64compatible
ArchitectureInstallIn64BitMode=x64compatible
WizardStyle=modern
; Shown and must be accepted before install.
LicenseFile=TERMS.txt

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: recursesubdirs ignoreversion createallsubdirs
Name: "autostart"; Description: "Start Wavvy when Windows starts "; Flags: unchecked

[Files]
Source: "dist\Wavvy\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion createallsubdirs

[Icons]
Name: "{group}\Wavvy"; Filename: "{app}\Wavvy.exe"
Name: "{autodesktop}\Wavvy"; Filename: "{app}\Wavvy.exe", Tasks: desktopicon

[Registry]
Root: HKCU; SubKey; "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Wavvy"; ValueData: """{app}\Wavvy.exe"" --tray"; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\Wavvy.exe"; Description: "Start Wavvy"; Flags: nowait postinstall skipifsilent

[Code]
// THe user is asked if he also wants the calibration settings be removed
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
    if CurUninstallStep = usPostUninstall then
        if MsgBox('Also delete your Wavvy settings and calibration?', mbConfirmation, MB_YESNO) = IDYES then
            Deltree(ExpandConstant('{userappdata}\Wavvy'), True, True, True);
end;