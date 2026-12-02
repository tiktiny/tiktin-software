# -*- coding: utf-8 -*-
"""מסמך הישיבה: פרק 1 – תקציר (החלטות, משימות, לוח זמנים, נושאים), פרק 2 – התמלול המלא
עם מילות המפתח מודגשות באדום. נשמר לוורד (נבנה ישירות, בלי ספריות נוספות) ול-PDF (מנוע Qt)."""
import datetime
import html
import os
import re
import struct
import zipfile
from xml.sax.saxutils import escape

import topics

RED, DARK, MUTED, LINE, HEAD, NOTE = "C8202F", "1F2328", "5F6670", "CFD4DA", "F3F4F6", "FFF8E6"
FIRM = "טיקטין תכנון חשמל בע״מ"
DOC_TITLE = "סיכום ותמלול ישיבה"
MAX_ITEMS = 6          # כמה שורות לכל רשימה בתקציר
HEB = "א-ת"


# ---------------------------------------------------------------- ניקוי וחלוקה למשפטים
def clean(text):
    """מסיר סימני כיווניות שהמודל מוסיף ומקפים של החלפת דובר, ומאחד רווחים."""
    text = re.sub("[‎‏‪-‮⁦-⁩]", "", text)
    text = re.sub(r"(^|\s)-(?=\S)", r"\1", text)
    return re.sub(r"\s+", " ", text).strip()


def _sentences(text, limit=220):
    """מחלק פסקה למשפטים; משפט ארוך מדי מחולק בפסיקים."""
    out = []
    for s in re.split(r"(?<=[.?!])\s+", text):
        s = s.strip()
        while len(s) > limit:
            cut = s.rfind(", ", 0, limit)
            if cut < 40:
                cut = s.rfind(" ", 0, limit)
            if cut < 40:
                break
            out.append(s[:cut + 1].strip())
            s = s[cut + 1:].strip()
        if s:
            out.append(s)
    return out


def _cue(words):
    return re.compile("(?<![%s])[ושהכ]?(?:%s)" % (HEB, "|".join(words)))


DECIDE = _cue(["הוחלט", "החלטנו", "מחליטים", "החלטה", "סוכם", "סיכמנו", "מסכמים", "מאשרים", "אישרנו",
               "מאושר", "ניישר קו", "הולכים על", "נלך על", "נשאר עם"])
DECIDE_WEAK = _cue(["סגרנו", "נסגור", "סגור", "סיכום", "מקובל", "מסכים", "מסכימים", "הנחיה", "בסדר גמור"])
NEGATED = re.compile(r"(?<![א-ת])(?:לא|עוד לא|טרם) (?:\S+ )?[ושה]?(?:סגר|הוחלט|סוכם|סיכמ|אישר|החלט)")
TASK = _cue(["צריך ל", "צריכים ל", "צריכה ל", "חייבים ל", "חייב ל", "תוציאו", "תוציא", "נוציא", "תעביר",
             "תעבירו", "נעביר", "תשלח", "תשלחו", "אשלח", "נשלח", "אבדוק", "תבדוק", "תבדקו", "נבדוק", "נבקש",
             "תבקש", "תכין", "תכינו", "נכין", "תעשה", "תעשו", "אחראי", "באחריות", "לבדוק", "לתקן", "לעדכן",
             "לשלוח", "להעביר", "להכין", "לתאם", "תתאם", "נתאם", "פרוטוקול"])
WHEN = re.compile(
    r"(?<![\d.])\d{1,2}[./]\d{1,2}[./]\d{2,4}(?!\.?\d)"                       # 15.12.2026
    r"|(?:(?<![א-ת])עד |(?<![א-ת])[בל]-?|(?<![א-ת])ה-)\d{1,2}[./]\d{1,2}(?!\.?\d)"   # עד 15.12, ב-15/12
    r"|(?<![א-ת])[בעוה]?(?:יום|ביום) (?:ראשון|שני|שלישי|רביעי|חמישי|שישי)"
    r"|(?<![א-ת])[ועד]{0,2}(?:מחר|מחרתיים|השבוע|בשבוע הבא|שבוע הבא|בחודש הבא|חודש הבא|סוף השבוע|סוף החודש)"
    r"|(?<![א-ת])עד (?:סוף|יום|ה-?\d|תחילת|אמצע)"
    r"|(?<![א-ת])בעוד (?:\S+ )?(?:יום|ימים|יומיים|שבוע|שבועיים|שבועות|חודש|חודשיים|חודשים|שנה)"
    r"|(?<![א-ת])[בלו]?(?:ינואר|פברואר|מרץ|אפריל|יוני|יולי|אוגוסט|ספטמבר|אוקטובר|נובמבר|דצמבר)(?![א-ת])"
    r"|לוח זמנים|לוחות זמנים|לו\"ז|דדליין|תאריך|מועד|אבן דרך")


