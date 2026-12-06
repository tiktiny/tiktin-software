# רישום משתמשים: בהפעלה הראשונה מקלידים מייל ומקבלים אליו קוד אימות בן 6 ספרות.
# מייל עם הסיומת tiktin.com מאושר מיד; מייל אחר ממתין לאישור של משרד טיקטין.
# אחרי אישור המצב נשמר במחשב, והעלייה הבאה לא פונה לרשת בכלל (בדיקה שקטה ברקע פעם ביום).
# השירות עצמו: Google Apps Script (העתק הקוד: usage-report/Register.gs).
# האישור חתום דיגיטלית בשרת וקשור למחשב: התוכנה בודקת את החתימה עם המפתח הציבורי שלמטה, במחשב עצמו,
# בלי רשת (פחות ממילישנייה). ערך "מאושר" ברישום של חלונות לבדו כבר לא פותח את התוכנה.
import hashlib
import json
import os
import subprocess
import threading

from PySide6.QtCore import Qt, QSettings, QTimer, Signal, QObject
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QStackedWidget,
                               QWidget)

import brand

URL = "https://script.google.com/macros/s/AKfycbzZql15Vsky9qgZqZY94-08nu_BjnCYkyREQTbBiqK2JRLKBhVX0cmWlw1amIHVwlHe/exec"
_NO_WINDOW = 0x08000000


def _st():
    return QSettings(*brand.ORG)


def device_id():
    st = _st()
    vid = st.value("usage_vid")
    if not vid:
        import uuid
        vid = uuid.uuid4().hex[:8]
        st.setValue("usage_vid", vid)
    return str(vid)


# המפתח הציבורי של שירות הרישום (RSA 2048). המפתח הפרטי נמצא רק בשירות עצמו.
PUB_N = int("c470b4979b76f287527b83ac1e1c4f33ceaff4aac4390372d7905b785ba64b3d12a7810d38bbd9586971e75ea6d70872440fc05c83ac8baba653505a21d2bb296ca48612a0cce078c8bfb83ca5551421935a3db1dceae9e980b73040409ac4cd2101b924aa51f5b728e63180f8c723f42a459fb4bc54f41e403d58d390aa6733e8910f22fffd1363943def24351f439d4c3e6ad8d391ef20e7a47df980cb12138dd4c617db19ef53bdbdfaa24a85c3fbc5692a47b0da8b8c3553e5e23c97ac3c084eacc4176aec119374cfbca2c3fc5b889a3f338aa9722273e487667a7588e66428821b6cd367a96579b992fefaf7555a734217edc3305d35a3a298a15b56f5", 16)
_PAD = "0001" + "ff" * 202 + "00" + "3031300d060960864801650304020105000420"
_mid = None


def machine_id():
    """מזהה קבוע של המחשב (מזהה ההתקנה של חלונות), מגובב – כדי שאישור לא יעבור למחשב אחר."""
    global _mid
    if _mid is None:
        g = ""
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0,
                                winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
                g = str(winreg.QueryValueEx(k, "MachineGuid")[0])
        except Exception:
            pass
        _mid = hashlib.sha256(("tpdf|" + g.lower()).encode("utf-8")).hexdigest()[:32] if g else ""
    return _mid


def _sig_ok(lic, sig):
    try:
        if not lic or len(sig) != 512:
            return False
        s = int(sig, 16)
        if s >= PUB_N:
            return False
        return pow(s, 65537, PUB_N) == int(_PAD + hashlib.sha256(lic.encode("utf-8")).hexdigest(), 16)
    except Exception:
        return False


def _lic_ok(lic, sig):
    p = str(lic or "").split("|")
    return (len(p) == 5 and p[0] == "TPDF1" and p[2] == device_id() and p[3] == machine_id() != ""
            and p[4] == "approved" and _sig_ok(lic, str(sig or "")))


def _take(d):
    """שומר אישור חתום שהגיע מהשרת – רק אחרי שהחתימה נבדקה."""
    if isinstance(d, dict) and d.get("lic") and _lic_ok(d.get("lic"), d.get("sig")):
        st = _st()
        st.setValue("reg_lic", d["lic"])
        st.setValue("reg_sig", d["sig"])
    return d


