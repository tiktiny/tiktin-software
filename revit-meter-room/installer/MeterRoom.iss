; מתקין תוסף "חדר מונים" לרוויט 2023–2027 – בלי הרשאות מנהל
; הבנייה: ISCC /DAppVer=1.0.0 /DSrc=<תיקיית הבנייה עם תת-תיקיות 2023..2027> MeterRoom.iss

#ifndef AppVer
  #define AppVer "1.0.0"
#endif
#ifndef Src
  #define Src "..\out"
#endif

[Setup]
AppId={{7D2C5E8A-3B41-4F6C-9E27-1A5B8C3D4E61}
AppName=חדר מונים לרוויט – טיקטין
AppVersion={#AppVer}
AppPublisher=טיקטין תכנון חשמל
DefaultDirName={userappdata}\Tiktin\MeterRoom
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputBaseFilename=TiktinMeterRoomSetup
OutputDir=..\out
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayName=חדר מונים לרוויט – טיקטין
CloseApplications=no

[Languages]
Name: "he"; MessagesFile: "compiler:Languages\Hebrew.isl"

[Messages]
he.WelcomeLabel2=התוסף "העמדת ארונות חדר מונים" יותקן בכל גרסאות רוויט שבמחשב (2023 עד 2027).%n%nיש לסגור את רוויט לפני ההתקנה. אחרי הפתיחה הבאה הכפתור יופיע בלשונית "טיקטין".

[Files]
Source: "{#Src}\2023\Tiktin.MeterRoom.dll"; DestDir: "{userappdata}\Autodesk\Revit\Addins\2023\TiktinMeterRoom"; Flags: ignoreversion; Check: HasRevit('2023')
Source: "{#Src}\2024\Tiktin.MeterRoom.dll"; DestDir: "{userappdata}\Autodesk\Revit\Addins\2024\TiktinMeterRoom"; Flags: ignoreversion; Check: HasRevit('2024')
Source: "{#Src}\2025\Tiktin.MeterRoom.dll"; DestDir: "{userappdata}\Autodesk\Revit\Addins\2025\TiktinMeterRoom"; Flags: ignoreversion; Check: HasRevit('2025')
Source: "{#Src}\2026\Tiktin.MeterRoom.dll"; DestDir: "{userappdata}\Autodesk\Revit\Addins\2026\TiktinMeterRoom"; Flags: ignoreversion; Check: HasRevit('2026')
Source: "{#Src}\2027\Tiktin.MeterRoom.dll"; DestDir: "{userappdata}\Autodesk\Revit\Addins\2027\TiktinMeterRoom"; Flags: ignoreversion; Check: HasRevit('2027')

[UninstallDelete]
Type: files; Name: "{userappdata}\Autodesk\Revit\Addins\2023\TiktinMeterRoom.addin"
Type: files; Name: "{userappdata}\Autodesk\Revit\Addins\2024\TiktinMeterRoom.addin"
Type: files; Name: "{userappdata}\Autodesk\Revit\Addins\2025\TiktinMeterRoom.addin"
Type: files; Name: "{userappdata}\Autodesk\Revit\Addins\2026\TiktinMeterRoom.addin"
Type: files; Name: "{userappdata}\Autodesk\Revit\Addins\2027\TiktinMeterRoom.addin"

[Code]
function HasRevit(V: String): Boolean;
begin
  Result := DirExists(ExpandConstant('{commonpf64}\Autodesk\Revit ' + V));
end;

function AnyRevit(): Boolean;
begin
  Result := HasRevit('2023') or HasRevit('2024') or HasRevit('2025') or HasRevit('2026') or HasRevit('2027');
end;

function InitializeSetup(): Boolean;
begin
  Result := True;
  if not AnyRevit() then
  begin
    MsgBox('לא נמצאה במחשב התקנה של רוויט 2023 עד 2027.', mbInformation, MB_OK);
    Result := False;
  end;
end;

procedure WriteManifest(V: String);
var
  Dir, Xml: String;
begin
  if not HasRevit(V) then exit;
  Dir := ExpandConstant('{userappdata}\Autodesk\Revit\Addins\') + V;
  Xml := '<?xml version="1.0" encoding="utf-8"?>' + #13#10 +
    '<RevitAddIns>' + #13#10 +
    '  <AddIn Type="Application">' + #13#10 +
    '    <Name>Tiktin Meter Room</Name>' + #13#10 +
    '    <Assembly>' + Dir + '\TiktinMeterRoom\Tiktin.MeterRoom.dll</Assembly>' + #13#10 +
    '    <AddInId>7D2C5E8A-3B41-4F6C-9E27-1A5B8C3D4E61</AddInId>' + #13#10 +
    '    <FullClassName>Tiktin.MeterRoom.App</FullClassName>' + #13#10 +
    '    <VendorId>TIKTIN</VendorId>' + #13#10 +
    '    <VendorDescription>Tiktin electrical planning</VendorDescription>' + #13#10 +
    '  </AddIn>' + #13#10 +
    '</RevitAddIns>' + #13#10;
  SaveStringToFile(Dir + '\TiktinMeterRoom.addin', Xml, False);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    WriteManifest('2023'); WriteManifest('2024'); WriteManifest('2025'); WriteManifest('2026'); WriteManifest('2027');
  end;
end;
