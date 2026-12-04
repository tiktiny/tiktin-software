# פתיחת קובצי DWFx: המרה ל-PDF. נטען רק כשפותחים קובץ כזה, וההמרה רצה בתהליך רקע – התוכנה לא מואטת.
# קובץ DWFx הוא חבילת XPS, ומנוע ה-PDF יודע לקרוא אותה. הבעיה היחידה היא עברית בקבצים שמקורם ברוויט:
# הגופן שבחבילה (אריאל מקוצץ) לא כולל אותיות עבריות, והטקסט רשום בסדר הקלדה ולא בסדר תצוגה – ולכן יוצאים ריבועים.
# התיקון: לפני הפתיחה מחליפים לריצות העבריות את הגופן בגופן מהמחשב שכולל עברית, והופכים אותן לסדר תצוגה.
# קובץ DWF קלאסי (שרטוט W2D) עדיין לא נתמך.
import os
import re
import zipfile

HEB = re.compile("[\u0590-\u05ff]")
_LTR_RUN = re.compile(r"[0-9A-Za-z][0-9A-Za-z.,:/\-+%]*[0-9A-Za-z]|[0-9A-Za-z]")
_GLYPHS = re.compile(r"<Glyphs\b[^>]*>")
_USTR = re.compile(r'UnicodeString="([^"]*)"')
_FURI = re.compile(r'FontUri="([^"]*)"')
FIX_NAME = "tiktin-heb%s.ttf"


def kind(path):
    """'xps' – DWFx שאפשר להמיר; 'w2d' – DWF קלאסי (לא נתמך עדיין); None – לא קובץ DWF תקין."""
    try:
        with zipfile.ZipFile(path) as z:
            names = [n.lower() for n in z.namelist()]
    except Exception:
        return None
    if any(n.endswith(".fpage") for n in names):
        return "xps"
    if any(n.endswith(".w2d") for n in names):
        return "w2d"
    return None


def _visual(s):
    """סדר הקלדה → סדר תצוגה לשורה עברית: הופכים את השורה, ומחזירים מספרים ומילים לועזיות לכיוונם."""
    return _LTR_RUN.sub(lambda m: m.group(0)[::-1], s[::-1])


def _deobfuscate(name, data):
    """גופן odttf: 32 הבתים הראשונים מוצפנים במזהה שבשם הקובץ."""
    hx = re.sub(r"[^0-9a-fA-F]", "", os.path.splitext(os.path.basename(name))[0])
    if len(hx) != 32:
        return data
    key = bytes.fromhex(hx)
    b = bytearray(data)
    for j in range(min(32, len(b))):
        b[j] ^= key[15 - j % 16]
    return bytes(b)


def _system_font(bold):
    root = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Fonts")
    for n in (("arialbd.ttf", "tahomabd.ttf") if bold else ()) + ("arial.ttf", "tahoma.ttf", "david.ttf"):
        p = os.path.join(root, n)
        if os.path.exists(p):
            with open(p, "rb") as f:
                return f.read()
    return None


def fix_package(src, dst, force=()):
    """כותב עותק של החבילה שבו העברית מוצגת. מחזיר כמה ריצות טקסט תוקנו (0 = אין צורך, dst לא נכתב).
    force: נתיבי גופנים (באותיות קטנות) שמוחלפים כולם בגופן מהמחשב – גופנים שהמנוע לא מסוגל להטמיע ב-PDF."""
    import html
    import posixpath
    import pymupdf
    zi = zipfile.ZipFile(src)
    names = zi.namelist()
    lower = {n.lower(): n for n in names}
    fonts = {}                  # נתיב גופן בחבילה -> (חסרה בו עברית, מודגש)

    def font_info(path):
        if path not in fonts:
            lacks, bold = False, False
            try:
                real = lower.get(path.lower())
                data = zi.read(real)
                if real.lower().endswith(".odttf"):
                    data = _deobfuscate(real, data)
                ft = pymupdf.Font(fontbuffer=data)
                lacks = not ft.has_glyph(0x5D0)
                bold = "bold" in (ft.name or "").lower()
            except Exception:
                lacks = False       # גופן שלא הצלחנו לקרוא – לא נוגעים
            fonts[path] = (lacks, bold)
        return fonts[path]

    pages, total = {}, 0
    for n in names:
        if not n.lower().endswith(".fpage"):
            continue
        base = posixpath.dirname(n)
        x = zi.read(n).decode("utf-8")
        used = set()

        def rep(m):
            nonlocal total
            g = m.group(0)
            u, fu = _USTR.search(g), _FURI.search(g)
            if not u or not fu or "BidiLevel" in g:
                return g
            t = html.unescape(u.group(1))
            uri = fu.group(1)
            fpath = posixpath.normpath(uri.lstrip("/") if uri.startswith("/") else posixpath.join(base, uri))
            forced = fpath.lower() in force
            heb = bool(HEB.search(t))
            if not heb and not forced:
                return g
            lacks, bold = font_info(fpath)
            if not lacks and not forced:
                return g
            total += 1
            used.add(bold)
            g = g.replace(fu.group(0), 'FontUri="%s"' % (FIX_NAME % ("b" if bold else "")))
            g = re.sub(r'\sIndices="[^"]*"', "", g)
            if heb and lacks:
                g = g.replace(u.group(0), 'UnicodeString="%s"' % html.escape(_visual(t), quote=True))
            return g

        x2 = _GLYPHS.sub(rep, x)
        if used:
            pages[n] = (x2.encode("utf-8"), base, used)
    if not total:
        zi.close()
        return 0
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_STORED) as zo:
        added = set()
        for it in zi.infolist():
            if it.filename in pages:
                data, base, used = pages[it.filename]
                zo.writestr(it.filename, data, zipfile.ZIP_DEFLATED, 1)
                for bold in used:
                    fn = posixpath.join(base, FIX_NAME % ("b" if bold else ""))
                    if fn not in added:
                        fb = _system_font(bold)
                        if fb:
                            zo.writestr(fn, fb, zipfile.ZIP_DEFLATED, 1)
                        added.add(fn)
            else:
                zo.writestr(it, zi.read(it.filename))
    zi.close()
    return total


