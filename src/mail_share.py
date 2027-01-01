# שיתוף במייל דרך אאוטלוק (הגרסה הקלאסית של Microsoft 365 בחלונות).
# כל העבודה מול אאוטלוק רצה בתהליך PowerShell נפרד (QProcess) – התוכנה לא נתקעת ולא קופצים חלונות שגיאה.
# אאוטלוק פותח קובץ מצורף מתוך תיקייה זמנית קבועה (OutlookSecureTempFolder). קובץ שנפתח משם –
# מחפשים את המייל שממנו הגיע, כדי שאפשר יהיה לענות לשולח עם הקובץ המעודכן.
import os
import tempfile
import uuid

from PySide6.QtCore import QProcess, QObject

import brand

_PS = r'''param([string]$mode, [string]$file, [string]$name, [string]$id, [string]$subject)
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$ErrorActionPreference = 'Stop'
function Norm([string]$n) { ([IO.Path]::GetFileNameWithoutExtension($n) -replace '\s*\(\d+\)$', '').Trim().ToLower() }
function Has($it, [string]$want) {
  try { $a = $it.Attachments; for ($k = 1; $k -le $a.Count; $k++) { if ((Norm $a.Item($k).FileName) -eq $want) { return $true } } } catch {}
  return $false
}
# פותח את חלון המייל ומביא אותו לחזית, כדי שאפשר יהיה להמשיך לכתוב בו מיד
function Show($m) {
  $m.Display()
  try {
    $ins = $m.GetInspector
    if ($ins.WindowState -eq 1) { $ins.WindowState = 2 }
    $ins.Activate()
    try { $null = (New-Object -ComObject WScript.Shell).AppActivate($ins.Caption) } catch {}
  } catch {}
}
# משפט פתיחה בראש התשובה. הסמן נשאר אחריו; החתימה והמייל המקורי נשארים מתחת
function Intro($m, [string]$t) {
  try {
    $sel = $m.GetInspector.WordEditor.Windows.Item(1).Selection
    $null = $sel.HomeKey(6)
    $sel.InsertAfter($t)
    $sel.Collapse(0)
    return
  } catch {}
  try {
    if ($m.BodyFormat -eq 1) { $m.Body = $t + "`r`n" + $m.Body; return }
    $h = $m.HTMLBody
    $rx = New-Object Text.RegularExpressions.Regex('<body[^>]*>', 'IgnoreCase')
    $p = '<p dir="rtl" style="text-align:right">' + [Net.WebUtility]::HtmlEncode($t) + '</p>'
    if ($rx.IsMatch($h)) { $m.HTMLBody = $rx.Replace($h, { param($x) $x.Value + $p }, 1) } else { $m.HTMLBody = $p + $h }
  } catch {}
}
try {
  $o = New-Object -ComObject Outlook.Application
  if ($mode -eq 'new') {
    $m = $o.CreateItem(0); $m.Subject = $subject; $null = $m.Attachments.Add($file); Show $m; 'OK'
  } elseif ($mode -eq 'reply' -or $mode -eq 'replyall') {
    $it = $o.Session.GetItemFromID($id)
    if ($mode -eq 'replyall') { $r = $it.ReplyAll() } else { $r = $it.Reply() }
    $null = $r.Attachments.Add($file); Show $r
    Intro $r 'להלן תגובתי ע"ג השרטוט למייל שנשלח.'
    'OK'
  } elseif ($mode -eq 'find') {
    $want = Norm $name
    $c = @()
    try { $c += $o.ActiveInspector().CurrentItem } catch {}
    try { $s = $o.ActiveExplorer().Selection; for ($k = 1; $k -le $s.Count; $k++) { $c += $s.Item($k) } } catch {}
    try { for ($k = 1; $k -le $o.Inspectors.Count; $k++) { $c += $o.Inspectors.Item($k).CurrentItem } } catch {}
    $hit = $null
    foreach ($x in $c) { if ($x -and (Has $x $want)) { $hit = $x; break } }
    if (-not $hit) {
      foreach ($fid in 6, 5) {
        try {
          $items = $o.Session.GetDefaultFolder($fid).Items.Restrict('@SQL="urn:schemas:httpmail:hasattachment" = 1')
          $items.Sort('[ReceivedTime]', $true)
          $n = 0
          foreach ($x in $items) { $n++; if ($n -gt 300) { break }; if (Has $x $want) { $hit = $x; break } }
        } catch {}
        if ($hit) { break }
      }
    }
    if ($hit) { "OK`t" + $hit.EntryID + "`t" + $hit.SenderName + "`t" + $hit.Subject } else { 'NONE' }
  }
} catch { "ERR`t" + $_.Exception.Message }
'''

