# -*- coding: utf-8 -*-
"""תמלול ישיבות – תוכנת טיקטין להקלטת ישיבות זום ותמלולן לעברית במחשב עצמו."""
import base64
import datetime
import json
import os
import queue
import sys
import threading
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))


def data_folder():
    """תיקיית הנתונים של התוכנה (מודל, מילות מפתח, יומן) – נשמרת גם בעדכון גרסה."""
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    folder = os.path.join(base, "TiktinTranscribe")
    os.makedirs(folder, exist_ok=True)
    return folder


DATA_DIR = data_folder()
LOG_PATH = os.path.join(DATA_DIR, "יומן תקלות.txt")
# כשהתוכנה רצה בלי חלון שחור אין לאן להדפיס – מפנים הכול לקובץ יומן
if sys.stdout is None or sys.stderr is None:
    _log = open(LOG_PATH, "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or _log
    sys.stderr = sys.stderr or _log

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont, QFontDatabase, QIcon, QPalette, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QMainWindow, QMessageBox, QProgressBar, QPushButton, QTextBrowser,
                               QVBoxLayout, QWidget)

import recorder
import report
import topics
import transcriber
import zoom

try:
    from version import VERSION, BUILD_DATE, LOGO_B64, ICON_B64
except ImportError:      # הרצה מתוך קוד המקור, בלי בנייה
    _v = open(os.path.join(HERE, "..", "VERSION"), encoding="utf-8").read().split()
    VERSION, BUILD_DATE, LOGO_B64, ICON_B64 = _v[0], _v[1], "", ""

APP_NAME = "תמלול ישיבות"
INK, MUTED, RED, RED_DARK, STEEL, LINE = "#17364c", "#5b6b76", "#c8202f", "#a81825", "#e9eef1", "#d5dee3"

STYLE = f"""
* {{ font-family: "IBM Plex Sans Hebrew", "Segoe UI"; }}
QMainWindow, QWidget#body {{ background: {STEEL}; }}
QFrame#header {{ background: #ffffff; border: none; border-bottom: 3px solid {RED}; }}
QLabel {{ color: {INK}; font-size: 10.5pt; }}
QLabel#title {{ font-size: 19pt; font-weight: 700; }}
QLabel#sub, QLabel#ver {{ color: {MUTED}; font-size: 9.5pt; }}
QCheckBox {{ color: {INK}; font-size: 10pt; spacing: 8px; }}
QLabel#timer {{ color: {RED}; font-size: 16pt; font-weight: 700; }}
QFrame#card {{ background: #ffffff; border: 1px solid {LINE}; border-radius: 10px; }}
QPushButton {{ background: #ffffff; color: {INK}; border: 1px solid {LINE}; border-radius: 8px;
               min-height: 34px; padding: 0 16px; font-size: 10.5pt; font-weight: 500; }}
QPushButton:hover {{ background: {STEEL}; }}
QPushButton:disabled {{ color: #9aa6ae; background: #f4f6f7; }}
QPushButton#primary {{ background: {RED}; color: #ffffff; border: 1px solid {RED}; min-height: 44px;
                       padding: 0 26px; font-size: 13pt; font-weight: 700; }}
QPushButton#primary:hover {{ background: {RED_DARK}; }}
QPushButton#primary:disabled {{ background: #d9a3a8; border-color: #d9a3a8; color: #ffffff; }}
QProgressBar {{ background: {STEEL}; border: none; border-radius: 4px; min-height: 8px; max-height: 8px; }}
QProgressBar::chunk {{ background: {INK}; border-radius: 4px; }}
QProgressBar#main::chunk {{ background: {RED}; }}
QTextBrowser {{ background: #ffffff; color: {INK}; border: none; font-size: 11.5pt; }}
QStatusBar {{ background: #ffffff; color: {MUTED}; border-top: 1px solid {LINE}; }}
QToolTip {{ background: #ffffff; color: {INK}; border: 1px solid {LINE}; }}
QMessageBox {{ background: #ffffff; }}
QScrollBar:vertical {{ background: #ffffff; width: 12px; }}
QScrollBar::handle {{ background: #a9b4bb; border-radius: 5px; min-height: 30px; margin: 2px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
"""


