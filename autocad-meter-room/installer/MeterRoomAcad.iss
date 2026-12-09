; מתקין תוסף "חדר מונים" לאוטוקד 2021–2027 – בלי הרשאות מנהל
; התוסף נכנס כחבילת טעינה אוטומטית של אוטוקד (‎.bundle) בתיקיית ApplicationPlugins של המשתמש:
;   R24 (אוטוקד 2021–2024, ‎.NET Framework)  ·  R25 (2025–2026, ‎.NET 8)  ·  R26 (2027, ‎.NET 10)
; הבנייה: ISCC /DAppVer=1.0.0 /DSrc=<תיקיית הבנייה עם תת-תיקיות R24, R25, R26> MeterRoomAcad.iss

#ifndef AppVer
  #define AppVer "1.0.0"
#endif
#ifndef Src
  #define Src "..\out"
#endif
#define Bundle "{userappdata}\Autodesk\ApplicationPlugins\TiktinMeterRoom.bundle"

[Setup]
AppId={{4B9E2C71-6A3D-4E58-B1F2-8C7D3A5E9F14}
AppName=חדר מונים לאוטוקד – טיקטין
AppVersion={#AppVer}
AppPublisher=טיקטין תכנון חשמל
DefaultDirName={userappdata}\Tiktin\MeterRoomAcad
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputBaseFilename=TiktinMeterRoomAcadSetup
OutputDir=..\out
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayName=חדר מונים לאוטוקד – טיקטין
CloseApplications=no

[Languages]
Name: "he"; MessagesFile: "compiler:Languages\Hebrew.isl"

[Messages]
he.WelcomeLabel2=התוסף "העמדת ארונות חדר מונים" יותקן בכל גרסאות אוטוקד שבמחשב (2021 עד 2027, כולל AutoCAD MEP ו-Architecture; לא ב-AutoCAD LT).%n%nיש לסגור את אוטוקד לפני ההתקנה. אחרי הפתיחה הבאה הכפתור יופיע בלשונית "טיקטין", והפקודה היא TKMETERROOM.

[Files]
Source: "{#Src}\R24\Tiktin.MeterRoom.Acad.dll"; DestDir: "{#Bundle}\Contents\R24"; Flags: ignoreversion
Source: "{#Src}\R25\Tiktin.MeterRoom.Acad.dll"; DestDir: "{#Bundle}\Contents\R25"; Flags: ignoreversion
Source: "{#Src}\R26\Tiktin.MeterRoom.Acad.dll"; DestDir: "{#Bundle}\Contents\R26"; Flags: ignoreversion

[UninstallDelete]
Type: filesandordirs; Name: "{#Bundle}"

[Code]
function HasSeries(S: String): Boolean;
begin
  Result := RegKeyExists(HKLM64, 'SOFTWARE\Autodesk\AutoCAD\' + S);
end;

function AnyAcad(): Boolean;
begin
  Result := HasSeries('R24.0') or HasSeries('R24.1') or HasSeries('R24.2') or HasSeries('R24.3') or
            HasSeries('R25.0') or HasSeries('R25.1') or HasSeries('R26.0') or HasSeries('R26.1');
end;

function InitializeSetup(): Boolean;
begin
  Result := True;
  if not AnyAcad() then
  begin
    MsgBox('לא נמצאה במחשב התקנה של אוטוקד 2021 עד 2027 (AutoCAD LT לא תומך בתוספים כאלה).', mbInformation, MB_OK);
    Result := False;
  end;
end;

function Comp(Series, SMin, SMax: String): String;
begin
  Result :=
    '  <Components Description="' + Series + '">' + #13#10 +
    '    <RuntimeRequirements OS="Win64" Platform="AutoCAD*" SeriesMin="' + SMin + '" SeriesMax="' + SMax + '" />' + #13#10 +
    '    <ComponentEntry AppName="TiktinMeterRoom" Version="{#AppVer}" ModuleName="./Contents/' + Series + '/Tiktin.MeterRoom.Acad.dll" AppDescription="Tiktin meter room layout" LoadOnAutoCADStartup="True">' + #13#10 +
    '      <Commands GroupName="TIKTIN"><Command Global="TKMETERROOM" Local="TKMETERROOM" /></Commands>' + #13#10 +
    '    </ComponentEntry>' + #13#10 +
    '  </Components>' + #13#10;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Xml: String;
begin
  if CurStep = ssPostInstall then
  begin
    Xml := '<?xml version="1.0" encoding="utf-8"?>' + #13#10 +
      '<ApplicationPackage SchemaVersion="1.0" AutodeskProduct="AutoCAD" ProductType="Application" Name="Tiktin Meter Room" AppVersion="{#AppVer}"' +
      ' Description="Tiktin meter room layout" Author="Tiktin" ProductCode="{6E1A8F30-2C9B-4D57-A3E6-7B1F0C9D2E85}" UpgradeCode="{9C3D5B14-8E2A-4F71-B6D0-3A5E7C1F9B42}">' + #13#10 +
      '  <CompanyDetails Name="Tiktin" />' + #13#10 +
      Comp('R24', 'R24.0', 'R24.3') + Comp('R25', 'R25.0', 'R25.1') + Comp('R26', 'R26.0', 'R26.9') +
      '</ApplicationPackage>' + #13#10;
    SaveStringToFile(ExpandConstant('{#Bundle}\PackageContents.xml'), Xml, False);
  end;
end;