def _font_paths(src):
    """נתיבי הגופנים שבשימוש בחבילה (אותיות קטנות), מהפחות נפוץ לנפוץ."""
    import posixpath
    count = {}
    with zipfile.ZipFile(src) as z:
        for n in z.namelist():
            if n.lower().endswith(".fpage"):
                base = posixpath.dirname(n)
                for uri in _FURI.findall(z.read(n).decode("utf-8", "replace")):
                    fp = posixpath.normpath(uri.lstrip("/") if uri.startswith("/") else posixpath.join(base, uri)).lower()
                    count[fp] = count.get(fp, 0) + 1
    return sorted(count, key=count.get)


WRITE_OPTS = "compress,compression-effort=20"       # דחיסה מהירה: פי 3 יותר מהר מברירת המחדל, קובץ מעט גדול יותר


def page_weights(src):
    """משקל יחסי לכל עמוד (לחישוב אחוזים וזמן שנותר): גודל תיאור העמוד ועוד התמונות שבו."""
    import posixpath
    out = []
    with zipfile.ZipFile(src) as z:
        size = {n.lower(): z.getinfo(n).file_size for n in z.namelist()}
        for n in z.namelist():
            if not n.lower().endswith(".fpage"):
                continue
            base = posixpath.dirname(n)
            x = z.read(n).decode("utf-8", "replace")
            w = len(x)
            for uri in set(re.findall(r'ImageSource="([^"]*)"', x)):
                uri = uri.split("}")[-1].strip()
                fp = posixpath.normpath(uri.lstrip("/") if uri.startswith("/") else posixpath.join(base, uri)).lower()
                if fp.endswith(".png") and fp in size:
                    try:        # תמונת PNG נפרסת ונדחסת מחדש: המשקל לפי מספר הפיקסלים, לא לפי גודל הקובץ
                        import struct
                        real = next(k for k in z.namelist() if k.lower() == fp)
                        with z.open(real) as fh:
                            hd = fh.read(24)
                        pw, ph = struct.unpack(">II", hd[16:24])
                        w += pw * ph
                        continue
                    except Exception:
                        pass
                w += 3 * size.get(fp, 0)
            out.append(max(w, 1))
    return out


def _write_pdf(xps, dst, on_page):
    """ממיר עמוד אחר עמוד (מהיר בהרבה מהמרה של המסמך כולו) ומדווח אחרי כל עמוד."""
    import pymupdf
    m = pymupdf.mupdf
    doc = pymupdf.open(xps, filetype="xps")
    wr = pymupdf.DocumentWriter(dst, WRITE_OPTS)
    try:
        for i in range(doc.page_count):
            pg = doc[i]
            dev = wr.begin_page(pg.rect)
            m.fz_run_page(pg.this, getattr(dev, "this", dev), m.FzMatrix(), m.FzCookie())
            wr.end_page()
            on_page(i)
        n = doc.page_count
    finally:
        try:
            wr.close()
        finally:
            doc.close()
    return n


def job_main(src, dst, xps, conn):
    """תהליך הרקע של פתיחת DWFx. שולח לפי הסדר:
    ("xps", נתיב, משקלי עמודים) – עותק מתוקן שאפשר להציג מיד;  ("page", i) – עמוד הומר;
    ("restart",) – ההמרה מתחילה מחדש עם גופן חלופי;  ("ok", עמודים, תיקונים) או ("err", הודעה)."""
    import shutil
    part = dst + ".part"

    def clean():
        try:
            if os.path.exists(part):
                os.remove(part)
        except OSError:
            pass

    try:
        try:
            fixed = fix_package(src, xps)
        except Exception:
            fixed = 0
        if not fixed:
            shutil.copyfile(src, xps)
        try:
            weights = page_weights(xps)
        except Exception:
            weights = []
        conn.send(("xps", xps, weights))
        cur = xps
        tries = [()]
        k = 0
        while True:
            try:
                n = _write_pdf(cur, part, lambda i: conn.send(("page", i)))
                break
            except Exception as e:
                if "substitute font" not in str(e):
                    raise
                # גופן שהמנוע לא מסוגל להטמיע ב-PDF (למשל גופני SHX של רוויט): מחליפים גופן אחד בכל פעם
                if k == 0:
                    fonts = _font_paths(src)
                    tries = [(f,) for f in fonts] + [tuple(fonts[:j]) for j in range(2, len(fonts) + 1)]
                if k >= len(tries):
                    raise
                cur = xps + ".conv.xps"
                if not fix_package(src, cur, tries[k]):
                    shutil.copyfile(src, cur)
                k += 1
                clean()
                conn.send(("restart",))
        os.replace(part, dst)
        try:
            if cur != xps and os.path.exists(cur):
                os.remove(cur)
        except OSError:
            pass
        conn.send(("ok", n, fixed))
    except Exception as e:  # noqa
        clean()
        try:
            conn.send(("err", str(e)[:300]))
        except Exception:
            pass
