# הדפסה עם תצוגה מקדימה: כל הקובץ / עמוד נוכחי / מסך נוכחי / בחירת חלון,
# A4 או A3, צבע או שחור-לבן (ברירת מחדל: כל הגיליונות, A4, שחור-לבן, מותאם לגיליון). בשולי כל גיליון: שם הקובץ, תאריך ההדפסה וקנ"מ ההדפסה.
import brand
import os
import datetime
import pymupdf
from PySide6.QtCore import Qt, QSettings, QRectF, QMarginsF, QTimer, QEventLoop, QPointF, QEvent
from PySide6.QtGui import QImage, QPainter, QPageSize, QPageLayout, QFont, QColor, QPen, QPixmap
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                               QComboBox, QSpinBox, QProgressDialog, QMessageBox,
                               QApplication, QSizePolicy, QWidget)
from PySide6.QtPrintSupport import QPrinter, QPrinterInfo

RANGES = [("all", "כל הקובץ"), ("page", "עמוד נוכחי"), ("pages", "עמודים נבחרים"), ("screen", "מסך נוכחי"),
          ("window", "בחירת חלון")]


def parse_pages(t, n):
    """"1-3, 5, 8-" → [0,1,2,4,7..n-1] (מספור מ-0, בלי כפילויות, לפי הסדר). מחזיר None אם הטקסט לא תקין."""
    out = []
    t = (t or "").replace("–", "-").replace("־", "-").replace(";", ",").replace(" ", "")
    if not t:
        return None
    for part in t.split(","):
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            try:
                a = int(a) if a else 1
                b = int(b) if b else n
            except ValueError:
                return None
            if a > b:
                a, b = b, a
            rng = range(a, b + 1)
        else:
            try:
                rng = [int(part)]
            except ValueError:
                return None
        for k in rng:
            if 1 <= k <= n and k - 1 not in out:
                out.append(k - 1)
    return sorted(out) or None
PAPERS = [("A4", "A4"), ("A3", "A3")]
COLORS = [("color", "צבע"), ("bw", "שחור-לבן")]
PAPER_MM = {"A4": (210.0, 297.0), "A3": (297.0, 420.0)}
MARGIN_MM = 5.0
FOOTER_MM = 6.0
MAX_DPI = 300
FIT = "התאמה לגיליון"
PRINT_SCALES = [FIT, "1:20", "1:25", "1:50", "1:75", "1:100", "1:125", "1:200", "1:250", "1:500", "1:1000", "1:1250", "1:2500"]


def parse_scale(t):
    """"1:100" / "100" → 100. התאמה לגיליון או טקסט לא תקין → None."""
    t = (t or "").replace(" ", "").replace("‪", "").replace("‬", "")
    if ":" in t:
        t = t.split(":", 1)[1]
    try:
        v = float(t.replace(",", "."))
    except ValueError:
        return None
    return v if 0.5 <= v <= 100000 else None

# שחור-לבן: גווני אפור מוכהים, כך שקווים צבעוניים בהירים (צהוב, תכלת) יודפסו כהים וברורים
_BW_LUT = bytes(255 if v >= 250 else int(255 * (v / 255.0) ** 2.6) for v in range(256))


def _fmt_scale(x):
    return f"{round(x):.0f}" if abs(x - round(x)) < 0.05 or x >= 100 else f"{x:.1f}"


def fit_scale(paper, clip, S):
    """קנה המידה שיתקבל בהדפסה אם הדף יותאם לגיליון (אותו חישוב כמו draw_sheet, בלי לצייר)."""
    wmm, hmm = sheet_mm(paper, clip)
    aw = (wmm - 2 * MARGIN_MM) / 25.4 * 72.0
    ah = (hmm - 2 * MARGIN_MM - FOOTER_MM) / 25.4 * 72.0
    ratio = min(aw / clip.width, ah / clip.height)
    return S / ratio


def sheet_mm(paper, clip):
    w, h = PAPER_MM[paper]
    return (h, w) if clip.width > clip.height else (w, h)