# ---------------------------------------------------------------- התקציר
def _keyword_patterns(categories):
    """תבנית אחת לכל מילת מפתח – כדי לספור אילו מילים עלו בכל נושא."""
    return [(name, [(w, topics._pattern([w])) for w in words]) for name, words in categories]


def keyword_regex(categories):
    words = [w for _name, ws in categories for w in ws]
    return topics._pattern(words) if words else None


def _pick(candidates, used):
    """בוחר את המשפטים עם הציון הגבוה, בלי כפילויות, ומחזיר אותם לפי סדר הישיבה."""
    best = []
    for score, start, text in sorted(candidates, key=lambda c: (-c[0], c[1])):
        key = text[:60]
        if key in used:
            continue
        used.add(key)
        best.append((start, text))
        if len(best) >= MAX_ITEMS:
            break
    return sorted(best)


def summarize(paragraphs, categories):
    """תקציר אוטומטי מתוך התמלול (במחשב עצמו, בלי בינה מלאכותית בענן):
    משפטים עם לשון החלטה, משימה או מועד, וספירת מילות המפתח בכל נושא."""
    kw = keyword_regex(categories)
    sched_words = set()
    for name, words in categories:
        if "זמנים" in name or "כללי" in name:
            sched_words.update(words)
    sched_kw = topics._pattern(sorted(sched_words)) if sched_words else None
    decide, task, when = [], [], []
    for start, _end, text in paragraphs:
        for s in _sentences(clean(text)):
            if len(s) < 20:
                continue
            hits = len(kw.findall(s)) if kw else 0
            fit = 1 if 40 <= len(s) <= 200 else 0
            t = len(TASK.findall(s))
            w = len(WHEN.findall(s)) + (len(sched_kw.findall(s)) if sched_kw else 0)
            d = 0 if NEGATED.search(s) else 3 * len(DECIDE.findall(s)) + len(DECIDE_WEAK.findall(s))
            if d >= 3 or (d and hits):      # מילה חלשה ("נסגור") נחשבת רק כשהיא נוגעת לאחד הנושאים
                decide.append((d + t + hits + fit - (2 if len(s) > 200 else 0), start, s))
            if w:
                when.append((3 * w + hits + fit, start, s))
            if t and hits:          # משימה – רק כשהיא נוגעת לאחד הנושאים
                task.append((2 * t + hits + fit, start, s))
    used = set()
    summary = {"decisions": _pick(decide, used), "schedule": _pick(when, used), "tasks": _pick(task, used)}

    groups = topics.classify([(s, e, clean(t)) for s, e, t in paragraphs], categories)
    lines = []
    for name, pats in _keyword_patterns(categories):
        counts = []
        for word, pat in pats:
            n = sum(len(pat.findall(clean(t))) for _s, _e, t in paragraphs)
            if n:
                counts.append((n, word))
        total = sum(n for n, _w in counts)
        minutes = sum(max(0.0, e - s) for s, e, _t in groups.get(name, [])) / 60
        if total:
            top = ", ".join(w for _n, w in sorted(counts, key=lambda c: -c[0])[:6])
            time_text = " · כ-%d דקות דיון" % round(minutes) if minutes >= 1 else ""
            lines.append((name, "%d אזכורים%s · עיקר הדברים: %s" % (total, time_text, top)))
        else:
            lines.append((name, "לא עלה בישיבה"))
    summary["topics"] = lines
    return summary