def documents_folder():
    """תיקיית המסמכים האמיתית של המשתמש (גם כשהיא מנותבת ל-OneDrive)."""
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:
            return buf.value
    except Exception:
        pass
    return os.path.join(os.path.expanduser("~"), "Documents")


OUTPUT_ROOT = os.path.join(documents_folder(), "תמלולי ישיבות טיקטין")
MODEL_DIR = os.path.join(DATA_DIR, "model")
SETTINGS_PATH = os.path.join(DATA_DIR, "settings.json")


def load_settings():
    try:
        with open(SETTINGS_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_settings(settings):
    try:
        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(settings, f, ensure_ascii=False)
    except OSError:
        pass


def card():
    frame = QFrame()
    frame.setObjectName("card")
    return frame


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.events = queue.Queue()
        self.tracks = []
        self.stop_event = None
        self.record_started = None
        self.session_dir = None
        self.busy = False
        self.last_output = None
        self.plain_text = ""
        self.paragraphs = []       # התמלול המלא שמוצג כרגע – לשמירה בוורד וב-PDF
        self.doc_title = ""
        self.warned = set()
        self.settings = load_settings()

        self.setWindowTitle(APP_NAME + " – טיקטין")
        self.resize(900, 760)
        self.setMinimumSize(700, 560)

        root = QWidget()
        root.setObjectName("body")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ----- כותרת: לוגו, שם התוכנה וגרסה
        header = QFrame()
        header.setObjectName("header")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(24, 12, 24, 12)
        hl.setSpacing(20)
        if LOGO_B64:
            logo = QLabel()
            pm = QPixmap()
            pm.loadFromData(base64.b64decode(LOGO_B64))
            logo.setPixmap(pm.scaledToHeight(50, Qt.SmoothTransformation))
            hl.addWidget(logo)
        brand = QVBoxLayout()
        brand.setSpacing(0)
        title = QLabel(APP_NAME)
        title.setObjectName("title")
        sub = QLabel(f"הקלטת ישיבות זום ותמלול לעברית במחשב עצמו · גרסה {VERSION} · {BUILD_DATE}")
        sub.setObjectName("sub")
        brand.addWidget(title)
        brand.addWidget(sub)
        hl.addLayout(brand)
        hl.addStretch(1)
        outer.addWidget(header)

        content = QVBoxLayout()
        content.setContentsMargins(24, 18, 24, 14)
        content.setSpacing(14)
        outer.addLayout(content, 1)

        # ----- כרטיס הקלטה
        rec = card()
        rl = QVBoxLayout(rec)
        rl.setContentsMargins(18, 16, 18, 16)
        rl.setSpacing(12)
        row = QHBoxLayout()
        row.setSpacing(12)
        self.record_button = QPushButton("התחלת הקלטה")
        self.record_button.setObjectName("primary")
        self.record_button.setToolTip("מקליט את המיקרופון שלך ואת קול המשתתפים, ובסיום מתמלל")
        self.record_button.clicked.connect(self.toggle_record)
        self.file_button = QPushButton("תמלול קובץ הקלטה קיים...")
        self.file_button.setToolTip("תמלול של הקלטה שכבר קיימת, כולל הקלטות של זום (mp4, m4a), "
                                    "או פתיחה של תמלול שמור (txt) כדי לשמור אותו בוורד או ב-PDF")
        self.file_button.clicked.connect(self.pick_file)
        self.timer_label = QLabel("")
        self.timer_label.setObjectName("timer")
        row.addWidget(self.record_button)
        row.addWidget(self.file_button)
        zoom_button = QPushButton("פתיחת ZOOM")
        zoom_button.setToolTip("פותח את תוכנת ZOOM")
        zoom_button.clicked.connect(self.open_zoom)
        row.addWidget(zoom_button)
        row.addStretch(1)
        row.addWidget(self.timer_label)
        rl.addLayout(row)

        meters = QGridLayout()
        meters.setHorizontalSpacing(12)
        meters.setVerticalSpacing(6)
        self.mic_meter = QProgressBar()
        self.loop_meter = QProgressBar()
        for i, (text, meter) in enumerate((("המיקרופון שלי", self.mic_meter),
                                           ("קול המשתתפים", self.loop_meter))):
            meter.setRange(0, 100)
            meter.setTextVisible(False)
            meters.addWidget(QLabel(text), i, 0)
            meters.addWidget(meter, i, 1)
        meters.setColumnStretch(1, 1)
        rl.addLayout(meters)

        self.devices_label = QLabel("ההקלטה נעשית מהמיקרופון ומהרמקול ש-ZOOM משתמשת בהם.")
        self.devices_label.setObjectName("sub")
        self.devices_label.setWordWrap(True)
        rl.addWidget(self.devices_label)
        self.auto_zoom = QCheckBox("לפתוח את ZOOM אוטומטית כשהתוכנה נפתחת")
        self.auto_zoom.setChecked(bool(self.settings.get("auto_zoom")))
        self.auto_zoom.toggled.connect(self.set_auto_zoom)
        rl.addWidget(self.auto_zoom)
        self.fast_mode = QCheckBox("תמלול מהיר (מסתיים מהר יותר, עם קצת יותר טעויות)")
        self.fast_mode.setChecked(bool(self.settings.get("fast")))
        self.fast_mode.toggled.connect(self.set_fast_mode)
        rl.addWidget(self.fast_mode)

        self.status = QLabel("מוכן.")
        self.status.setWordWrap(True)
        self.progress = QProgressBar()
        self.progress.setObjectName("main")
        self.progress.setRange(0, 1000)
        self.progress.setTextVisible(False)
        rl.addWidget(self.status)
        rl.addWidget(self.progress)
        content.addWidget(rec)

        # ----- כרטיס התמלול
        doc = card()
        dl = QVBoxLayout(doc)
        dl.setContentsMargins(14, 12, 14, 12)
        self.text = QTextBrowser()
        self.text.setOpenLinks(False)
        self.text.setPlaceholderText("התמלול יופיע כאן: קודם חשמל ותאורה, אחר כך תקשורת, נושאים כלליים, "
                                     "שאר הנושאים, ובסוף התמלול המלא לפי סדר הישיבה.")
        dl.addWidget(self.text)
        content.addWidget(doc, 1)

        # ----- כפתורים תחתונים
        bottom = QHBoxLayout()
        bottom.setSpacing(10)
        for text, slot in (("פתיחת תיקיית התמלולים", self.open_folder), ("העתקת התמלול", self.copy_all)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            bottom.addWidget(b)
        for text, kind, tip in (("שמירה בוורד", "docx", "קובץ וורד: תקציר הישיבה ואחריו התמלול המלא, "
                                                                 "מילות המפתח מודגשות באדום"),
                                ("שמירה ב-PDF", "pdf", "קובץ PDF: תקציר הישיבה ואחריו התמלול המלא, "
                                                         "מילות המפתח מודגשות באדום")):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(lambda _checked=False, k=kind: self.save_document(k))
            bottom.addWidget(b)
        bottom.addStretch(1)
        kw = QPushButton("מילות מפתח לנושאים")
        kw.setToolTip("עריכת רשימת המילים שלפיהן התמלול ממוין לנושאים, וסדר הנושאים")
        kw.clicked.connect(self.edit_keywords)
        bottom.addWidget(kw)
        content.addLayout(bottom)

        ver = QLabel(f" גרסה {VERSION} | {BUILD_DATE} ")
        ver.setObjectName("ver")
        ver.setToolTip(f"{APP_NAME}, גרסה {VERSION}, עודכנה {BUILD_DATE}")
        self.statusBar().addPermanentWidget(ver)
        self.statusBar().setSizeGripEnabled(False)

        if self.settings.get("auto_zoom") and not zoom.is_running():
            QTimer.singleShot(500, self.open_zoom)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(100)

    # ---------- הקלטה ----------
    def toggle_record(self):
        if self.tracks:
            self.stop_record()
        elif not self.busy:
            self.start_record()

    def start_record(self):
        now = datetime.datetime.now()
        self.session_dir = os.path.join(OUTPUT_ROOT, now.strftime("%Y-%m-%d %H-%M"))
        os.makedirs(self.session_dir, exist_ok=True)
        self.stop_event = threading.Event()
        self.warned = set()
        found = zoom.find_devices()       # המיקרופון והרמקול שזום משתמשת בהם כרגע
        parts = []
        for kind, label in (("mic", "מיקרופון"), ("loopback", "רמקול")):
            if found[kind]:
                parts.append("%s לפי ZOOM: %s" % (label, found[kind][1]))
            else:
                parts.append("%s: ברירת המחדל של Windows (לא נמצאה ישיבת ZOOM פעילה)" % label)
        self.devices_label.setText(" · ".join(parts))
        self.tracks = [
            recorder.Track("mic", os.path.join(self.session_dir, "_mic.wav"), self.stop_event,
                           found["mic"][0] if found["mic"] else None),
            recorder.Track("loopback", os.path.join(self.session_dir, "_meeting.wav"), self.stop_event,
                           found["loopback"][0] if found["loopback"] else None),
        ]
        for track in self.tracks:
            track.start()
        self.record_started = time.monotonic()
        self.record_button.setText("סיום ותמלול")
        self.file_button.setEnabled(False)
        self.progress.setValue(0)
        self.status.setText("מקליט... בסיום הישיבה לחצו על \"סיום ותמלול\".")

    def stop_record(self):
        tracks, self.tracks = self.tracks, []
        self.stop_event.set()
        self.timer_label.setText("")
        self.record_button.setText("התחלת הקלטה")
        self.set_busy(True)
        self.status.setText("מסיים את ההקלטה...")
        threading.Thread(target=self.finish_record, args=(tracks, self.session_dir), daemon=True).start()

    def finish_record(self, tracks, session_dir):
        try:
            for track in tracks:
                track.join(timeout=10)
            good = [(t.path, t.start_time, t.kind) for t in tracks if t.start_time is not None]
            if not good:
                errors = "; ".join(str(t.error) for t in tracks if t.error)
                raise RuntimeError("לא הוקלט קול מאף מקור. " + errors)
            audio_path = os.path.join(session_dir, "הקלטה.wav")
            recorder.mix(good, audio_path)
            for track in tracks:
                try:
                    os.remove(track.path)
                except OSError:
                    pass
            title = "תמלול ישיבה – " + os.path.basename(session_dir)
            self.run_transcription(audio_path, os.path.join(session_dir, "תמלול.txt"), title)
        except Exception as exc:
            self.fail(exc)

    # ---------- תמלול ----------
    def pick_file(self):
        if self.busy or self.tracks:
            return
        os.makedirs(OUTPUT_ROOT, exist_ok=True)
        path, _ = QFileDialog.getOpenFileName(
            self, "בחירת קובץ הקלטה או תמלול שמור", OUTPUT_ROOT,    # נפתח בתיקיית התמלולים וההקלטות של התוכנה
            "קובצי קול, וידאו ותמלולים (*.wav *.mp3 *.m4a *.mp4 *.mkv *.ogg *.flac *.wma *.aac *.webm *.txt);;"
            "תמלולים שמורים (*.txt);;כל הקבצים (*.*)")
        if not path:
            return
        if path.lower().endswith(".txt"):
            self.open_transcript(path)
            return
        name = os.path.splitext(os.path.basename(path))[0]
        os.makedirs(OUTPUT_ROOT, exist_ok=True)
        out_path = os.path.join(OUTPUT_ROOT, name + " – תמלול.txt")
        self.set_busy(True)
        threading.Thread(target=self.run_transcription_safe,
                         args=(path, out_path, "תמלול – " + name), daemon=True).start()

    def run_transcription_safe(self, audio_path, out_path, title):
        try:
            self.run_transcription(audio_path, out_path, title)
        except Exception as exc:
            self.fail(exc)

    def run_transcription(self, audio_path, out_path, title):
        state = {"started": None}

        def on_status(text):
            if text == "מתמלל...":
                state["started"] = time.monotonic()
            self.events.put(("status", text))

        def on_progress(fraction):
            self.events.put(("progress", fraction))
            if state["started"] and fraction > 0.03:
                elapsed = time.monotonic() - state["started"]
                left = int(elapsed / fraction * (1 - fraction) / 60) + 1
                self.events.put(("status", "מתמלל... %d%% (נשארו בערך %d דקות)" % (fraction * 100, left)))

        segments = transcriber.transcribe(audio_path, MODEL_DIR, on_progress, on_status,
                                          fast=bool(self.settings.get("fast")))
        sections = transcriber.to_sections(segments, topics.load_keywords(DATA_DIR))
        text = transcriber.to_text(sections, title)
        with open(out_path, "w", encoding="utf-8-sig", newline="") as f:
            f.write(text)
        full = sections[-1][1] if sections else []
        self.events.put(("done", (text, transcriber.to_html(sections, title), out_path, full, title)))

    def open_transcript(self, path):
        """פתיחת תמלול שהתוכנה שמרה (txt) – מוצג בחלון ואפשר לשמור אותו בוורד או ב-PDF."""
        try:
            title, paragraphs = report.load_text(path, transcriber.FULL)
            with open(path, encoding="utf-8-sig") as f:
                text = f.read()
            if not paragraphs:
                raise ValueError("לא נמצא בקובץ תמלול של התוכנה")
            sections = transcriber.to_sections([(s, e, t) for s, e, t in paragraphs],
                                               topics.load_keywords(DATA_DIR))
        except Exception as exc:
            traceback.print_exc()
            self.status.setText("לא ניתן לפתוח את קובץ התמלול: %s" % exc)
            return
        self.plain_text, self.last_output = text, path
        self.paragraphs, self.doc_title = paragraphs, title
        self.text.setHtml(transcriber.to_html(sections, title))
        self.status.setText("נפתח התמלול: %s. אפשר לשמור אותו בוורד או ב-PDF." % path)

    def save_document(self, kind):
        """שמירת מסמך הישיבה: פרק 1 תקציר, פרק 2 התמלול המלא עם מילות המפתח באדום."""
        if self.busy and not self.paragraphs:
            self.status.setText("התמלול עדיין רץ. אפשר לשמור אחרי שיסתיים.")
            return
        if not self.paragraphs:
            self.status.setText("אין עדיין תמלול לשמירה. אפשר לפתוח תמלול שמור בכפתור \"תמלול קובץ הקלטה קיים\".")
            return
        base = self.last_output or os.path.join(OUTPUT_ROOT, "תמלול.txt")
        folder = os.path.dirname(base)
        session = os.path.basename(folder) if folder != OUTPUT_ROOT else ""
        name = "%s – %s" % (report.DOC_TITLE, session or os.path.splitext(os.path.basename(base))[0])
        ext = "." + kind
        path, _ = QFileDialog.getSaveFileName(
            self, "שמירת התמלול", os.path.join(folder, name + ext),
            "מסמך וורד (*.docx)" if kind == "docx" else "קובץ PDF (*.pdf)")
        if not path:
            return
        if not path.lower().endswith(ext):
            path += ext
        try:
            doc = report.build(self.paragraphs, topics.load_keywords(DATA_DIR), self.doc_title,
                               report.meeting_date(session, self.doc_title, os.path.basename(base)))
            logo = base64.b64decode(LOGO_B64) if LOGO_B64 else b""
            (report.save_docx if kind == "docx" else report.save_pdf)(path, doc, logo)
        except PermissionError:
            self.status.setText("לא ניתן לשמור – הקובץ פתוח בתוכנה אחרת. סגרו אותו ונסו שוב.")
            return
        except Exception as exc:
            traceback.print_exc()
            self.status.setText("השמירה נכשלה: %s" % exc)
            return
        self.status.setText("נשמר הקובץ \"%s\" בתיקייה %s" % (os.path.basename(path), os.path.dirname(path)))
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def fail(self, exc):
        traceback.print_exc()
        self.events.put(("error", str(exc)))

    # ---------- תצוגה ----------
    def tick(self):
        if self.tracks:
            seconds = int(time.monotonic() - self.record_started)
            self.timer_label.setText("● " + transcriber.stamp(seconds))
            names = {"mic": "המיקרופון", "loopback": "קול המשתתפים"}
            for track, meter in zip(self.tracks, (self.mic_meter, self.loop_meter)):
                meter.setValue(int(min(100, track.level * 400)))
                if track.error and track.kind not in self.warned:
                    self.warned.add(track.kind)
                    failed = [t for t in self.tracks if t.error]
                    text = " · ".join("ההקלטה של %s לא פועלת (%s)" % (names[t.kind], t.error) for t in failed)
                    if len(failed) == len(self.tracks):
                        self.status.setText("תקלה: " + text + ". שום דבר לא מוקלט כרגע.")
                    else:
                        self.status.setText("שימו לב: " + text + ". ההקלטה ממשיכה מהמקור השני.")
        else:
            self.mic_meter.setValue(0)
            self.loop_meter.setValue(0)
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind == "status":
                    self.status.setText(value)
                elif kind == "progress":
                    self.progress.setValue(int(value * 1000))
                elif kind == "done":
                    self.plain_text, html_text, self.last_output, self.paragraphs, self.doc_title = value
                    self.text.setHtml(html_text)
                    self.set_busy(False)
                    self.status.setText("התמלול מוכן ונשמר בקובץ: " + self.last_output)
                elif kind == "error":
                    self.set_busy(False)
                    self.progress.setValue(0)
                    self.status.setText("אירעה תקלה: " + value)
                    QMessageBox.warning(self, APP_NAME, "אירעה תקלה:\n" + value +
                                        "\n\nאם נשמרה הקלטה, היא נמצאת בתיקיית התמלולים ואפשר לתמלל אותה "
                                        "שוב בכפתור \"תמלול קובץ הקלטה קיים\".")
        except queue.Empty:
            pass

    def set_busy(self, busy):
        self.busy = busy
        self.record_button.setEnabled(not busy)
        self.file_button.setEnabled(not busy)

    # ---------- ZOOM ----------
    def open_zoom(self):
        if zoom.is_running():
            self.status.setText("תוכנת ZOOM כבר פתוחה.")
        elif zoom.launch():
            self.status.setText("פותח את ZOOM...")
        else:
            self.status.setText("לא נמצאה תוכנת ZOOM במחשב הזה.")

    def set_fast_mode(self, checked):
        self.settings["fast"] = bool(checked)
        save_settings(self.settings)

    def set_auto_zoom(self, checked):
        self.settings["auto_zoom"] = bool(checked)
        save_settings(self.settings)

    def copy_all(self):
        if self.plain_text:
            QApplication.clipboard().setText(self.plain_text)
            self.status.setText("התמלול הועתק.")

    def open_folder(self):
        folder = os.path.dirname(self.last_output) if self.last_output else OUTPUT_ROOT
        os.makedirs(folder, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def edit_keywords(self):
        path = os.path.join(DATA_DIR, topics.KEYWORDS_FILE)
        if not os.path.exists(path):
            with open(path, "w", encoding="utf-8-sig", newline="\r\n") as f:
                f.write(topics.DEFAULT_KEYWORDS)
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def ask(self, question):
        box = QMessageBox(QMessageBox.Question, APP_NAME, question, parent=self)
        yes = box.addButton("כן", QMessageBox.YesRole)
        box.addButton("לא", QMessageBox.NoRole)
        box.exec()
        return box.clickedButton() is yes

    def closeEvent(self, event):
        if self.tracks and not self.ask("יש הקלטה פעילה. לסגור בלי לתמלל?\nההקלטה שנאספה עד עכשיו לא תתומלל."):
            event.ignore()
            return
        if self.busy and not self.ask("התמלול עדיין רץ. לסגור בכל זאת?"):
            event.ignore()
            return
        if self.stop_event:
            self.stop_event.set()
        event.accept()


def _load_fonts(app):
    """הגופן IBM Plex Sans Hebrew מותקן יחד עם התוכנה. אם לא נמצא, נשאר הגופן של Windows."""
    folder = os.path.join(HERE, "fonts")
    ok = False
    for weight in ("Regular", "Medium", "SemiBold", "Bold"):
        path = os.path.join(folder, f"IBMPlexSansHebrew-{weight}.ttf")
        if os.path.exists(path) and QFontDatabase.addApplicationFont(path) >= 0:
            ok = True
    if ok:
        font = QFont("IBM Plex Sans Hebrew", 10)
        font.setStyleStrategy(QFont.PreferAntialias)
        app.setFont(font)


def light_palette():
    """צבעים בהירים קבועים, גם כש-Windows במצב כהה."""
    pal = QPalette()
    for role, c in ((QPalette.Window, STEEL), (QPalette.WindowText, INK), (QPalette.Base, "#ffffff"),
                    (QPalette.AlternateBase, "#f4f6f8"), (QPalette.Text, INK), (QPalette.Button, "#ffffff"),
                    (QPalette.ButtonText, INK), (QPalette.Highlight, INK),
                    (QPalette.HighlightedText, "#ffffff"), (QPalette.ToolTipBase, "#ffffff"),
                    (QPalette.ToolTipText, INK), (QPalette.PlaceholderText, MUTED)):
        pal.setColor(role, QColor(c))
    return pal


def _warm_up():
    """טעינה מוקדמת של מנוע התמלול ברקע, כדי שהתמלול הראשון יתחיל מהר."""
    try:
        import ctranslate2  # noqa: F401
    except Exception:
        traceback.print_exc()
    if sys.platform == "win32":
        try:
            recorder.init_audio()
        except Exception:
            traceback.print_exc()


def selftest():
    """בדיקה עצמית אחרי בנייה (רץ בבנייה האוטומטית על Windows): כל הרכיבים נטענים והחלון נבנה."""
    import ctranslate2, faster_whisper, huggingface_hub  # noqa: F401
    if sys.platform == "win32":
        # אותו מסלול כמו הקלטה אמיתית: טעינה בתהליכון הקבוע, ואז גישה להתקנים מתהליכון הקלטה
        result = {}

        def probe():
            import ctypes
            try:
                recorder.init_audio()
                ctypes.windll.ole32.CoInitializeEx(None, 0)
                import soundcard
                result["count"] = len(soundcard.all_microphones(include_loopback=True))
            except Exception as exc:
                result["error"] = exc

        for _ in range(2):          # פעמיים, כמו שני מקורות ההקלטה
            t = threading.Thread(target=probe)
            t.start()
            t.join(60)
            assert "error" not in result, "מערכת הקול נכשלה: %r" % result.get("error")
        print("audio ok, devices:", result.get("count"))
        print("devices", zoom.find_devices(), "zoom running", zoom.is_running())
    info = huggingface_hub.HfApi().model_info(transcriber.MODEL_NAME, files_metadata=True)
    size = sum((f.size or 0) for f in info.siblings)
    assert size > 500e6, "מודל התמלול לא נמצא או קטן מדי"
    app = QApplication(sys.argv)
    _load_fonts(app)
    app.setStyleSheet(STYLE)
    win = MainWindow()
    win.show()
    sections = transcriber.to_sections([(0, 2, "צריך להזיז את לוח החשמל"), (9, 11, "נדבר על הלובי")],
                                       topics.load_keywords(DATA_DIR))
    win.text.setHtml(transcriber.to_html(sections, "בדיקה"))
    assert sections[0][1] and "חשמל" in sections[0][0]
    app.processEvents()
    # שמירה בוורד וב-PDF: תקציר + תמלול מלא עם מילות המפתח באדום
    import tempfile
    import zipfile
    out = tempfile.mkdtemp()
    doc = report.build([(0, 4, "צריך להזיז את לוח החשמל עד 15.12.2026."), (5, 9, "סוכם שהתאורה תהיה 100 לוקס.")],
                       topics.load_keywords(DATA_DIR), "בדיקה", "02.12.2026, 09:15")
    assert doc["summary"]["decisions"] and doc["summary"]["schedule"], "התקציר ריק"
    logo = base64.b64decode(LOGO_B64) if LOGO_B64 else b""
    docx_path, pdf_path = os.path.join(out, "בדיקה.docx"), os.path.join(out, "בדיקה.pdf")
    report.save_docx(docx_path, doc, logo)
    with zipfile.ZipFile(docx_path) as z:
        assert z.testzip() is None and "לוח" in z.read("word/document.xml").decode("utf-8")
    report.save_pdf(pdf_path, doc, logo)
    with open(pdf_path, "rb") as f:
        assert f.read(5) == b"%PDF-" and os.path.getsize(pdf_path) > 5000, "קובץ ה-PDF לא נוצר"
    print("export ok", os.path.getsize(docx_path), os.path.getsize(pdf_path))
    if os.environ.get("TIKTIN_FULL_TEST"):
        # בדיקה מלאה: הורדת המודל האמיתי ותמלול של קובץ קול קצר, באותו מסלול כמו אחרי הקלטה
        import tempfile
        import wave
        import numpy as np
        folder = tempfile.mkdtemp()
        tone = (np.sin(np.arange(recorder.RATE * 4) / 20.0) * 0.2).astype(np.float32)
        paths = []
        for name in ("_mic.wav", "_meeting.wav"):
            paths.append(os.path.join(folder, name))
            with wave.open(paths[-1], "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(recorder.RATE)
                w.writeframes(recorder.to_pcm(tone))
        mixed = os.path.join(folder, "הקלטה.wav")
        recorder.mix([(paths[0], 0.0, "mic"), (paths[1], 0.1, "loopback")], mixed)
        segments = transcriber.transcribe(mixed, os.path.join(folder, "model"),
                                          lambda f: None, lambda t: print("status:", t.encode("ascii", "replace")))
        transcriber.transcribe(mixed, os.path.join(folder, "model"), lambda f: None, lambda t: None, fast=True)
        text = transcriber.to_text(transcriber.to_sections(segments, topics.load_keywords(DATA_DIR)), "בדיקה")
        print("full test ok, segments:", len(segments), "chars:", len(text))
    print("selftest ok", VERSION, "model bytes", size)
    return 0


def main():
    if "--selftest" in sys.argv:
        return selftest()
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Tiktin.Transcribe")
        except Exception:
            pass
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    _load_fonts(app)
    app.setPalette(light_palette())
    app.setLayoutDirection(Qt.RightToLeft)
    app.setStyleSheet(STYLE)
    if ICON_B64:
        pm = QPixmap()
        pm.loadFromData(base64.b64decode(ICON_B64))
        app.setWindowIcon(QIcon(pm))
    threading.Thread(target=_warm_up, daemon=True).start()
    win = MainWindow()
    win.show()
    return app.exec()