def draw_sheet(p, area_w, area_h, res, doc, pno, clip, bw, overlay, S, fname, when, target=None):
    """מצייר גיליון אחד בתוך אזור ההדפסה (פיקסלים של ההתקן). מחזיר (קנ"מ ההדפסה, האם נחתך).
    target = קנ"מ הדפסה קבוע (למשל 100 ל-1:100); None = התאמה לגיליון."""
    px_mm = res / 25.4
    foot = FOOTER_MM * px_mm
    draw_h = area_h - foot
    cut = False
    if target:
        fit = (S / target) * res / 72.0                       # גודל אמיתי לפי קנ"מ השרטוט
        vw, vh = area_w / fit, draw_h / fit
        if clip.width > vw + 0.5 or clip.height > vh + 0.5:   # גדול מהגיליון – מדפיסים את המרכז
            cut = True
            cx, cy = (clip.x0 + clip.x1) / 2, (clip.y0 + clip.y1) / 2
            w2, h2 = min(clip.width, vw) / 2, min(clip.height, vh) / 2
            clip = pymupdf.Rect(cx - w2, cy - h2, cx + w2, cy + h2)
    else:
        fit = min(area_w / clip.width, draw_h / clip.height)      # פיקסל התקן לנקודת PDF
    scale = min(fit, MAX_DPI / 72.0)
    page = doc[pno]
    if bw:
        pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), clip=clip,
                              colorspace=pymupdf.csGRAY, alpha=False)
        data = pix.samples.translate(_BW_LUT)
        img = QImage(data, pix.width, pix.height, pix.stride, QImage.Format_Grayscale8)
    else:
        pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), clip=clip, alpha=False)
        data = pix.samples
        img = QImage(data, pix.width, pix.height, pix.stride, QImage.Format_RGB888)
    w, h = clip.width * fit, clip.height * fit
    tgt = QRectF((area_w - w) / 2, (draw_h - h) / 2, w, h)
    p.save()
    p.setRenderHint(QPainter.SmoothPixmapTransform, True)
    p.drawImage(tgt, img)
    if overlay is not None:
        p.setClipRect(tgt)
        p.translate(tgt.x() - clip.x0 * fit, tgt.y() - clip.y0 * fit)
        p.scale(fit, fit)
        p.setRenderHint(QPainter.Antialiasing, True)
        overlay(p, pno)
    p.restore()

    # קנ"מ בהדפסה: יחס בין גודל ההדפסה לגודל הדף המקורי
    ratio = fit * 72.0 / res
    printed = S / ratio
    p.save()
    pen = QPen(QColor(110, 110, 110))
    pen.setWidthF(max(1.0, 0.2 * px_mm))
    p.setPen(pen)
    y_line = area_h - foot + 1.2 * px_mm
    p.drawLine(QPointF(0, y_line), QPointF(area_w, y_line))
    f = QFont("Arial")
    f.setPixelSize(max(6, int(2.3 * px_mm)))
    p.setFont(f)
    p.setPen(QColor(40, 40, 40))
    box = QRectF(0, y_line + 0.6 * px_mm, area_w, foot - 1.8 * px_mm)
    p.setLayoutDirection(Qt.RightToLeft)
    p.drawText(box, Qt.AlignAbsolute | Qt.AlignRight | Qt.AlignVCenter, fname)
    p.drawText(box, Qt.AlignHCenter | Qt.AlignVCenter,
               f"קנ\"מ בהדפסה \u202a1:{_fmt_scale(printed)}\u202c   (קנ\"מ השרטוט \u202a1:{_fmt_scale(S)}\u202c)")
    p.drawText(box, Qt.AlignAbsolute | Qt.AlignLeft | Qt.AlignVCenter, f"הודפס \u202a{when}\u202c")
    p.restore()
    return printed, cut


OTHER = "other"

