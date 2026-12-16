; מתקין "MCP כללי לרוויט" – תוסף חיצוני בקוד פתוח של LuDattilo (רישיון MIT), רוויט 2023 עד 2026, בלי הרשאות מנהל.
; ההתקנה נפתחת רק עם קוד חד-פעמי שנשלח ליובל. הקוד נוצר ונבדק בשרת אימות ההתקנות של המשרד.
; הבנייה: prepare.ps1 ואז ISCC /DAppVer=2.2.1 installer\setup.iss
; לבדיקה מקומית בלבד: /DTestRoot=<תיקייה> /DApiUrl=<שרת בדיקה>
#ifndef AppVer
  #define AppVer "0.0.0"
#endif
#define AppTitle "MCP כללי לרוויט (LuDattilo)"
#define Owner "yuval@tiktin.com"
#ifndef ApiUrl
  #define ApiUrl "https://script.google.com/macros/s/AKfycbyfo3KoBE3N4ZTINOdi4YUFvwMn6V_cF206ZapzEz-01KOaXF2zQYr2eZpsho36aMn3eQ/exec"
#endif
#ifdef TestRoot
  #define Addins TestRoot + "\Addins"
  #define ClaudeArg ' -ClaudeDir ""' + TestRoot + '\Claude""'
#else
  #define Addins "{userappdata}\Autodesk\Revit\Addins"
  #define ClaudeArg ""
#endif