def build(paragraphs, categories, title="", when=""):
    """מכין את כל תוכן המסמך. paragraphs = רשימה של (התחלה, סוף, טקסט)."""
    paragraphs = [(s, e, clean(t)) for s, e, t in paragraphs if clean(t)]
    length = paragraphs[-1][1] if paragraphs else 0
    return {
        "title": DOC_TITLE,
        # "תמלול ישיבה – 2026-12-02 09-15" -> "תמלול ישיבה – 02.12.2026 בשעה 09:15" (סדר תקין מימין לשמאל)
        "subtitle": re.sub(r"\d{4}-\d\d-\d\d(?: \d\d-\d\d)?", lambda m: meeting_date(m.group(0)), title),
        "date": when or datetime.date.today().strftime("%d.%m.%Y"),
        "made": datetime.date.today().strftime("%d.%m.%Y"),
        "length": "%d דקות" % max(1, round(length / 60)) if paragraphs else "–",
        "paragraphs": paragraphs,
        "summary": summarize(paragraphs, categories),
        "keywords": keyword_regex(categories),
    }


def stamp(seconds):
    seconds = int(seconds)
    return "%02d:%02d:%02d" % (seconds // 3600, seconds % 3600 // 60, seconds % 60)


def marked(text, kw):
    """מחלק טקסט לחלקים: (טקסט, האם מילת מפתח)."""
    if kw is None:
        return [(text, False)]
    out, pos = [], 0
    for m in kw.finditer(text):
        if m.start() > pos:
            out.append((text[pos:m.start()], False))
        out.append((m.group(0), True))
        pos = m.end()
    if pos < len(text):
        out.append((text[pos:], False))
    return out


SUMMARY_PARTS = (("decisions", "החלטות וסיכומים", "לא זוהו החלטות מפורשות."),
                 ("schedule", "לוח זמנים ומועדים", "לא הוזכרו מועדים."),
                 ("tasks", "משימות לביצוע", "לא זוהו משימות."))
NOTE_TEXT = ("התקציר הופק אוטומטית מתוך התמלול, לפי לשון הדברים ולפי מילות המפתח של הנושאים. "
             "כדאי לעבור עליו לפני שמפיצים אותו.")


# ---------------------------------------------------------------- וורד
_NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
       'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
       'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
       'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
       'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"')
_XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
PAGE_W, MARGIN = 11906, 850
BODY_W = PAGE_W - 2 * MARGIN


def _rpr(size=19, bold=False, color=DARK):
    return ('<w:rPr><w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Arial"/>%s<w:color w:val="%s"/>'
            '<w:sz w:val="%d"/><w:szCs w:val="%d"/><w:rtl/><w:lang w:val="he-IL" w:bidi="he-IL"/></w:rPr>'
            % ("<w:b/><w:bCs/>" if bold else "", color, size, size))


def _r(text, size=19, bold=False, color=DARK):
    return '<w:r>%s<w:t xml:space="preserve">%s</w:t></w:r>' % (_rpr(size, bold, color), escape(text))


def _field(code, size, color):
    rp = _rpr(size, False, color)
    return ('<w:r>%s<w:fldChar w:fldCharType="begin"/></w:r><w:r>%s<w:instrText xml:space="preserve"> %s </w:instrText></w:r>'
            '<w:r>%s<w:fldChar w:fldCharType="separate"/></w:r><w:r>%s<w:t>1</w:t></w:r>'
            '<w:r>%s<w:fldChar w:fldCharType="end"/></w:r>') % (rp, rp, code, rp, rp, rp)


def _p(runs, before=0, after=60, line=None, keep=False, align=None, border=None):
    ppr = ("<w:keepNext/>" if keep else "")
    if border:
        ppr += '<w:pBdr><w:bottom w:val="single" w:sz="18" w:space="1" w:color="%s"/></w:pBdr>' % border
    ppr += '<w:bidi/><w:spacing w:before="%d" w:after="%d"%s/>' % (
        before, after, ' w:line="%d" w:lineRule="auto"' % line if line else "")
    if align:
        ppr += '<w:jc w:val="%s"/>' % align
    return "<w:p><w:pPr>%s</w:pPr>%s</w:p>" % (ppr, "".join(runs))