DLG_STYLE = """
QDialog#printdlg { background: #ffffff; }
QFrame#side { background: #ffffff; border-left: 1px solid #d5d9de; }
QLabel#dlgTitle { color: #1f2328; font-size: 15pt; font-weight: 700; }
QLabel#fld { color: #5f6670; font-size: 9pt; font-weight: 600; padding: 0; }
QFrame#tblock { background: #ffffff; border: 1.5px solid #1f2328; }
QFrame#tbHead { background: #1f2328; }
QLabel#tbHeadTxt { color: #ffffff; font-size: 9pt; font-weight: 600; }
QLabel#tbValue { color: #c8202f; font-size: 30pt; font-weight: 700; }
QLabel#tbSub { color: #1f2328; font-size: 9.5pt; }
QFrame#tbRule { background: #1f2328; max-height: 1px; min-height: 1px; }
QLabel#tbWarn { color: #c8202f; font-size: 9pt; }
QFrame#canvas { background: #e4e7eb; }
QLabel#navLbl { color: #3d434b; font-size: 9.5pt; }
QPushButton#navBtn { background: #ffffff; color: #1f2328; border: 1px solid #c4c9d0; border-radius: 4px;
                     min-height: 28px; min-width: 34px; font-size: 11pt; padding: 0 8px; }
QPushButton#navBtn:hover { background: #f2f4f7; }
QPushButton#navBtn:disabled { color: #b3b8bf; border-color: #dfe2e6; }
QPushButton#primaryBtn { min-height: 38px; font-size: 11pt; }
QPushButton#plainBtn { min-height: 38px; }
QPushButton#fitBtn { background: #ffffff; color: #1f2328; border: 1px solid #c4c9d0; border-radius: 4px;
                     min-height: 44px; padding: 2px 12px; font-size: 10pt; text-align: right; }
QPushButton#fitBtn:hover { background: #f4f5f7; border-color: #9aa1ab; }
QPushButton#fitBtn:checked { background: #fdeef0; color: #a31724; border: 2px solid #c8202f; font-weight: 600; }
QComboBox, QLineEdit, QSpinBox { min-height: 32px; max-height: 32px; padding: 0 8px; }
"""


def _with_shadow(pm):
    """הגיליון בתצוגה המקדימה עם צל רך, כמו דף שמונח על שולחן."""
    d = 8
    out = QPixmap(pm.width() + 2 * d, pm.height() + 2 * d)
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setPen(Qt.NoPen)
    for k in range(d, 0, -1):
        p.setBrush(QColor(20, 30, 45, int(5 + 3 * (d - k))))
        p.drawRoundedRect(QRectF(d - k + 1, d - k + 3, pm.width() + 2 * k - 2, pm.height() + 2 * k - 2), k, k)
    p.drawPixmap(d, d, pm)
    p.setPen(QColor(190, 196, 204))
    p.setBrush(Qt.NoBrush)
    p.drawRect(QRectF(d - 0.5, d - 0.5, pm.width(), pm.height()))
    p.end()
    return out


def _combo_style():
    """תפריטים נפתחים: חץ ברור בצד שמאל, הטקסט מימין, ורשימה נוחה לבחירה."""
    import tempfile
    path = os.path.join(tempfile.gettempdir(), brand.TMP + "-arrow.png")
    if not os.path.exists(path):
        pm = QPixmap(20, 12)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        pen = QPen(QColor("#5f6670"), 2.2)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.drawPolyline([QPointF(5, 3.5), QPointF(10, 8.5), QPointF(15, 3.5)])
        p.end()
        pm.save(path)
    u = path.replace("\\", "/")
    return f"""
QComboBox {{ padding: 0 12px 0 32px; }}
QComboBox:hover {{ border-color: #9aa1ab; }}
QComboBox:focus {{ border-color: #c8202f; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right; width: 30px; border: none; }}
QComboBox::down-arrow {{ image: url("{u}"); width: 10px; height: 6px; }}
QComboBox QAbstractItemView {{ border: 1px solid #c4c9d0; selection-background-color: #c8202f;
    selection-color: #ffffff; outline: 0; padding: 4px; }}
QComboBox QAbstractItemView::item {{ min-height: 28px; padding: 0 10px; }}
"""


class _Combo(QComboBox):
    """תפריט נפתח שהטקסט שלו מיושר לימין גם בחלון מימין לשמאל (ב-Qt הוא נצמד לשמאל)."""

    def __init__(self, *a):
        super().__init__(*a)
        from PySide6.QtWidgets import QStyledItemDelegate
        self.setItemDelegate(QStyledItemDelegate(self))     # מכבד יישור לימין ואת עיצוב הפריטים
        self.view().setLayoutDirection(Qt.RightToLeft)       # גם הרשימה שנפתחת מימין לשמאל

    def showPopup(self):
        al = Qt.AlignAbsolute | Qt.AlignRight | Qt.AlignVCenter
        for i in range(self.count()):
            self.setItemData(i, al, Qt.TextAlignmentRole)
        super().showPopup()

    def paintEvent(self, ev):
        from PySide6.QtWidgets import QStylePainter, QStyleOptionComboBox, QStyle
        p = QStylePainter(self)
        opt = QStyleOptionComboBox()
        self.initStyleOption(opt)
        txt = opt.currentText
        opt.currentText = ""
        p.drawComplexControl(QStyle.CC_ComboBox, opt)
        r = self.style().subControlRect(QStyle.CC_ComboBox, opt, QStyle.SC_ComboBoxEditField, self)
        p.setPen(self.palette().color(self.palette().ColorRole.Text if self.isEnabled() else self.palette().ColorRole.PlaceholderText))
        p.drawText(r.adjusted(2, 0, -2, 0), Qt.AlignAbsolute | Qt.AlignRight | Qt.AlignVCenter,
                   self.fontMetrics().elidedText(txt, Qt.ElideRight, r.width() - 4))