def _drop():
    st = _st()
    st.remove("reg_lic")
    st.remove("reg_sig")


def approved():
    """בדיקה מקומית בלבד – בלי רשת, כדי לא לעכב את העלייה."""
    if not URL:
        return True
    st = _st()
    return _lic_ok(st.value("reg_lic", ""), st.value("reg_sig", ""))


last_error = ""        # פירוט התקלה האחרונה בחיבור – מוצג בחלון הרישום כדי שאפשר יהיה לאבחן


def _run(cmd, body, timeout):
    r = subprocess.run(cmd, input=body, capture_output=True, timeout=timeout + 8,
                       creationflags=_NO_WINDOW if os.name == "nt" else 0)
    out = r.stdout.decode("utf-8", "replace").strip().lstrip("﻿")
    try:
        d = json.loads(out)
        if isinstance(d, dict):
            return d, ""
    except Exception:
        pass
    err = r.stderr.decode("utf-8", "replace").strip().splitlines()
    return None, f"קוד {r.returncode}: " + (err[-1] if err else (out[:80] or "אין תשובה"))


def _post(payload, timeout=30):
    return _take(_post_raw(payload, timeout))


def _post_raw(payload, timeout=30):
    """שולח בקשה לשירות ומחזיר את התשובה כמילון, או None כשאין חיבור.
    שלוש דרכים, לפי הסדר: curl; curl בלי בדיקת ביטול תעודות (נכשלת ברשתות עם סינון);
    ו-PowerShell, שעובד דרך הגדרות הפרוקסי של חלונות."""
    global last_error
    if not URL:
        return None
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    root = os.environ.get("SystemRoot", r"C:\Windows")
    errs = []
    exe = os.path.join(root, "System32", "curl.exe")
    if os.path.exists(exe):
        for extra in ([], ["--ssl-no-revoke"]):
            try:
                d, e = _run([exe, "-sS", "-L", "--max-time", str(timeout), "-H", "Content-Type: text/plain",
                             "--data-binary", "@-"] + extra + [URL], body, timeout)
                if d is not None:
                    last_error = ""
                    return d
                errs.append("curl " + e)
            except Exception as ex:
                errs.append(f"curl {type(ex).__name__}")
    else:
        errs.append("curl חסר")
    try:
        ps = os.path.join(root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
        script = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
                  "[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12;"
                  "$b=[Console]::In.ReadToEnd();"
                  "try{(Invoke-WebRequest -UseBasicParsing -Uri '" + URL + "' -Method Post "
                  "-Body ([Text.Encoding]::UTF8.GetBytes($b)) -ContentType 'text/plain' -TimeoutSec " + str(timeout) +
                  ").Content}catch{[Console]::Error.WriteLine($_.Exception.Message);exit 1}")
        # הגוף עובר כ-ASCII בטוח (תווים לא-לטיניים מקודדים), כדי לא להיות תלויים בקידוד הקלט של PowerShell
        d, e = _run([ps, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
                    json.dumps(payload).encode("ascii"), timeout)
        if d is not None:
            last_error = ""
            return d
        errs.append("PowerShell " + e)
    except Exception as ex:
        errs.append(f"PowerShell {type(ex).__name__}")
    last_error = " | ".join(errs)[:300]
    return None


def _base(version):
    import platform
    return {"dev": device_id(), "mid": machine_id(), "ver": version, "os": "Windows " + platform.release()}


def recheck_later(version, delay=25.0):
    """פעם ביום, ברקע: מוודא שהאישור עדיין בתוקף. בלי חיבור לרשת – לא משנה כלום."""
    if not URL:
        return
    st = _st()
    import datetime
    today = datetime.date.today().isoformat()
    email = st.value("reg_email", "")
    if not email or st.value("reg_checked", "") == today:
        return

    def run():
        d = _post(dict(_base(version), op="status", email=email), timeout=15)
        if not d or not d.get("ok"):
            return
        s = QSettings(*brand.ORG)
        s.setValue("reg_checked", today)
        if d.get("status") in ("denied", "none"):
            s.setValue("reg_status", d.get("status"))      # האישור בוטל – בהפעלה הבאה ייפתח חלון הרישום
            _drop()

    t = threading.Timer(delay, run)
    t.daemon = True
    t.start()


class _Bridge(QObject):
    done = Signal(object, object)       # תשובה, פונקציית המשך


STYLE = """
QDialog { background: #ffffff; }
QLabel { color: #1f2328; font-size: 10.5pt; }
QLabel#h { font-size: 15pt; font-weight: 700; }
QLabel#sub { color: #5f6670; }
QLabel#err { color: #c8202f; }
QLabel#note { color: #7a828e; font-size: 9pt; }
QLineEdit { background: #ffffff; color: #1f2328; border: 1px solid #c4c9d0; border-radius: 4px; padding: 6px 10px;
            min-height: 26px; font-size: 12pt; }
QLineEdit:focus { border: 2px solid #c8202f; padding: 5px 9px; }
QPushButton { background: #ffffff; color: #1f2328; border: 1px solid #c4c9d0; border-radius: 4px; min-height: 36px;
              padding: 0 18px; font-size: 10.5pt; }
QPushButton:hover { background: #f4f5f7; }
QPushButton#primary { background: #c8202f; color: #ffffff; border: 1px solid #c8202f; font-weight: 600; }
QPushButton#primary:hover { background: #a31724; }
QPushButton:disabled { color: #a3a9b1; background: #f4f5f7; border-color: #dfe3e8; }
QPushButton#link { border: none; color: #5f6670; text-decoration: underline; min-height: 24px; padding: 0 4px; }
QPushButton#link:hover { color: #c8202f; background: transparent; }
"""

ERRORS = {
    "email": "כתובת המייל לא תקינה.",
    "toomany": "נשלחו יותר מדי קודים. מנסים שוב בעוד שעה.",
    "nocode": "לא נמצא קוד למייל הזה. שולחים קוד חדש.",
    "tries": "יותר מדי ניסיונות. שולחים קוד חדש.",
    "expired": "תוקף הקוד פג. שולחים קוד חדש.",
    "wrong": "הקוד לא נכון.",
    "busy": "השירות עמוס כרגע. מנסים שוב בעוד רגע.",
    "device": "הרישום הזה שייך למחשב אחר. לפרטים פונים למשרד טיקטין.",
}
NO_NET = "אין חיבור לשירות הרישום. בודקים את החיבור לאינטרנט ומנסים שוב."


class RegDialog(QDialog):
    def __init__(self, version, logo_b64=None, parent=None):
        super().__init__(parent)
        self.version = version
        self.ok = False
        self._busy = False
        self.bridge = _Bridge()
        self.bridge.done.connect(lambda d, f: f(d))
        self.setWindowTitle(f"הפעלת {brand.APP_NAME}")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setStyleSheet(STYLE)
        self.setFixedWidth(520)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 20)
        root.setSpacing(10)
        top = QHBoxLayout()
        h = QLabel(f"הפעלת {brand.APP_NAME}")
        h.setObjectName("h")
        top.addWidget(h, 1)
        if logo_b64:
            try:
                import base64
                pm = QPixmap()
                pm.loadFromData(base64.b64decode(logo_b64))
                lg = QLabel()
                lg.setPixmap(pm.scaledToHeight(44, Qt.SmoothTransformation))
                top.addWidget(lg)
            except Exception:
                pass
        root.addLayout(top)
        self.stack = QStackedWidget()
        root.addWidget(self.stack)
        self.err = QLabel("")
        self.err.setObjectName("err")
        self.err.setWordWrap(True)
        root.addWidget(self.err)
        note = QLabel("כתובת המייל נשמרת במשרד טיקטין לצורך אישור ההתקנה ולהודעות על גרסאות חדשות.")
        note.setObjectName("note")
        note.setWordWrap(True)
        root.addWidget(note)

        # ----- שלב 1: מייל
        p1 = QWidget()
        l1 = QVBoxLayout(p1)
        l1.setContentsMargins(0, 6, 0, 0)
        s1 = QLabel("כדי להפעיל את התוכנה מקלידים כתובת מייל. נשלח אליה קוד אימות בן 6 ספרות.")
        s1.setObjectName("sub")
        s1.setWordWrap(True)
        l1.addWidget(s1)
        self.email = QLineEdit(_st().value("reg_email", ""))
        self.email.setPlaceholderText("name@company.com")
        self.email.setLayoutDirection(Qt.LeftToRight)
        self.email.setAlignment(Qt.AlignLeft)
        l1.addWidget(self.email)
        b1 = QHBoxLayout()
        self.send_btn = QPushButton("שליחת קוד")
        self.send_btn.setObjectName("primary")
        self.send_btn.setDefault(True)
        self.send_btn.clicked.connect(self._send)
        q1 = QPushButton("יציאה")
        q1.clicked.connect(self.reject)
        b1.addWidget(self.send_btn)
        b1.addWidget(q1)
        b1.addStretch(1)
        l1.addLayout(b1)
        self.email.returnPressed.connect(self._send)
        self.stack.addWidget(p1)

        # ----- שלב 2: קוד
        p2 = QWidget()
        l2 = QVBoxLayout(p2)
        l2.setContentsMargins(0, 6, 0, 0)
        self.code_lbl = QLabel("")
        self.code_lbl.setObjectName("sub")
        self.code_lbl.setWordWrap(True)
        l2.addWidget(self.code_lbl)
        self.code = QLineEdit()
        self.code.setMaxLength(6)
        self.code.setPlaceholderText("000000")
        self.code.setLayoutDirection(Qt.LeftToRight)
        self.code.setAlignment(Qt.AlignCenter)
        l2.addWidget(self.code)
        b2 = QHBoxLayout()
        self.ok_btn = QPushButton("אישור")
        self.ok_btn.setObjectName("primary")
        self.ok_btn.clicked.connect(self._verify)
        self.code.returnPressed.connect(self._verify)
        again = QPushButton("שליחת קוד חדש")
        again.setObjectName("link")
        again.clicked.connect(self._send)
        other = QPushButton("החלפת מייל")
        other.setObjectName("link")
        other.clicked.connect(lambda: self._show(0))
        b2.addWidget(self.ok_btn)
        b2.addWidget(again)
        b2.addWidget(other)
        b2.addStretch(1)
        l2.addLayout(b2)
        self.stack.addWidget(p2)

        # ----- שלב 3: ממתין לאישור / נדחה
        p3 = QWidget()
        l3 = QVBoxLayout(p3)
        l3.setContentsMargins(0, 6, 0, 0)
        self.wait_lbl = QLabel("")
        self.wait_lbl.setWordWrap(True)
        l3.addWidget(self.wait_lbl)
        b3 = QHBoxLayout()
        self.chk_btn = QPushButton("בדיקה שוב")
        self.chk_btn.setObjectName("primary")
        self.chk_btn.clicked.connect(self._check)
        q3 = QPushButton("סגירה")
        q3.clicked.connect(self.reject)
        self.other3 = QPushButton("החלפת מייל")
        self.other3.setObjectName("link")
        self.other3.clicked.connect(lambda: self._show(0))
        b3.addWidget(self.chk_btn)
        b3.addWidget(q3)
        b3.addWidget(self.other3)
        b3.addStretch(1)
        l3.addLayout(b3)
        self.stack.addWidget(p3)

        self.poll = QTimer(self, interval=20000)
        self.poll.timeout.connect(lambda: self._check(quiet=True))
        st = _st().value("reg_status", "")
        if st in ("pending", "denied") and self.email.text():
            self._waiting(st)
            QTimer.singleShot(300, lambda: self._check(quiet=True))
        elif st == "approved" and self.email.text():
            # אושר לפני העדכון: בודקים פעם אחת מול השרת ומקבלים אישור חתום למחשב הזה
            self._waiting("verify")
            QTimer.singleShot(100, self._check)
        else:
            self._show(0)

    # ----- עזר
    def _show(self, i):
        self.err.setText("")
        self.stack.setCurrentIndex(i)
        self.poll.stop()
        (self.email, self.code, self.chk_btn)[i].setFocus()
        self.adjustSize()

    def _call(self, payload, then):
        if self._busy:
            return
        self._busy = True
        for b in (self.send_btn, self.ok_btn, self.chk_btn):
            b.setEnabled(False)

        def run():
            d = _post(payload)
            self.bridge.done.emit(d, fin)

        def fin(d):
            self._busy = False
            for b in (self.send_btn, self.ok_btn, self.chk_btn):
                b.setEnabled(True)
            then(d)

        threading.Thread(target=run, daemon=True).start()

    def _fail(self, d):
        if d is None:
            self.err.setText(NO_NET + ((chr(10) + "פרטי התקלה: " + last_error) if last_error else ""))
        else:
            msg = ERRORS.get(d.get("err"), "הפעולה לא הצליחה. מנסים שוב.")
            if d.get("err") == "wrong" and d.get("left") is not None:
                msg += f" נשארו {d['left']} ניסיונות."
            self.err.setText(msg)

    def _status(self, s):
        st = _st()
        st.setValue("reg_email", self._mail())
        st.setValue("reg_status", s)
        if s == "approved":
            if approved():
                self.ok = True
                self.accept()
            else:
                self._show(0)
                self.err.setText("האישור לא אומת במחשב הזה. שולחים קוד חדש, ואם זה חוזר – פונים למשרד טיקטין.")
        elif s in ("pending", "denied"):
            self._waiting(s)

    def _mail(self):
        return self.email.text().strip().lower()

    def _waiting(self, s):
        self.err.setText("")
        self.stack.setCurrentIndex(2)
        if s == "verify":
            self.wait_lbl.setText(f"מאמתים את הרישום של {self._mail()} במחשב הזה…\n\n"
                                  "זה קורה פעם אחת אחרי העדכון ולוקח כמה שניות.")
            self.chk_btn.setVisible(True)
            self.poll.stop()
        elif s == "pending":
            self.wait_lbl.setText(f"הבקשה של {self._mail()} נשלחה למשרד טיקטין.\n\n"
                                  "התוכנה תיפתח אחרי האישור, ותקבלו על כך מייל. אפשר להשאיר את החלון פתוח – "
                                  "הוא בודק לבד כל כמה שניות.")
            self.chk_btn.setVisible(True)
            self.poll.start()
        else:
            self.wait_lbl.setText(f"הבקשה של {self._mail()} לא אושרה.\n\nלפרטים אפשר לפנות למשרד טיקטין.")
            self.chk_btn.setVisible(False)
            self.poll.stop()
        self.adjustSize()

    # ----- פעולות
    def _send(self):
        m = self._mail()
        if "@" not in m or "." not in m.split("@")[-1]:
            self.err.setText(ERRORS["email"])
            return
        self.err.setText("")

        def then(d):
            if not d or not d.get("ok"):
                self._fail(d)
                return
            if d.get("status") == "code":
                self.code.clear()
                self.code_lbl.setText(f"שלחנו קוד בן 6 ספרות אל {m}. הקוד תקף ל-15 דקות.\n"
                                      "אם המייל לא הגיע – בודקים גם בתיקיית דואר הזבל.")
                self._show(1)
            else:
                self._status(d.get("status"))
        self._call(dict(_base(self.version), op="start", email=m), then)

    def _verify(self):
        c = self.code.text().strip()
        if len(c) != 6 or not c.isdigit():
            self.err.setText("מקלידים את 6 הספרות שבמייל.")
            return
        self.err.setText("")

        def then(d):
            if not d or not d.get("ok"):
                self._fail(d)
                return
            self._status(d.get("status"))
        self._call(dict(_base(self.version), op="verify", email=self._mail(), code=c), then)

    def _check(self, quiet=False):
        def then(d):
            if not d or not d.get("ok"):
                if not quiet:
                    self._fail(d)
                return
            s = d.get("status")
            if s == "none":
                self._show(0)
            elif s == "code":
                self._show(1)
            else:
                self._status(s)
        self._call(dict(_base(self.version), op="status", email=self._mail()), then)


def ensure(version, logo_b64=None):
    """נקרא בעלייה. מחזיר True אם אפשר להמשיך לפתוח את התוכנה."""
    if approved():
        return True
    try:
        dlg = RegDialog(version, logo_b64)
        dlg.exec()
        return dlg.ok
    except Exception:
        return True          # תקלה בחלון הרישום לא חוסמת את התוכנה