def _tc(content, width, fill=None, borders=True):
    b = ('<w:top w:val="single" w:sz="4" w:color="{0}"/><w:left w:val="single" w:sz="4" w:color="{0}"/>'
         '<w:bottom w:val="single" w:sz="4" w:color="{0}"/><w:right w:val="single" w:sz="4" w:color="{0}"/>'
         ).format(LINE) if borders else ('<w:top w:val="nil"/><w:left w:val="nil"/><w:bottom w:val="nil"/>'
                                         '<w:right w:val="nil"/>')
    shd = '<w:shd w:val="clear" w:color="auto" w:fill="%s"/>' % fill if fill else ""
    return ('<w:tc><w:tcPr><w:tcW w:w="%d" w:type="dxa"/><w:tcBorders>%s</w:tcBorders>%s'
            '<w:tcMar><w:top w:w="50" w:type="dxa"/><w:left w:w="80" w:type="dxa"/><w:bottom w:w="50" w:type="dxa"/>'
            '<w:right w:w="80" w:type="dxa"/></w:tcMar><w:vAlign w:val="center"/></w:tcPr>%s</w:tc>'
            % (width, b, shd, content))


def _tbl(rows, widths):
    grid = "".join('<w:gridCol w:w="%d"/>' % w for w in widths)
    return ('<w:tbl><w:tblPr><w:bidiVisual/><w:tblW w:w="%d" w:type="dxa"/><w:tblLayout w:type="fixed"/></w:tblPr>'
            '<w:tblGrid>%s</w:tblGrid>%s</w:tbl>' % (sum(widths), grid,
                                                      "".join("<w:tr>%s</w:tr>" % r for r in rows)))


def _png_size(data):
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", data[16:24])
    return 300, 130


def _logo_run(data, width_cm=3.2):
    w, h = _png_size(data)
    cx = int(width_cm * 360000)
    cy = int(cx * h / w)
    return ('<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="%d" cy="%d"/>'
            '<wp:docPr id="1" name="logo"/><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            '<pic:pic><pic:nvPicPr><pic:cNvPr id="1" name="logo.png"/><pic:cNvPicPr/></pic:nvPicPr>'
            '<pic:blipFill><a:blip r:embed="rIdLogo"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
            '<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="%d" cy="%d"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/>'
            '</a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r>'
            % (cx, cy, cx, cy))


def _section(number, title):
    return _p([_r("%d. " % number, 26, True, RED), _r(title, 26, True)], before=240, after=100, keep=True)


def _sub(title):
    return _p([_r(title, 21, True)], before=140, after=50, keep=True)


def _bullet(start, text, kw):
    runs = [_r("• ", 19), _r(stamp(start) + "  ", 16, False, MUTED)]
    runs += [_r(t, 19, k, RED if k else DARK) for t, k in marked(text, kw)]
    return _p(runs, after=50, line=290)