class PrintDialog(QDialog):
    def __init__(self, main):
        from PySide6.QtWidgets import QLineEdit, QFrame, QGridLayout
        super().__init__(main)
        self.main = main
        self.view = main.view
        self.setObjectName("printdlg")
        self.setWindowTitle("הדפסה")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setStyleSheet(DLG_STYLE + _combo_style())
        self.window_job = None
        self._cache = {}
        self.sheet = 0
        st = QSettings(*brand.ORG)
        n = len(self.view.sizes)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ----- פאנל ההגדרות (מימין)
        side = QFrame()
        side.setObjectName("side")
        side.setFixedWidth(330)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(22, 18, 22, 18)
        sl.setSpacing(0)
        root.addWidget(side)

        t = QLabel("הדפסה")
        t.setObjectName("dlgTitle")
        sl.addWidget(t)
        sl.addSpacing(14)

        # בלוק כותרת בסגנון גיליון שרטוט: קנה המידה שיודפס בפועל
        tb = QFrame()
        tb.setObjectName("tblock")
        tl = QVBoxLayout(tb)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(0)
        head = QFrame()
        head.setObjectName("tbHead")
        hl = QHBoxLayout(head)
        hl.setContentsMargins(10, 4, 10, 4)
        ht = QLabel("קנה מידה בהדפסה")
        ht.setObjectName("tbHeadTxt")
        hl.addWidget(ht)
        tl.addWidget(head)
        self.tb_value = QLabel("—")
        self.tb_value.setObjectName("tbValue")
        self.tb_value.setAlignment(Qt.AlignCenter)
        self.tb_value.setLayoutDirection(Qt.LeftToRight)
        self.tb_value.setContentsMargins(0, 6, 0, 4)
        tl.addWidget(self.tb_value)
        rule = QFrame()
        rule.setObjectName("tbRule")
        tl.addWidget(rule)
        self.tb_sub = QLabel("")
        self.tb_sub.setObjectName("tbSub")
        self.tb_sub.setAlignment(Qt.AlignCenter)
        self.tb_sub.setContentsMargins(8, 5, 8, 6)
        self.tb_sub.setWordWrap(True)
        tl.addWidget(self.tb_sub)
        sl.addWidget(tb)
        self.info = QLabel("")
        self.info.setObjectName("tbWarn")
        self.info.setWordWrap(True)
        self.info.setContentsMargins(0, 6, 0, 0)
        sl.addWidget(self.info)
        sl.addSpacing(12)

        def field(title, w):
            lb = QLabel(title)
            lb.setObjectName("fld")
            sl.addWidget(lb)
            sl.addSpacing(4)
            sl.addWidget(w)
            sl.addSpacing(12)
            return w

        def combo(items, tips=None):
            box = _Combo()
            for key, text in items:
                box.addItem(text, key)
                if tips and tips.get(key):
                    box.setItemData(box.count() - 1, tips[key], Qt.ToolTipRole)
            return box

        self.printer_box = _Combo()
        names = QPrinterInfo.availablePrinterNames()
        default = QPrinterInfo.defaultPrinterName()
        self.printer_box.addItems(names or ["(לא נמצאה מדפסת)"])
        last = st.value("pr_printer", default)
        if last in names:
            self.printer_box.setCurrentText(last)
        elif default in names:
            self.printer_box.setCurrentText(default)
        field("מדפסת", self.printer_box)

        # מה להדפיס + שדה עמודים באותה שורה
        self.g_range = combo(RANGES, {
            "all": f"כל {n} הגיליונות בקובץ", "page": "העמוד שמוצג כעת",
            "pages": "מקלידים עמודים: טווח במקף (2-5) ועמודים בודדים בפסיק (1,3,7)",
            "screen": "בדיוק מה שרואים כרגע בחלון",
            "window": "החלון ייסגר לרגע — גוררים מלבן על השרטוט"})
        self.g_range.setItemText(0, f"כל הגיליונות ({n})")
        self.pages_edit = QLineEdit("")
        self.pages_edit.setPlaceholderText("1-3,5")
        self.pages_edit.setToolTip(f"עמודים להדפסה מתוך {n}: טווח במקף (2-5), עמודים בודדים בפסיק (1,3,7), "
                                   "או שילוב (1-3,6,9-12)")
        self.pages_edit.setFixedWidth(96)
        self.pages_edit.setAlignment(Qt.AlignCenter)
        self.pages_edit.setLayoutDirection(Qt.LeftToRight)
        rw = QWidget()
        rl = QHBoxLayout(rw)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(6)
        rl.addWidget(self.g_range, 1)
        rl.addWidget(self.pages_edit)
        field("מה להדפיס", rw)

        # גיליון וצבע זה לצד זה
        self.g_paper = combo(PAPERS)
        self.g_color = combo(COLORS, {"bw": "קווים צבעוניים בהירים יודפסו כהים"})
        pw = QWidget()
        pg = QGridLayout(pw)
        pg.setContentsMargins(0, 0, 0, 0)
        pg.setHorizontalSpacing(10)
        pg.setVerticalSpacing(4)
        for c, (title, w) in enumerate((("גיליון", self.g_paper), ("צבע", self.g_color))):
            lb = QLabel(title)
            lb.setObjectName("fld")
            pg.addWidget(lb, 0, c)
            pg.addWidget(w, 1, c)
        sl.addWidget(pw)
        sl.addSpacing(12)

        # קנ"מ הדפסה: רשימה קבועה + "קנ"מ אחר" עם שדה הקלדה
        self.g_scale = _Combo()
        for s in PRINT_SCALES:
            self.g_scale.addItem(s, s)
        self.g_scale.addItem("קנ\"מ אחר…", OTHER)
        self.g_scale.setMaxVisibleItems(len(PRINT_SCALES) + 1)
        self.g_scale.setToolTip("התאמה לגיליון – כל דף מוגדל או מוקטן למלוא הגיליון, וקנה המידה שמתקבל מוצג למעלה.\n"
                                "קנ\"מ קבוע (למשל 1:100) – מודפס בגודל אמיתי לפי קנ\"מ השרטוט.")
        self.scale_edit = QLineEdit("")
        self.scale_edit.setPlaceholderText("1:75")
        self.scale_edit.setFixedWidth(96)
        self.scale_edit.setAlignment(Qt.AlignCenter)
        self.scale_edit.setLayoutDirection(Qt.LeftToRight)
        # כפתור בולט: התאמה לגיליון, ובו קנה המידה שיתקבל (מתעדכן לפי הגיליון והדף)
        self.fit_btn = QPushButton("התאמה לגיליון")
        self.fit_btn.setObjectName("fitBtn")
        self.fit_btn.setCheckable(True)
        self.fit_btn.setCursor(Qt.PointingHandCursor)
        self.fit_btn.setToolTip("כל דף מוגדל או מוקטן למלוא הגיליון. בכפתור רשום איזה קנה מידה יתקבל בהדפסה.")
        self.fit_btn.clicked.connect(lambda: (self.g_scale.setCurrentIndex(0), self.fit_btn.setChecked(True)))
        sw = QWidget()
        swl = QHBoxLayout(sw)
        swl.setContentsMargins(0, 0, 0, 0)
        swl.setSpacing(6)
        swl.addWidget(self.g_scale, 1)
        swl.addWidget(self.scale_edit)
        lb = QLabel("קנ\"מ הדפסה")
        lb.setObjectName("fld")
        sl.addWidget(lb)
        sl.addSpacing(4)
        sl.addWidget(self.fit_btn)
        sl.addSpacing(6)
        sl.addWidget(sw)
        sl.addSpacing(12)

        self.copies = QSpinBox()
        self.copies.setRange(1, 99)
        self.copies.setFixedWidth(80)
        self.copies.setAlignment(Qt.AlignCenter)
        self.copies.setToolTip("מספר עותקים (אפשר להקליד או לגלול)")
        self.copies.setButtonSymbols(QSpinBox.NoButtons)
        cw = QWidget()
        cl = QHBoxLayout(cw)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.addWidget(self.copies)
        cl.addStretch(1)
        field("עותקים", cw)

        sl.addStretch(1)
        self.ok = QPushButton("הדפסה")
        self.ok.setObjectName("primaryBtn")
        self.ok.setDefault(True)
        self.ok.setEnabled(bool(names))
        cancel = QPushButton("ביטול")
        cancel.setObjectName("plainBtn")
        bl = QHBoxLayout()
        bl.setSpacing(8)
        bl.addWidget(self.ok, 1)
        bl.addWidget(cancel)
        sl.addLayout(bl)
        cancel.clicked.connect(self.reject)
        self.ok.clicked.connect(self._print)

        # ----- תצוגה מקדימה (משמאל): הגיליון על משטח אפור
        canvas = QFrame()
        canvas.setObjectName("canvas")
        cv = QVBoxLayout(canvas)
        cv.setContentsMargins(20, 20, 20, 12)
        cv.setSpacing(10)
        self.pv = QLabel()
        self.pv.setAlignment(Qt.AlignCenter)
        self.pv.setMinimumSize(300, 300)
        self.pv.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.pv.installEventFilter(self)          # גלגלת על הגיליון מעבירה בין גיליונות
        self.pv.setStyleSheet("background: transparent; color:#5f6670; font-size:11pt;")
        cv.addWidget(self.pv, 1)
        nav = QHBoxLayout()
        self.prev_b = QPushButton("›")
        self.next_b = QPushButton("‹")
        self.prev_b.setToolTip("הגיליון הקודם")
        self.next_b.setToolTip("הגיליון הבא")
        for b in (self.prev_b, self.next_b):
            b.setObjectName("navBtn")
        self.nav_lbl = QLabel("")
        self.nav_lbl.setObjectName("navLbl")
        self.nav_lbl.setAlignment(Qt.AlignCenter)
        self.nav_lbl.setMinimumWidth(130)
        nav.addStretch(1)
        nav.addWidget(self.prev_b)
        nav.addWidget(self.nav_lbl)
        nav.addWidget(self.next_b)
        nav.addStretch(1)
        cv.addLayout(nav)
        root.addWidget(canvas, 1)
        self.prev_b.clicked.connect(lambda: self._go(-1))
        self.next_b.clicked.connect(lambda: self._go(1))

        # ברירות מחדל בכל פתיחה: כל הגיליונות, A4, שחור-לבן, כל דף מותאם לגיליון
        self._set_range("all")
        self.g_paper.setCurrentIndex(self.g_paper.findData("A4"))
        self.g_color.setCurrentIndex(self.g_color.findData("bw"))
        self.g_scale.setCurrentIndex(0)

        self.timer = QTimer(self, singleShot=True, interval=60)
        self.timer.timeout.connect(self._render_preview)
        for g in (self.g_paper, self.g_color, self.g_scale):
            g.currentIndexChanged.connect(lambda *_: self._changed())
        self.g_scale.activated.connect(self._scale_clicked)
        self.scale_edit.textChanged.connect(lambda *_: self._changed())
        self.pages_edit.textChanged.connect(lambda *_: self._changed())
        self.g_range.activated.connect(self._range_clicked)
        r = main.geometry()
        self.resize(int(r.width() * 0.92), int(r.height() * 0.92))
        self._changed()

    # ----- options
    def opts(self):
        def k(g):
            return g.currentData()
        t = self.scale_edit.text().strip() if self.g_scale.currentData() == OTHER else self.g_scale.currentData()
        tgt = parse_scale(t) if t != FIT else None
        return {"range": k(self.g_range), "paper": k(self.g_paper), "color": k(self.g_color),
                "printer": self.printer_box.currentText(), "copies": self.copies.value(),
                "scale": t if tgt else FIT, "target": tgt}

    def jobs(self):
        v = self.view
        o = self.opts()
        cur = max(0, v._cur_page)
        if o["range"] == "all":
            return [(i, v.doc[i].rect) for i in range(len(v.sizes))]
        if o["range"] == "page":
            return [(cur, v.doc[cur].rect)]
        if o["range"] == "pages":
            sel = parse_pages(self.pages_edit.text(), len(v.sizes))
            return [(i, v.doc[i].rect) for i in sel] if sel else []
        if o["range"] == "screen":
            sc = v.screen_clip()
            return [sc] if sc else []
        return [self.window_job] if self.window_job else []

    def _set_range(self, key):
        i = self.g_range.findData(key)
        if i >= 0:
            self.g_range.setCurrentIndex(i)

    def _scale_clicked(self, idx):
        if self.g_scale.itemData(idx) == OTHER:
            self.scale_edit.setFocus()
            self.scale_edit.selectAll()

    def _range_clicked(self, idx):
        if self.g_range.itemData(idx) == "window":
            QTimer.singleShot(0, self._pick_window)
        else:
            self._changed()
            if self.g_range.itemData(idx) == "pages":
                self.pages_edit.setFocus()
                self.pages_edit.selectAll()

    def _pick_window(self):
        """מסתיר את החלון, נותן לגרור מלבן על השרטוט, וחוזר עם התצוגה המקדימה."""
        v = self.view
        loop = QEventLoop()
        got = []

        def on_region(i, clip):
            got.append((i, clip))
            loop.quit()

        v.region_selected.connect(on_region)
        v.select_cancelled.connect(loop.quit)
        self.hide()
        self.main.statusBar().showMessage("גררו מלבן סביב האזור להדפסה  (Esc לביטול)")
        self.main.activateWindow()
        v.start_select()
        v.setFocus()
        loop.exec()
        v.region_selected.disconnect(on_region)
        v.select_cancelled.disconnect(loop.quit)
        self.main.statusBar().clearMessage()
        if got:
            self.window_job = got[0]
        elif not self.window_job:
            self._set_range("page")
        self.show()
        self.raise_()
        self.activateWindow()
        self._changed()

    def _changed(self):
        self.pages_edit.setVisible(self.g_range.currentData() == "pages")
        self.scale_edit.setVisible(self.g_scale.currentData() == OTHER)
        self.fit_btn.setChecked(self.g_scale.currentData() == FIT)
        self.sheet = 0
        self.timer.start()

    def _go(self, d):
        n = len(self.jobs())
        self.sheet = max(0, min(n - 1, self.sheet + d))
        self.timer.start()

    def eventFilter(self, obj, ev):
        if obj is self.pv and ev.type() == QEvent.Wheel:
            self.wheelEvent(ev)
            return True
        return super().eventFilter(obj, ev)

    def wheelEvent(self, ev):
        """גלגלת העכבר על התצוגה המקדימה: למטה – הגיליון הבא, למעלה – הקודם (תפריטים ושדות מקבלים את הגלגלת בעצמם)."""
        self._wheel = getattr(self, "_wheel", 0) + ev.angleDelta().y()
        steps = int(self._wheel / 120)
        if steps:
            self._wheel -= steps * 120
            old = self.sheet
            self._go(-steps)
            if self.sheet != old:
                self._render_preview()       # מיד, בלי לחכות לטיימר – גלילה רציפה מרגישה חלקה
        ev.accept()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.timer.start()

    # ----- preview
    def _render_preview(self):
        jobs = self.jobs()
        n = len(jobs)
        self.sheet = max(0, min(self.sheet, n - 1))
        self.prev_b.setEnabled(self.sheet > 0)
        self.next_b.setEnabled(self.sheet < n - 1)
        self.nav_lbl.setText(f"גיליון {self.sheet + 1} מתוך {n}" if n else "")
        self.ok.setText(f"הדפסה ({n} גיליונות)" if n > 1 else "הדפסה")
        if not n:
            self.pv.setPixmap(QPixmap())
            self.pv.setText("מקלידים עמודים להדפסה, למשל 1-3,5" if self.g_range.currentData() == "pages"
                            else "לא נבחר אזור להדפסה")
            self.info.setText("")
            self.tb_value.setText("—")
            self.tb_sub.setText("")
            self.fit_btn.setText("התאמה לגיליון")
            self.g_scale.setItemText(0, FIT)
            return
        o = self.opts()
        pno, clip = jobs[self.sheet]
        fs = f"1:{_fmt_scale(fit_scale(o['paper'], clip, self.view.scale_of(pno)))}"
        self.fit_btn.setText(f"התאמה לגיליון {o['paper']}\nיתקבל \u202a{fs}\u202c")
        self.g_scale.setItemText(0, f"{FIT}  (\u202a{fs}\u202c)")
        wmm, hmm = sheet_mm(o["paper"], clip)
        aw, ah = max(100, self.pv.width() - 24), max(100, self.pv.height() - 24)
        res = min(aw / (wmm / 25.4), ah / (hmm / 25.4))
        key = (pno, tuple(clip), o["paper"], o["color"], round(res), self.view.overlay_version, o["target"])
        hit = self._cache.get(key)
        if hit is None:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                W, H = int(wmm / 25.4 * res), int(hmm / 25.4 * res)
                img = QImage(W, H, QImage.Format_RGB32)
                img.fill(Qt.white)
                p = QPainter(img)
                p.setRenderHint(QPainter.Antialiasing, True)
                m = MARGIN_MM / 25.4 * res
                p.translate(m, m)
                printed, cut = draw_sheet(p, W - 2 * m, H - 2 * m, res, self.view.doc, pno, clip,
                                          o["color"] == "bw", self.main._print_overlay,
                                          self.view.scale_of(pno), self._fname(), self._when(), o["target"])
                p.end()
                if len(self._cache) > 12:
                    self._cache.clear()
                hit = (QPixmap.fromImage(img), printed, cut)
                self._cache[key] = hit
            finally:
                QApplication.restoreOverrideCursor()
        self.pv.setText("")
        self.pv.setPixmap(_with_shadow(hit[0]))
        self.tb_value.setText(f"1:{_fmt_scale(hit[1])}")
        how = "מותאם לגיליון" if o["target"] is None else "קנ\"מ קבוע"
        self.tb_sub.setText(f"{how}, גיליון {o['paper']} {'לרוחב' if wmm > hmm else 'לאורך'}\n"
                            f"קנ\"מ השרטוט \u202a1:{_fmt_scale(self.view.scale_of(pno))}\u202c")
        self.info.setText("השרטוט גדול מהגיליון בקנ\"מ הזה, ויודפס רק החלק המרכזי שלו. "
                          "אפשר לבחור גיליון גדול יותר, קנ\"מ קטן יותר או חלון." if hit[2] else "")

    def _fname(self):
        return os.path.basename(self.view.path or "")

    @staticmethod
    def _when():
        return datetime.datetime.now().strftime("%d/%m/%Y %H:%M")

    # ----- print
    def save(self):
        o = self.opts()
        st = QSettings(*brand.ORG)
        st.setValue("pr_printer", o["printer"])      # שאר ההגדרות חוזרות לברירת המחדל בכל פתיחה

    def _print(self):
        jobs = self.jobs()
        if not jobs:
            return
        self.save()
        o = self.opts()
        printer = QPrinter(QPrinter.HighResolution)
        printer.setPrinterName(o["printer"])
        if print_jobs(self, self.view, jobs, o, self._fname(), self._when(),
                      self.main._print_overlay, printer):
            self.accept()