_script_path = None
_running = []          # שומרים הפניה לתהליכים שרצים, שלא ייאספו באמצע


def _script():
    global _script_path
    if _script_path and os.path.exists(_script_path):
        return _script_path
    d = os.path.join(tempfile.gettempdir(), brand.TMP + "-mail")
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, "outlook.ps1")
    with open(p, "w", encoding="utf-8-sig") as f:
        f.write(_PS)
    _script_path = p
    return p


def outlook_temp_dir():
    """התיקייה שאליה אאוטלוק הקלאסי שומר קבצים מצורפים שנפתחים ממייל."""
    try:
        import winreg
        for ver in ("16.0", "15.0"):
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                    rf"Software\Microsoft\Office\{ver}\Outlook\Security") as k:
                    v, _ = winreg.QueryValueEx(k, "OutlookSecureTempFolder")
                    if v:
                        return os.path.normcase(os.path.abspath(v))
            except OSError:
                pass
    except Exception:
        pass
    return None


def _under(path, folder):
    if not path or not folder:
        return False
    p = os.path.normcase(os.path.abspath(path))
    folder = os.path.normcase(os.path.abspath(folder)).rstrip("\\/") + os.sep
    return p.startswith(folder)


def from_outlook(path):
    """האם הקובץ נפתח מתוך מייל באאוטלוק."""
    d = outlook_temp_dir()
    if d and _under(path, d):
        return True
    # גיבוי: תיקיית ברירת המחדל של אאוטלוק גם בלי הרישום
    return "\\content.outlook\\" in os.path.normcase(os.path.abspath(path or ""))


def in_temp(path):
    """קובץ שיושב בתיקייה זמנית (מצורף ממייל וכו') – לא מקום טוב לשמור בו."""
    return from_outlook(path) or _under(path, tempfile.gettempdir())


def mail_copy_path(name):
    """מקום לעותק שיצורף למייל – בשם הקובץ המקורי, בתיקייה זמנית חדשה."""
    d = os.path.join(tempfile.gettempdir(), brand.TMP + "-mail", uuid.uuid4().hex[:10])
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, name)


def _run(args, done):
    """מריץ את סקריפט האאוטלוק ברקע. done(status, fields) נקרא בסיום: OK / NONE / ERR."""
    p = QProcess()
    _running.append(p)

    def fin(*_):
        try:
            out = bytes(p.readAllStandardOutput()).decode("utf-8", "replace").strip().splitlines()
            line = out[-1] if out else "ERR\tאין תשובה מאאוטלוק"
        except Exception:
            line = "ERR\t"
        parts = line.split("\t")
        try:
            done(parts[0], parts[1:])
        except Exception:
            pass
        finally:
            if p in _running:
                _running.remove(p)
            p.deleteLater()

    def fail(err):
        if err == QProcess.FailedToStart:
            fin()

    p.finished.connect(fin)
    p.errorOccurred.connect(fail)
    try:        # התוכנה בחזית עכשיו: מרשים לחלון המייל של אאוטלוק לעלות לחזית במקומה
        import ctypes
        ctypes.windll.user32.AllowSetForegroundWindow(-1)
    except Exception:
        pass
    p.start("powershell.exe", ["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                               "-WindowStyle", "Hidden", "-File", _script()] + args)
    return p


def find_source(path, done):
    """מחפש באאוטלוק את המייל שהקובץ צורף אליו. done(entry_id, sender, subject) או done(None, ...)."""
    def cb(st, f):
        if st == "OK" and len(f) >= 3:
            done(f[0], f[1], f[2])
        else:
            done(None, "", "")
    return _run(["-mode", "find", "-name", os.path.basename(path)], cb)


def new_mail(file, subject, done):
    return _run(["-mode", "new", "-file", file, "-subject", subject],
                lambda st, f: done(st == "OK", f[0] if f else ""))


def reply(entry_id, file, all_, done):
    return _run(["-mode", "replyall" if all_ else "reply", "-file", file, "-id", entry_id],
                lambda st, f: done(st == "OK", f[0] if f else ""))