def save_docx(path, doc, logo=b""):
    kw = doc["keywords"]
    s = doc["summary"]
    body = [_section(1, "תקציר הישיבה")]
    half = BODY_W * 2 // 5
    kv = [("תאריך הישיבה", doc["date"]), ("אורך ההקלטה", doc["length"])]
    body.append(_tbl(["%s%s" % (_tc(_p([_r(k, 19, False, MUTED)], after=0), half, HEAD),
                                _tc(_p([_r(v, 19, True)], after=0), BODY_W - half)) for k, v in kv],
                     [half, BODY_W - half]))
    for key, title, empty in SUMMARY_PARTS:
        body.append(_sub(title))
        body += [_bullet(st, t, kw) for st, t in s[key]] or [_p([_r(empty, 19, False, MUTED)])]
    body.append(_sub("הנושאים שעלו"))
    for name, text in s["topics"]:
        body.append(_p([_r("• ", 19), _r(name + ": ", 19, True), _r(text, 19)], after=50, line=290))
    body.append(_p([], after=40))
    body.append(_tbl([_tc(_p([_r(NOTE_TEXT, 17)], after=20), BODY_W, NOTE)], [BODY_W]))
    body.append(_section(2, "התמלול המלא"))
    body.append(_p([_r("מילות המפתח של הנושאים ", 17, False, MUTED), _r("מודגשות באדום", 17, True, RED),
                    _r(". המספר שלפני כל פסקה הוא הזמן בהקלטה.", 17, False, MUTED)], after=120))
    for start, _end, text in doc["paragraphs"]:
        runs = [_r(stamp(start) + "   ", 16, False, MUTED)]
        runs += [_r(t, 19, k, RED if k else DARK) for t, k in marked(text, kw)]
        body.append(_p(runs, after=110, line=300))

    sect = ('<w:sectPr><w:headerReference w:type="default" r:id="rIdHeader"/>'
            '<w:footerReference w:type="default" r:id="rIdFooter"/><w:pgSz w:w="11906" w:h="16838"/>'
            '<w:pgMar w:top="1700" w:right="%d" w:bottom="1000" w:left="%d" w:header="400" w:footer="400" w:gutter="0"/>'
            '<w:bidi/></w:sectPr>' % (MARGIN, MARGIN))
    document = '%s<w:document %s><w:body>%s%s</w:body></w:document>' % (_XML, _NS, "".join(body), sect)

    widths = [BODY_W * 20 // 100, BODY_W * 56 // 100]
    widths.append(BODY_W - sum(widths))
    head_cells = [
        _tc(_p([_logo_run(logo)] if logo else [], after=0), widths[0], borders=False),
        _tc(_p([_r(doc["title"], 26, True)], after=0) + _p([_r(doc["subtitle"], 16, False, MUTED)], after=0),
            widths[1], borders=False),
        _tc(_p([_r("תאריך: " + doc["date"], 16, False, MUTED)], after=0, align="end"), widths[2], borders=False),
    ]
    header = '%s<w:hdr %s>%s%s</w:hdr>' % (_XML, _NS, _tbl(["".join(head_cells)], widths),
                                           _p([], after=0, border=RED))
    foot = [_r("%s · הופק %s · עמוד " % (FIRM, doc["made"]), 16, False, MUTED), _field("PAGE", 16, MUTED),
            _r(" מתוך ", 16, False, MUTED), _field("NUMPAGES", 16, MUTED)]
    footer = '%s<w:ftr %s>%s</w:ftr>' % (_XML, _NS, _p(foot, after=0))
    styles = (_XML + '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
              '<w:docDefaults><w:rPrDefault>' + _rpr() + '</w:rPrDefault><w:pPrDefault><w:pPr><w:bidi/>'
              '<w:spacing w:after="60"/></w:pPr></w:pPrDefault></w:docDefaults>'
              '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
              '</w:styles>')
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
    doc_rels = (_XML + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rIdStyles" Type="%sstyles" Target="styles.xml"/>'
                '<Relationship Id="rIdHeader" Type="%sheader" Target="header1.xml"/>'
                '<Relationship Id="rIdFooter" Type="%sfooter" Target="footer1.xml"/></Relationships>'
                % (rel, rel, rel))
    head_rels = (_XML + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">%s'
                 '</Relationships>' % ('<Relationship Id="rIdLogo" Type="%simage" Target="media/logo.png"/>' % rel
                                       if logo else ""))
    types = (_XML + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/>'
             '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
             '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
             '<Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/>'
             '<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>'
             '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
             '</Types>')
    root_rels = (_XML + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                 '<Relationship Id="rId1" Type="%sofficeDocument" Target="word/document.xml"/>'
                 '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" '
                 'Target="docProps/core.xml"/></Relationships>' % rel)
    core = (_XML + '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>%s</dc:title><dc:creator>%s</dc:creator>'
            '<dc:language>he-IL</dc:language></cp:coreProperties>' % (escape(doc["title"] + " – " + doc["subtitle"]),
                                                                     escape(FIRM)))
    tmp = path + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", types)
        z.writestr("_rels/.rels", root_rels)
        z.writestr("docProps/core.xml", core)
        z.writestr("word/document.xml", document)
        z.writestr("word/styles.xml", styles)
        z.writestr("word/header1.xml", header)
        z.writestr("word/footer1.xml", footer)
        z.writestr("word/_rels/document.xml.rels", doc_rels)
        z.writestr("word/_rels/header1.xml.rels", head_rels)
        if logo:
            z.writestr("word/media/logo.png", logo)
    os.replace(tmp, path)       # אם הקובץ פתוח בוורד – שגיאה ברורה, והקובץ הישן לא נפגע


# ---------------------------------------------------------------- PDF
def to_html(doc):
    """גוף המסמך (בלי הכותרת העליונה והתחתונה, שמצוירות בכל עמוד בנפרד)."""
    kw = doc["keywords"]
    s = doc["summary"]
    e = html.escape
    p = '<p dir="rtl" align="right" style="margin:0 0 %dpx 0; line-height:%d%%;">%s</p>'

    def text_html(text):
        return "".join('<b><span style="color:#%s">%s</span></b>' % (RED, e(t)) if k else e(t)
                       for t, k in marked(text, kw))

    def section(n, title):
        return ('<p dir="rtl" align="right" style="margin:14px 0 6px 0; font-size:13pt; font-weight:700;">'
                '<span style="color:#%s">%d. </span>%s</p>' % (RED, n, e(title)))

    def sub(title):
        return ('<p dir="rtl" align="right" style="margin:9px 0 3px 0; font-size:10.5pt; font-weight:700;">%s</p>'
                % e(title))

    def stamp_html(start):
        return '<span style="color:#%s; font-size:8pt;">%s</span>&nbsp;&nbsp;' % (MUTED, stamp(start))

    out = ['<body style="font-family:Arial; font-size:9.5pt; color:#%s;">' % DARK, section(1, "תקציר הישיבה")]
    out.append(p % (4, 130, '<span style="color:#%s">תאריך הישיבה:</span> <b>%s</b>&nbsp;&nbsp;&nbsp;·&nbsp;&nbsp;&nbsp;'
                    '<span style="color:#%s">אורך ההקלטה:</span> <b>%s</b>'
                    % (MUTED, e(doc["date"]), MUTED, e(doc["length"]))))
    for key, title, empty in SUMMARY_PARTS:
        out.append(sub(title))
        if not s[key]:
            out.append(p % (3, 140, '<span style="color:#%s">%s</span>' % (MUTED, e(empty))))
        for st, t in s[key]:
            out.append(p % (3, 140, "•&nbsp;" + stamp_html(st) + text_html(t)))
    out.append(sub("הנושאים שעלו"))
    for name, text in s["topics"]:
        out.append(p % (3, 140, "•&nbsp;<b>%s:</b> %s" % (e(name), e(text))))
    out.append('<table width="100%%" cellpadding="6" style="margin-top:8px; background-color:#%s;"><tr><td>'
               '<p dir="rtl" align="right" style="font-size:8.5pt;">%s</p></td></tr></table>' % (NOTE, e(NOTE_TEXT)))
    out.append(section(2, "התמלול המלא"))
    out.append(p % (8, 130, '<span style="color:#%s; font-size:8.5pt;">מילות המפתח של הנושאים '
                    '<b><span style="color:#%s">מודגשות באדום</span></b>. המספר שלפני כל פסקה הוא הזמן בהקלטה.'
                    '</span>' % (MUTED, RED)))
    for start, _end, text in doc["paragraphs"]:
        out.append(p % (7, 150, stamp_html(start) + text_html(text)))
    out.append("</body>")
    return "".join(out)


def save_pdf(path, doc, logo=b""):
    """PDF אמיתי (טקסט שאפשר לחפש ולהעתיק), עם לוגו, כותרת וקו אדום בראש כל עמוד ומספור עמודים בתחתית."""
    from PySide6.QtCore import QMarginsF, QRectF, QSizeF, Qt
    from PySide6.QtGui import (QColor, QFont, QImage, QPageLayout, QPageSize, QPainter, QPdfWriter, QPen,
                               QTextDocument, QTextOption)
    tmp = path + ".tmp"
    writer = QPdfWriter(tmp)
    writer.setPageSize(QPageSize(QPageSize.A4))
    writer.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Millimeter)
    writer.setResolution(300)
    writer.setTitle(doc["title"] + " – " + doc["subtitle"])
    writer.setCreator(FIRM)
    mm = 300 / 25.4
    page_w, page_h = writer.width(), writer.height()
    left = right = 15 * mm
    top, bottom = 31 * mm, 17 * mm
    cw, ch = page_w - left - right, page_h - top - bottom

    td = QTextDocument()
    td.documentLayout().setPaintDevice(writer)
    td.setDocumentMargin(0)
    td.setDefaultFont(QFont("Arial", 9))
    opt = QTextOption()
    opt.setTextDirection(Qt.RightToLeft)
    opt.setAlignment(Qt.AlignRight)
    opt.setWrapMode(QTextOption.WordWrap)
    td.setDefaultTextOption(opt)
    td.setHtml(to_html(doc))
    td.setPageSize(QSizeF(cw, ch))
    pages = td.pageCount()

    image = QImage()
    if logo:
        image.loadFromData(logo)
    rtl = QTextOption(Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter)
    rtl.setTextDirection(Qt.RightToLeft)
    ltr_side = QTextOption(Qt.AlignLeft | Qt.AlignAbsolute | Qt.AlignVCenter)
    ltr_side.setTextDirection(Qt.RightToLeft)

    painter = QPainter(writer)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    try:
        for i in range(pages):
            if i:
                writer.newPage()
            # ראש העמוד: לוגו מימין, כותרת וכותרת משנה, תאריך משמאל, קו אדום
            logo_w = 0
            if not image.isNull():
                logo_h = 13 * mm
                logo_w = logo_h * image.width() / image.height()
                painter.drawImage(QRectF(page_w - right - logo_w, 8 * mm, logo_w, logo_h), image)
            text_right = page_w - right - logo_w - 5 * mm
            painter.setPen(QColor("#" + DARK))
            painter.setFont(QFont("Arial", 13, QFont.Bold))
            painter.drawText(QRectF(left + 45 * mm, 8 * mm, text_right - left - 45 * mm, 7 * mm), doc["title"], rtl)
            painter.setPen(QColor("#" + MUTED))
            painter.setFont(QFont("Arial", 8))
            painter.drawText(QRectF(left + 45 * mm, 15.5 * mm, text_right - left - 45 * mm, 5 * mm),
                             doc["subtitle"], rtl)
            painter.drawText(QRectF(left, 8 * mm, 45 * mm, 7 * mm), "תאריך: " + doc["date"], ltr_side)
            painter.setPen(QPen(QColor("#" + RED), 0.6 * mm))
            painter.drawLine(int(left), int(24 * mm), int(page_w - right), int(24 * mm))
            # תחתית העמוד
            painter.setPen(QColor("#" + MUTED))
            painter.setFont(QFont("Arial", 7.5))
            painter.drawText(QRectF(left, page_h - 12 * mm, cw, 5 * mm),
                             "%s · הופק %s · עמוד %d מתוך %d" % (FIRM, doc["made"], i + 1, pages), rtl)
            # גוף העמוד
            painter.save()
            painter.translate(left, top - i * ch)
            td.drawContents(painter, QRectF(0, i * ch, cw, ch))
            painter.restore()
    finally:
        painter.end()
    os.replace(tmp, path)