def print_jobs(parent, view, jobs, opts, fname, when, overlay, printer):
    doc = view.doc
    printer.setDocName(fname)
    printer.setCopyCount(opts["copies"])
    bw = opts["color"] == "bw"
    printer.setColorMode(QPrinter.GrayScale if bw else QPrinter.Color)
    size = QPageSize(QPageSize.A3 if opts["paper"] == "A3" else QPageSize.A4)

    def orient(clip):
        return QPageLayout.Landscape if clip.width > clip.height else QPageLayout.Portrait

    printer.setPageLayout(QPageLayout(size, orient(jobs[0][1]),
                                      QMarginsF(MARGIN_MM, MARGIN_MM, MARGIN_MM, MARGIN_MM),
                                      QPageLayout.Millimeter))
    prog = QProgressDialog("מכין להדפסה…", "ביטול", 0, len(jobs), parent)
    prog.setWindowTitle("הדפסה")
    prog.setWindowModality(Qt.WindowModal)
    prog.setMinimumDuration(400)
    painter = QPainter()
    if not painter.begin(printer):
        QMessageBox.warning(parent, "הדפסה", "לא ניתן להתחיל הדפסה במדפסת שנבחרה.")
        return False
    try:
        for n, (pno, clip) in enumerate(jobs):
            if prog.wasCanceled():
                printer.abort()
                return False
            prog.setValue(n)
            prog.setLabelText(f"מדפיס {n + 1} מתוך {len(jobs)}")
            QApplication.processEvents()
            if n > 0:
                printer.setPageOrientation(orient(clip))
                printer.newPage()
            res = printer.resolution()
            area = printer.pageLayout().paintRectPixels(res)
            draw_sheet(painter, area.width(), area.height(), res, doc, pno, clip, bw,
                       overlay, view.scale_of(pno), fname, when, opts.get("target"))
        prog.setValue(len(jobs))
    finally:
        painter.end()
    return True