[Setup]
AppId={{A4C1F7D9-52E8-4B36-8F0D-6E9B13C7A285}
AppName=MCP כללי לרוויט (LuDattilo)
AppVersion={#AppVer}
AppPublisher=LuDattilo – תוסף חיצוני, הופץ על ידי טיקטין תכנון חשמל
#ifdef TestRoot
DefaultDirName={#TestRoot}\app
Uninstallable=no
#else
DefaultDirName={localappdata}\Tiktin\RevitMcpExternal
#endif
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableWelcomePage=no
PrivilegesRequired=lowest
OutputDir=..\out
OutputBaseFilename=TiktinRevitMcpExternalSetup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayName=MCP כללי לרוויט (LuDattilo)
CloseApplications=no

[Languages]
Name: "he"; MessagesFile: "compiler:Languages\Hebrew.isl"

[Messages]
he.WelcomeLabel2=תוסף חיצוני בקוד פתוח של המפתח LuDattilo, שמחבר את Claude לרוויט 2023 עד 2026. התוסף אינו של טיקטין.%n%nההתקנה דורשת אישור של יובל: קוד חד-פעמי נשלח אליו, ומקבלים אותו ממנו.%n%nחשוב: התוסף מאפשר ל-Claude להריץ קוד ברוויט בלי לבקש אישור. מדליקים אותו רק בזמן עבודה ומכבים מיד אחריה.%n%nיש לסגור את רוויט ואת Claude לפני ההתקנה.
he.FinishedLabel=ההתקנה הסתיימה.%n%n1. פותחים את רוויט. אם מופיעה שאלה על טעינת התוסף – Always Load.%n2. בלשונית Add-Ins לוחצים על Revit MCP Switch כדי להדליק.%n3. סוגרים לגמרי את Claude (גם מהמגש ליד השעון) ופותחים מחדש.%n%nבסיום העבודה לוחצים שוב על Revit MCP Switch כדי לכבות.
he.FinishedLabelNoIcons=ההתקנה הסתיימה.%n%n1. פותחים את רוויט. אם מופיעה שאלה על טעינת התוסף – Always Load.%n2. בלשונית Add-Ins לוחצים על Revit MCP Switch כדי להדליק.%n3. סוגרים לגמרי את Claude (גם מהמגש ליד השעון) ופותחים מחדש.%n%nבסיום העבודה לוחצים שוב על Revit MCP Switch כדי לכבות.

[Files]
Source: "claude.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "LICENSE.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\out\pkg\2023\*"; DestDir: "{#Addins}\2023"; Flags: ignoreversion recursesubdirs createallsubdirs; Check: HasRevit('2023')
Source: "..\out\pkg\server\*"; DestDir: "{#Addins}\2023\revit_mcp_plugin\Commands\RevitMCPCommandSet\server"; Flags: ignoreversion recursesubdirs createallsubdirs; Check: HasRevit('2023')
Source: "..\out\pkg\2024\*"; DestDir: "{#Addins}\2024"; Flags: ignoreversion recursesubdirs createallsubdirs; Check: HasRevit('2024')
Source: "..\out\pkg\server\*"; DestDir: "{#Addins}\2024\revit_mcp_plugin\Commands\RevitMCPCommandSet\server"; Flags: ignoreversion recursesubdirs createallsubdirs; Check: HasRevit('2024')
Source: "..\out\pkg\2025\*"; DestDir: "{#Addins}\2025"; Flags: ignoreversion recursesubdirs createallsubdirs; Check: HasRevit('2025')
Source: "..\out\pkg\server\*"; DestDir: "{#Addins}\2025\revit_mcp_plugin\Commands\RevitMCPCommandSet\server"; Flags: ignoreversion recursesubdirs createallsubdirs; Check: HasRevit('2025')
Source: "..\out\pkg\2026\*"; DestDir: "{#Addins}\2026"; Flags: ignoreversion recursesubdirs createallsubdirs; Check: HasRevit('2026')
Source: "..\out\pkg\server\*"; DestDir: "{#Addins}\2026\revit_mcp_plugin\Commands\RevitMCPCommandSet\server"; Flags: ignoreversion recursesubdirs createallsubdirs; Check: HasRevit('2026')

[Run]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\claude.ps1"" -Node ""{code:ServerDir}\runtime\node.exe"" -Index ""{code:ServerDir}\build\index.js""{#ClaudeArg}"; Flags: runhidden waituntilterminated; StatusMsg: "רושם את החיבור ב-Claude..."

#ifndef TestRoot
[UninstallRun]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\claude.ps1"" -Remove"; Flags: runhidden waituntilterminated; RunOnceId: "RevitMcpExternalRemove"
#endif

[Code]
var
  EmailPage, CodePage: TInputQueryWizardPage;
  Requester, InstallToken: String;

function Hex2(N: Integer): String;
begin
  Result := '%' + Format('%.2x', [N]);
end;

{ קידוד לכתובת: אותיות לועזיות כמו שהן, כל השאר (כולל עברית) ב-UTF-8 }
function UrlEncode(const S: String): String;
var
  I, N: Integer;
  C: Char;
begin
  Result := '';
  for I := 1 to Length(S) do
  begin
    C := S[I];
    if ((C >= 'a') and (C <= 'z')) or ((C >= 'A') and (C <= 'Z')) or ((C >= '0') and (C <= '9')) or (C = '-') or (C = '_') or (C = '.') or (C = '@') then
      Result := Result + C
    else
    begin
      N := Ord(C);
      if N < 128 then
        Result := Result + Hex2(N)
      else if N < 2048 then
        Result := Result + Hex2($C0 or (N shr 6)) + Hex2($80 or (N and $3F))
      else
        Result := Result + Hex2($E0 or (N shr 12)) + Hex2($80 or ((N shr 6) and $3F)) + Hex2($80 or (N and $3F));
    end;
  end;
end;

function HttpGet(const Url: String; var Resp: String): Boolean;
var
  W: Variant;
begin
  Result := False;
  Resp := '';
  try
    W := CreateOleObject('WinHttp.WinHttpRequest.5.1');
    W.Open('GET', Url, False);
    W.SetTimeouts(15000, 15000, 30000, 30000);
    W.Send('');
    Resp := W.ResponseText;
    Result := (W.Status = 200);
  except
    Resp := '';
    Result := False;
  end;
end;

function JsonOk(const Resp: String): Boolean;
begin
  Result := Pos('"ok":true', Resp) > 0;
end;

function JsonStr(const Resp, Key: String): String;
var
  P, Q: Integer;
  S: String;
begin
  Result := '';
  P := Pos('"' + Key + '":"', Resp);
  if P = 0 then exit;
  S := Copy(Resp, P + Length(Key) + 4, MaxInt);
  Q := Pos('"', S);
  if Q > 0 then Result := Copy(S, 1, Q - 1);
end;

function IsTiktinEmail(const S: String): Boolean;
var
  L: String;
begin
  L := Lowercase(Trim(S));
  Result := (Length(L) > 11) and (Copy(L, Length(L) - 10, 11) = '@tiktin.com') and (Pos(' ', L) = 0) and (Pos('@', L) = Length(L) - 10);
end;


function ErrText(const Resp: String): String;
var
  E: String;
begin
  E := JsonStr(Resp, 'error');
  if E = 'limit' then Result := 'נשלחו יותר מדי בקשות בשעה האחרונה. נסו שוב מאוחר יותר.'
  else if E = 'expired' then Result := 'תוקף הקוד פג. חוזרים מסך אחד אחורה ושולחים בקשה חדשה.'
  else if E = 'tries' then Result := 'הוקלד קוד שגוי יותר מדי פעמים. חוזרים מסך אחד אחורה ושולחים בקשה חדשה.'
  else if E = 'code' then Result := 'הקוד שגוי. בודקים עם יובל ומקלידים שוב.'
  else Result := 'אין חיבור לשרת האימות. בודקים חיבור לאינטרנט ומנסים שוב.';
end;

function HasRevit(V: String): Boolean;
begin
#ifdef TestRoot
  Result := (V = '2025') or (V = '2026');
#else
  Result := DirExists(ExpandConstant('{commonpf64}\Autodesk\Revit ' + V));
#endif
end;

{ השרת של הגרסה החדשה ביותר שהותקנה – הוא שנרשם ב-Claude }
function ServerDir(Param: String): String;
var
  Y: Integer;
begin
  Result := '';
  for Y := 2023 to 2026 do
    if HasRevit(IntToStr(Y)) then
      Result := ExpandConstant('{#Addins}\') + IntToStr(Y) + '\revit_mcp_plugin\Commands\RevitMCPCommandSet\server';
end;

function RevitVersions(): String;
var
  Y: Integer;
begin
  Result := '';
  for Y := 2023 to 2026 do
    if HasRevit(IntToStr(Y)) then
    begin
      if Result <> '' then Result := Result + ',';
      Result := Result + IntToStr(Y);
    end;
end;

function RevitRunning(): Boolean;
var
  L, W: Variant;
begin
  Result := False;
  try
    L := CreateOleObject('WbemScripting.SWbemLocator');
    W := L.ConnectServer('.', 'root\CIMV2');
    Result := W.ExecQuery('SELECT ProcessId FROM Win32_Process WHERE Name="Revit.exe"').Count > 0;
  except
  end;
end;

function InitializeSetup(): Boolean;
begin
  // התקנה שקטה מדלגת על מסך הקוד – לא מאפשרים אותה
  Result := not WizardSilent;
  if Result and (RevitVersions() = '') then
  begin
    MsgBox('לא נמצאה במחשב התקנה של רוויט 2023 עד 2026. התוסף הזה לא תומך ברוויט 2027.', mbInformation, MB_OK);
    Result := False;
  end;
end;

procedure InitializeWizard();
var
  Saved: String;
begin
  EmailPage := CreateInputQueryPage(wpWelcome, 'בקשת אישור', 'מי מבקש להתקין?',
    'מקלידים מייל של טיקטין. לחיצה על "הבא" שולחת ליובל בקשה עם קוד. הקוד לא נשלח אליך.');
  EmailPage.Add('המייל שלך:', False);
  if RegQueryStringValue(HKCU, 'Software\Tiktin\Install', 'Email', Saved) then
    EmailPage.Values[0] := Saved;
  CodePage := CreateInputQueryPage(EmailPage.ID, 'קוד אישור מיובל', 'הקוד נמצא אצל יובל',
    'הבקשה נשלחה ליובל. מבקשים ממנו את הקוד בן 6 הספרות, מקלידים אותו כאן ולוחצים "הבא". אם תוקף הקוד פג – חוזרים אחורה ושולחים בקשה חדשה.');
  CodePage.Add('קוד:', False);
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Resp, Email: String;
begin
  Result := True;
  if CurPageID = EmailPage.ID then
  begin
    Email := Lowercase(Trim(EmailPage.Values[0]));
    if not IsTiktinEmail(Email) then
    begin
      MsgBox('ההתקנה מותרת רק עם מייל של טיקטין, למשל israel@tiktin.com', mbError, MB_OK);
      Result := False;
      exit;
    end;
    WizardForm.NextButton.Enabled := False;
    try
      InstallToken := '';
      CodePage.Values[0] := '';
      Requester := Email;
      if not (HttpGet('{#ApiUrl}?a=send&email={#Owner}&app=' + UrlEncode('{#AppTitle} – מבקש: ' + Email + ', מחשב ' + GetComputerNameString), Resp) and JsonOk(Resp)) then
      begin
        MsgBox(ErrText(Resp), mbError, MB_OK);
        Result := False;
      end;
    finally
      WizardForm.NextButton.Enabled := True;
    end;
  end
  else if CurPageID = CodePage.ID then
  begin
    WizardForm.NextButton.Enabled := False;
    try
      if HttpGet('{#ApiUrl}?a=verify&email={#Owner}&code=' + UrlEncode(Trim(CodePage.Values[0])), Resp) and JsonOk(Resp) then
        InstallToken := JsonStr(Resp, 'token')
      else
        MsgBox(ErrText(Resp), mbError, MB_OK);
      Result := InstallToken <> '';
    finally
      WizardForm.NextButton.Enabled := True;
    end;
  end;
end;

{ מחסום אחרון: בלי אישור מהשרת שום קובץ לא מותקן }
function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if InstallToken = '' then
    Result := 'ההתקנה לא אושרה. נדרש קוד מיובל.'
#ifndef TestRoot
  else if RevitRunning() then
    Result := 'רוויט פתוח. שומרים את העבודה, סוגרים את כל חלונות רוויט, חוזרים אחורה ולוחצים שוב "התקן".'
#endif
  ;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Resp: String;
begin
  if (CurStep = ssPostInstall) and (InstallToken <> '') then
    HttpGet('{#ApiUrl}?a=installed&token=' + UrlEncode(InstallToken) + '&app=' + UrlEncode('{#AppTitle} – מותקן אצל: ' + Requester) +
      '&ver=' + UrlEncode('{#AppVer}') + '&pc=' + UrlEncode(GetComputerNameString) + '&user=' + UrlEncode(GetUserNameString) +
      '&revit=' + UrlEncode(RevitVersions()), Resp);
end;