# ---------------------------------------------------------------- טעינת תמלול שמור (קובץ txt של התוכנה)
STAMP_LINE = re.compile(r"^\[(\d\d):(\d\d):(\d\d)\]$")


def load_text(path, full_title):
    """קורא קובץ תמלול שהתוכנה שמרה ומחזיר (כותרת, פסקאות) מתוך פרק התמלול המלא."""
    with open(path, encoding="utf-8-sig") as f:
        lines = [ln.replace("‏", "").strip() for ln in f.read().splitlines()]
    title = next((ln for ln in lines if ln and not ln.startswith("=")), "")
    has_full = full_title in lines
    if has_full:
        lines = lines[lines.index(full_title) + 1:]
    items, i = [], 0
    while i < len(lines):
        m = STAMP_LINE.match(lines[i])
        if m and i + 1 < len(lines) and lines[i + 1]:
            h, mi, s = (int(x) for x in m.groups())
            items.append((h * 3600 + mi * 60 + s, lines[i + 1]))
            i += 2
        else:
            i += 1
    if not has_full:                # בלי פרק מלא – מאחדים את כל הפרקים לפי הזמן
        items = sorted(set(items))
    paragraphs = []
    for k, (start, text) in enumerate(items):
        end = items[k + 1][0] if k + 1 < len(items) else start + max(2, len(text) / 12)
        paragraphs.append((start, min(end, start + max(2, len(text) / 8)), text))
    return title, paragraphs


def meeting_date(*names):
    """תאריך ושעת הישיבה מתוך שם תיקיית ההקלטה (2026-12-02 09-15), אם יש."""
    for name in names:
        m = re.search(r"(\d{4})-(\d\d)-(\d\d)(?: (\d\d)-(\d\d))?", name or "")
        if m:
            y, mo, d, hh, mi = m.groups()
            return "%s.%s.%s" % (d, mo, y) + (" בשעה %s:%s" % (hh, mi) if hh else "")
    return ""
