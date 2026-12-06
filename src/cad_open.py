# פתיחת שרטוטי אוטוקד: DXF ישירות, DWG דרך ממיר הקבצים החינמי של ODA (מותקן בנפרד), ו-DWF ישן דרך w2d_open.
# הקובץ נטען רק כשפותחים שרטוט כזה, וכל העבודה הכבדה רצה בתהליך רקע – הצפיין הרגיל לא מואט.
# את קריאת השרטוט עושה הספרייה החופשית ezdxf; את ה-PDF כותבים כאן ישירות (זרם ציור אחד לעמוד),
# כי כותב ה-PDF המובנה של הספרייה איטי פי 30 ויותר.
import multiprocessing as mp
import os
import sys
import time

CAD_EXT = (".dxf", ".dwg")
MARK = "tiktin-cad"                 # סימון בקובץ ה-PDF: ממנו הומר, כדי לפתוח מיד בפעם הבאה
A0 = (1189.0, 841.0)
SCALES = (1, 2, 5, 10, 20, 25, 50, 100, 125, 200, 250, 500, 1000, 1250, 2000, 2500, 5000, 10000, 20000, 50000)
UNIT_MM = {1: 25.4, 2: 304.8, 4: 1.0, 5: 10.0, 6: 1000.0}       # $INSUNITS -> מ"מ ליחידת שרטוט
PT = 72.0 / 25.4
MARGIN = 8.0                        # שוליים במ"מ


def _extra_path():
    """לבדיקות פיתוח בלבד: תיקיית ספריות נוספת (בהתקנה הרגילה הספריות כבר בתוך התוכנה)."""
    p = os.environ.get("TIKTIN_EXTRA_SP")
    if p and p not in sys.path:
        sys.path.insert(0, p)


# ---------------------------------------------------------------- ממיר ODA (לקובצי DWG)
def oda_path():
    """הנתיב של ODAFileConverter.exe, או None אם הוא לא מותקן."""
    import glob
    found = []
    for env in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)"):
        root = os.environ.get(env)
        if root:
            found += glob.glob(os.path.join(root, "ODA", "*", "ODAFileConverter.exe"))
    if not found:
        return None
    return sorted(set(found), key=lambda p: os.path.getmtime(p))[-1]


def dwg_to_dxf(src, work):
    """ממיר DWG ל-DXF בתיקיית עבודה זמנית. מחזיר את נתיב ה-DXF. הממיר עובד על תיקייה שלמה, ולכן הקובץ מועתק
    לתיקייה משלו בשם פשוט (גם כדי לא להיתקל בשמות בעברית)."""
    import shutil
    import subprocess
    exe = oda_path()
    if not exe:
        raise RuntimeError("ממיר הקבצים של ODA לא מותקן")
    din, dout = os.path.join(work, "in"), os.path.join(work, "out")
    os.makedirs(din, exist_ok=True)
    os.makedirs(dout, exist_ok=True)
    shutil.copyfile(src, os.path.join(din, "drawing.dwg"))
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 0                                  # בלי חלון
    subprocess.run([exe, din, dout, "ACAD2018", "DXF", "0", "1", "*.DWG"], startupinfo=si,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=600,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    out = os.path.join(dout, "drawing.dxf")
    if not os.path.exists(out):
        raise RuntimeError("הממיר של ODA לא הצליח לקרוא את קובץ ה-DWG")
    return out


# ---------------------------------------------------------------- כותב PDF מהיר
class PdfSink:
    """אוסף את הציור (ביחידות השרטוט) ובסוף כותב עמוד PDF אחד. משמש גם את קורא ה-DWF הישן.
    למהירות: כל הנקודות נשמרות כמערכים, ובסוף מומרות ומעוגלות בבת אחת (ולא רשומה-רשומה)."""

    def __init__(self):
        self.rec = []               # (סוג, צבע, עובי מ"מ, נקודות, פקודות)
        self.images = []            # (PNG, x0, y0, x1, y1)
        self.exact_colors = False   # True: בלי החלפת לבן בשחור ובלי הכהיית צבעים בהירים
        self.affine = None          # (a, b, c, d, e, f): המרה שמופעלת על כל הנקודות לפני הכתיבה
        self._colors = {}
        self._flat = None

    # ----- צבע: על נייר לבן – לבן הופך לשחור, וצבעים בהירים (צהוב) מוכהים כדי שייקראו
    def color(self, c):
        s = self._colors.get(c)
        if s is None:
            try:
                r, g, b = int(c[1:3], 16) / 255.0, int(c[3:5], 16) / 255.0, int(c[5:7], 16) / 255.0
            except Exception:
                r = g = b = 0.0
            lum = 0.0 if self.exact_colors else 0.2126 * r + 0.7152 * g + 0.0722 * b
            if lum > 0.94:
                r = g = b = 0.0
            elif lum > 0.7:
                k = 0.62 / lum
                r, g, b = r * k, g * k, b * k
            s = self._colors[c] = "%.3g %.3g %.3g" % (r, g, b)
        return s

    def stroke(self, verts, codes, color, lw):
        self.rec.append(("S", color, lw, verts, codes))

    def lines(self, arr, color, lw):
        self.rec.append(("L", color, lw, arr, None))

    def clip(self, parts):
        """מכאן והלאה הציור נחתך למצולעים האלה (None = בלי חיתוך)."""
        self.rec.append(("C", "", 0.0, parts, None))

    def fill(self, parts, color, nonzero=False):
        self.rec.append(("F", color, 0.0, parts, nonzero))

    def _flatten(self):
        """כל הנקודות במערך אחד (אחרי ההמרה), עם מיקום ההתחלה של כל חלק, ומספר אזור החיתוך של כל חלק."""
        if self._flat is not None:
            return self._flat
        import numpy as np
        arrs, clips, is_clip = [], [], []
        cid = 0
        for kind, _c, _w, v, _k in self.rec:
            if kind == "C":
                cid += 1
                for a, _cd in (v or ()):
                    arrs.append(a)
                    clips.append(cid)
                    is_clip.append(True)
                if not v:
                    clips_none = True  # noqa
                continue
            if kind == "F":
                for a, _cd in v:
                    arrs.append(a)
                    clips.append(cid)
                    is_clip.append(False)
            else:
                arrs.append(v.reshape(-1, 2) if kind == "L" else v)
                clips.append(cid)
                is_clip.append(False)
        if not arrs:
            self._flat = (np.zeros((0, 2)), np.zeros(0, dtype=np.int64), np.zeros(0, dtype=np.int64),
                          np.zeros(0, dtype=bool), np.zeros(0, dtype=np.int64))
            return self._flat
        lens = np.fromiter((len(a) for a in arrs), dtype=np.int64, count=len(arrs))
        big = np.concatenate(arrs).astype(np.float64, copy=False)
        if self.affine:
            a, b, c, d, e, f = self.affine
            big = np.column_stack([big[:, 0] * a + big[:, 1] * c + e, big[:, 0] * b + big[:, 1] * d + f])
        starts = np.concatenate([[0], np.cumsum(lens)[:-1]])
        self._flat = (big, starts, lens, np.array(is_clip, dtype=bool), np.array(clips, dtype=np.int64))
        return self._flat

    # ----- גבולות: התעלמות מעצמים בודדים שנמצאים רחוק מאוד מהשרטוט (נפוץ בקובצי אוטוקד)
    def bounds(self, robust=True):
        import numpy as np
        big, starts, lens, is_clip, clips = self._flatten()
        ok = lens > 0
        if not ok.any():
            return None
        st = starts[ok]
        lo = np.minimum.reduceat(big, st, axis=0)
        hi = np.maximum.reduceat(big, st, axis=0)
        icl, cl = is_clip[ok], clips[ok]
        if icl.any():
            # מסגרת לכל אזור חיתוך, והגבלת כל חלק למסגרת האזור שלו
            n = int(cl.max()) + 1
            clo = np.full((n, 2), -np.inf)
            chi = np.full((n, 2), np.inf)
            tlo = np.full((n, 2), np.inf)
            thi = np.full((n, 2), -np.inf)
            np.minimum.at(tlo, cl[icl], lo[icl])
            np.maximum.at(thi, cl[icl], hi[icl])
            has = np.isfinite(tlo[:, 0])
            clo[has], chi[has] = tlo[has], thi[has]
            lo, hi, cl = lo[~icl], hi[~icl], cl[~icl]
            lo, hi = np.maximum(lo, clo[cl]), np.minimum(hi, chi[cl])
            keep = (lo <= hi).all(axis=1)
            lo, hi = lo[keep], hi[keep]
        fin = np.isfinite(lo).all(axis=1) & np.isfinite(hi).all(axis=1)
        lo, hi = lo[fin], hi[fin]
        if not len(lo):
            return None
        full = (lo[:, 0].min(), lo[:, 1].min(), hi[:, 0].max(), hi[:, 1].max())
        if robust and len(lo) >= 200:
            cx, cy = (lo[:, 0] + hi[:, 0]) / 2, (lo[:, 1] + hi[:, 1]) / 2
            x0, x1 = np.percentile(cx, [1, 99])
            y0, y1 = np.percentile(cy, [1, 99])
            w, h = max(x1 - x0, 1e-9), max(y1 - y0, 1e-9)
            if (full[2] - full[0]) > 8 * w or (full[3] - full[1]) > 8 * h:
                # שומרים כל עצם שנוגע בסביבה המורחבת של הגרעין
                ex0, ex1, ey0, ey1 = x0 - w, x1 + w, y0 - h, y1 + h
                m = (hi[:, 0] >= ex0) & (lo[:, 0] <= ex1) & (hi[:, 1] >= ey0) & (lo[:, 1] <= ey1)
                big_ = ((hi[:, 0] - lo[:, 0]) > 6 * w) | ((hi[:, 1] - lo[:, 1]) > 6 * h)
                m &= ~big_
                if m.any():
                    return (max(full[0], lo[m, 0].min()), max(full[1], lo[m, 1].min()),
                            min(full[2], hi[m, 0].max()), min(full[3], hi[m, 1].max()))
        return full

    @staticmethod
    def _path(t, codes):
        """נתיב אחד כפקודות PDF. t: רשימת [x, y] אחרי המרה; codes: פקודות ezdxf או None (קו שבור)."""
        out = ["%.2f %.2f m" % (t[0][0], t[0][1])]
        if codes is None:
            out += ["%.2f %.2f l" % (p[0], p[1]) for p in t[1:]]
            return out
        i = 1
        px, py = t[0]
        for c in codes:
            if c == 1:
                px, py = t[i]
                out.append("%.2f %.2f l" % (px, py))
                i += 1
            elif c == 4:
                px, py = t[i]
                out.append("%.2f %.2f m" % (px, py))
                i += 1
            elif c == 3:
                (ax, ay), (bx, by), (ex, ey) = t[i], t[i + 1], t[i + 2]
                out.append("%.2f %.2f %.2f %.2f %.2f %.2f c" % (ax, ay, bx, by, ex, ey))
                px, py = ex, ey
                i += 3
            elif c == 2:
                (qx, qy), (ex, ey) = t[i], t[i + 1]
                out.append("%.2f %.2f %.2f %.2f %.2f %.2f c" % (
                    px + 2 / 3 * (qx - px), py + 2 / 3 * (qy - py), ex + 2 / 3 * (qx - ex), ey + 2 / 3 * (qy - ey),
                    ex, ey))
                px, py = ex, ey
                i += 2
        return out

    def write_page(self, doc, unit_mm=None, fixed_scale=None, max_mm=A0, box=None, want_tf=False, lw_factor=0.5,
                   robust=True, margin=None, lw_units=False):
        """מוסיף למסמך עמוד עם הציור. unit_mm: כמה מ"מ ביחידת שרטוט (None = לא ידוע).
        מחזיר את הקנ"מ שנבחר (1:S) או None. fixed_scale=1 לגיליון נייר (יחידות נייר)."""
        import numpy as np
        import zlib
        b = box or self.bounds(robust)
        if b is None:
            return (None, False, None) if want_tf else (None, False)
        x0, y0, x1, y1 = b
        ew, eh = max(x1 - x0, 1e-9), max(y1 - y0, 1e-9)
        long_mm, short_mm = max(max_mm), min(max_mm)
        scale = None
        if fixed_scale:
            scale = float(fixed_scale)
            k_mm = (unit_mm or 1.0) / scale
            if max(ew, eh) * k_mm > 5000:
                k_mm = 5000.0 / max(ew, eh)
        elif unit_mm:
            for s in SCALES:
                if max(ew, eh) * unit_mm / s <= long_mm and min(ew, eh) * unit_mm / s <= short_mm:
                    scale = float(s)
                    break
            k_mm = unit_mm / scale if scale else min(long_mm / max(ew, eh), short_mm / min(ew, eh))
        else:
            k_mm = min(long_mm / max(ew, eh), short_mm / max(min(ew, eh), 1e-9))
            if min(ew, eh) * k_mm < 100:                # שרטוט צר מאוד: לא פחות מ-10 ס"מ בצד הקצר, עד 5 מטר
                k_mm = min(100.0 / min(ew, eh), 5000.0 / max(ew, eh))
        k = k_mm * PT
        mg = 0.0 if box else (MARGIN if margin is None else margin) * PT
        if lw_units:                                    # עובי הקו נתון ביחידות השרטוט ולא במ"מ
            lw_factor = lw_factor * k_mm
        W, H = ew * k + 2 * mg, eh * k + 2 * mg
        big, starts, lens, _ic, _cl = self._flatten()
        # כל הנקודות מומרות ומעוגלות בבת אחת; ערכים רחוקים מאוד נחתכים כדי שהקובץ לא יתנפח
        lim = 20.0 * max(W, H)
        pts = np.round(np.clip((big - np.array([x0, y0])) * k + mg, -lim, lim), 2).tolist()
        starts, lens = starts.tolist(), lens.tolist()
        pi = 0                                          # מספר החלק הבא במערך השטוח

        def nxt():
            nonlocal pi
            s_ = starts[pi]
            t = pts[s_:s_ + lens[pi]]
            pi += 1
            return t

        _path = self._path
        ops = ["q 1 J 1 j"]
        cs = cf = cw = None
        for kind, color, lw, v, codes in self.rec:
            if kind == "C":
                ops.append("Q q 1 J 1 j")
                cs = cf = cw = None
                if v:
                    n_ = 0
                    for a, cd in v:
                        t = nxt()
                        if len(t) >= 3:
                            ops += _path(t, cd)
                            ops.append("h")
                            n_ += 1
                    if n_:
                        ops.append("W n")
                continue
            col = self.color(color)
            if kind == "F":
                if col != cf:
                    ops.append(col + " rg")
                    cf = col
                for a, cd in v:
                    t = nxt()
                    if len(t) >= 2:
                        ops += _path(t, cd)
                        ops.append("h")
                ops.append("f" if codes else "f*")
                continue
            if col != cs:
                ops.append(col + " RG")
                cs = col
            # עובי הקו מהשרטוט, מוקטן (השרטוט מוקטן לגיליון), בין קו דק מאוד למילימטר
            w = "%.3g" % max(0.1, min(lw * lw_factor, 1.0) * PT)
            if w != cw:
                ops.append(w + " w")
                cw = w
            t = nxt()
            if kind == "L":
                ops += ["%.2f %.2f m %.2f %.2f l" % (t[j][0], t[j][1], t[j + 1][0], t[j + 1][1])
                        for j in range(0, len(t) - 1, 2)]
                ops.append("S")
            elif len(t) >= 2:
                ops += _path(t, codes)
                ops.append("S")
            elif len(t) == 1:
                px, py = t[0]
                ops.append("%.2f %.2f m %.2f %.2f l S" % (px, py, px, py))
        ops.append("Q")
        page = doc.new_page(width=W, height=H)
        xref = doc.get_new_xref()
        doc.update_object(xref, "<<>>")
        # דחיסה מהירה כאן (רמה 3) במקום הדחיסה המרבית של מנוע ה-PDF – פי כמה יותר מהר, קובץ מעט גדול יותר
        doc.update_stream(xref, zlib.compress("\n".join(ops).encode("ascii"), 3), compress=False)
        doc.xref_set_key(xref, "Filter", "/FlateDecode")
        page.set_contents(xref)
        if self.images:
            import pymupdf
            for png, ix0, iy0, ix1, iy1 in self.images:
                try:
                    ax, ay = (ix0 - x0) * k + mg, (iy0 - y0) * k + mg
                    bx, by = (ix1 - x0) * k + mg, (iy1 - y0) * k + mg
                    r = pymupdf.Rect(min(ax, bx), H - max(ay, by), max(ax, bx), H - min(ay, by))
                    if r.width > 1 and r.height > 1:
                        page.insert_image(r, stream=png, keep_proportion=False, overlay=False)
                except Exception:
                    pass
        sc = scale if (unit_mm and not fixed_scale) else None
        if want_tf:
            # (נקודות PDF ליחידת שרטוט, פונקציה: יחידות שרטוט -> נקודה בעמוד כשהראשית למעלה משמאל)
            return sc, True, (k, lambda x, y: ((x - x0) * k + mg, H - ((y - y0) * k + mg)))
        return sc, True


def _make_backend(sink, tick):
    """מתאם בין מנוע הציור של ezdxf לבין PdfSink."""
    import numpy as np
    from ezdxf.addons.drawing.backend import BackendInterface

    class Fast(BackendInterface):
        def configure(self, config):
            pass

        def enter_entity(self, entity, properties):
            tick()

        def exit_entity(self, entity):
            pass

        def set_background(self, color):
            pass

        def clear(self):
            pass

        def finalize(self):
            pass

        def draw_point(self, pos, properties):
            sink.stroke(np.array([[pos.x, pos.y]]), None, properties.color, properties.lineweight)

        def draw_line(self, start, end, properties):
            sink.stroke(np.array([[start.x, start.y], [end.x, end.y]]), None, properties.color,
                        properties.lineweight)

        def draw_solid_lines(self, lines, properties):
            a = np.array([(s.x, s.y, e.x, e.y) for s, e in lines], dtype=float)
            if len(a):
                sink.lines(a, properties.color, properties.lineweight)

        def draw_path(self, path, properties):
            v = path._vertices
            if len(v) >= 2:
                c = path._commands
                sink.stroke(v, None if (c == 1).all() else c.tolist(), properties.color, properties.lineweight)

        def draw_filled_paths(self, paths, properties):
            parts = []
            for p in paths:
                v = p._vertices
                if len(v) >= 2:
                    c = p._commands
                    parts.append((v, None if (c == 1).all() else c.tolist()))
            if parts:
                sink.fill(parts, properties.color)

        def draw_filled_polygon(self, points, properties):
            v = points._vertices
            if len(v) >= 3:
                sink.fill([(v, None)], properties.color)

        def draw_image(self, image_data, properties):
            try:
                import io
                from PIL import Image
                w, h = image_data.image_size()
                m = image_data.transform
                cs = [m.transform((x, y, 0)) for x, y in ((0, 0), (w, 0), (w, h), (0, h))]
                xs, ys = [c[0] for c in cs], [c[1] for c in cs]
                buf = io.BytesIO()
                Image.fromarray(image_data.image).save(buf, "PNG")
                sink.images.append((buf.getvalue(), min(xs), min(ys), max(xs), max(ys)))
            except Exception:
                pass

    return Fast()


# ---------------------------------------------------------------- עברית
# שני סוגי קבצים: (1) עברית רגילה (יוניקוד) בסדר הקלדה – מנוע הציור מצייר משמאל לימין, ולכן הופכים לסדר תצוגה;
# (2) גופני אוטוקד ישנים (dimheb, hebtxt ודומיהם): האותיות רשומות בקידוד DOS (א = 128) וכבר בסדר תצוגה – רק ממפים.
def _dos_table():
    t = {}
    for b in range(0x80, 0x9B):
        heb = chr(0x5D0 + b - 0x80)
        t[chr(b)] = heb
        try:
            t[bytes([b]).decode("cp1252")] = heb
        except Exception:
            pass
    return t


_DOS = _dos_table()
# (3) גופנים שבהם האותיות העבריות יושבות על מקשי המקלדת האנגלית (sivan, miry, techno): "jank" = חשמל.
#     הגופן עצמו מצייר מימין לשמאל, ולכן אחרי המיפוי הופכים את השורה ומיישרים אותה לימין נקודת ההכנסה.
_KEYS = dict(zip("qwertyuiopasdfghjkl;zxcvbnm,./",
                 "/'קראטוןםפשדגכעיחלךףזסבהנמצתץ."))
_KEY_FONTS = ("sivan", "miry", "techno")
_LATIN_FONTS = ("txt", "simplex", "roman", "complex", "italic", "monotxt", "iso", "gdt", "gothic", "script",
                "techn_", "arial", "bold", "symath", "syastro", "symap", "symusic", "symeteo", "amgdt")
_TTF = (".ttf", ".ttc", ".otf")
BS = chr(92)


def _is_heb(s):
    return any(0x590 <= ord(c) <= 0x5FF for c in s)


def _shx_codes(s):
    """%%144 וכדומה: קוד תו ישיר בגופני אוטוקד (144 = נ בקידוד DOS)."""
    if "%%" not in s:
        return s
    import re
    return re.sub(r"%%(1[2-5][0-9])", lambda m: chr(int(m.group(1))), s)


def _fix_line(s, shx):
    """שורת טקסט אחת -> מה שצריך לצייר משמאל לימין."""
    if shx:
        s = _shx_codes(s)
    if shx and any(c in _DOS for c in s):
        return "".join(_DOS.get(c, c) for c in s)          # כבר בסדר תצוגה
    if _is_heb(s):
        import dwf_open
        return dwf_open._visual(s)
    return s


def _fix_texts(doc):
    """מתקן את כל הטקסטים בשרטוט (גם בתוך בלוקים ומידות) לפני הציור."""
    from ezdxf.fonts import fonts
    try:
        fonts.font_manager._fallback_font_name = "arial.ttf"     # גופן שיש בו עברית, לכל גופן שלא נמצא במחשב
    except Exception:
        pass
    shx_style, meas, key_style = {}, {}, {}

    # זיהוי גופן מקלדת לפי הטקסט עצמו: בעברית האותיות הסופיות (ך ם ן = l o i) באות רק בסוף מילה,
    # ובאנגלית l, o, i מופיעות כל הזמן באמצע מילים. סופרים לכל סגנון טקסט בנפרד.
    votes = {}
    for e in doc.entitydb.values():
        try:
            if e.dxftype() in ("TEXT", "ATTRIB"):
                t = e.dxf.get("text", "")
                if t and t.isascii() and any("a" <= c <= "z" for c in t):
                    v = votes.setdefault(e.dxf.get("style", "Standard"), [0, 0])
                    for w in t.split():
                        low = [c for c in w if "a" <= c <= "z"]
                        v[0] += len(low)
                        v[1] += sum(1 for c in w.rstrip(",.;:/'\")(")[:-1] if c in "loi")
        except Exception:
            continue

    def is_keys(e):
        name = e.dxf.get("style", "Standard")
        v = key_style.get(name)
        if v is None:
            st = doc.styles.get(name) if name in doc.styles else None
            f = ((st.dxf.get("font", "") if st is not None else "") or "").lower()
            shx = not f.endswith(_TTF)
            n, mid = votes.get(name, (0, 0))
            v = key_style[name] = shx and (f.startswith(_KEY_FONTS) or (
                n >= 12 and mid <= n * 0.02 and not f.startswith(_LATIN_FONTS)))
        return v

    def to_right(e):
        """טקסט שהגופן המקורי מצייר מימין לשמאל: מתחיל בנקודת ההכנסה ונמשך שמאלה."""
        try:
            if e.dxftype() == "TEXT" and not e.dxf.get("halign", 0) and not e.dxf.get("valign", 0):
                e.dxf.align_point = e.dxf.insert
                e.dxf.halign = 2
        except Exception:
            pass

    def is_shx(e):
        name = e.dxf.get("style", "Standard")
        v = shx_style.get(name)
        if v is None:
            st = doc.styles.get(name) if name in doc.styles else None
            f = (st.dxf.get("font", "") if st is not None else "") or ""
            v = shx_style[name] = not f.lower().endswith(_TTF)
        return v

    def measurer(e):
        name = e.dxf.get("style", "Standard")
        m = meas.get(name)
        if m is None:
            try:
                st = doc.styles.get(name)
                face = fonts.get_font_face(st.dxf.get("font", "arial.ttf") or "arial.ttf")
                m = fonts.make_font(face.filename, 1.0, st.dxf.get("width", 1.0) or 1.0)
            except Exception:
                m = fonts.make_font("arial.ttf", 1.0, 1.0)
            meas[name] = m
        return m

    def esc(t):
        return t.replace(BS, BS + BS).replace("{", BS + "{").replace("}", BS + "}")

    for e in list(doc.entitydb.values()):
        try:
            tp = e.dxftype()
            if tp in ("TEXT", "ATTRIB", "ATTDEF"):
                t = e.dxf.get("text", "")
                if not t:
                    continue
                back = bool(e.dxf.get("text_generation_flag", 0) & 2)
                if is_keys(e) and (back or any(c in _KEYS and c.isalpha() for c in t)):
                    n = "".join(_KEYS.get(c, c) for c in t) if any("a" <= c <= "z" for c in t) else t
                    if any(c in _DOS for c in n):
                        n = "".join(_DOS.get(c, c) for c in n)
                    e.dxf.text = n[::-1]
                    if back:
                        e.dxf.text_generation_flag = e.dxf.text_generation_flag & ~2
                    to_right(e)
                elif back:
                    # טקסט "הפוך" בגופן אחר: מוצג מהסוף להתחלה
                    n = _shx_codes(t) if is_shx(e) else t
                    if is_shx(e) and any(c in _DOS for c in n):
                        n = "".join(_DOS.get(c, c) for c in n)
                    e.dxf.text = n[::-1]
                    e.dxf.text_generation_flag = e.dxf.text_generation_flag & ~2
                    to_right(e)
                elif not t.isascii() or "%%1" in t:
                    n = _fix_line(t, is_shx(e))
                    if n != t:
                        e.dxf.text = n
            elif tp == "MTEXT":
                raw = e.text
                if not raw or raw.isascii():
                    continue
                shx = is_shx(e)
                if not (_is_heb(raw) or (shx and any(c in _DOS for c in raw))):
                    continue
                paras = e.plain_text(split=True)
                width = e.dxf.get("width", 0.0) or 0.0
                h = e.dxf.get("char_height", 1.0) or 1.0
                lines = []
                for para in paras:
                    if width > 0 and para.strip():
                        f = measurer(e)
                        cur = ""
                        for word in para.split(" "):
                            trial = (cur + " " + word) if cur else word
                            if cur and f.text_width(trial) * h > width:
                                lines.append(cur)
                                cur = word
                            else:
                                cur = trial
                        lines.append(cur)
                    else:
                        lines.append(para)
                e.text = (BS + "P").join(esc(_fix_line(ln, shx)) for ln in lines)
                if e.dxf.hasattr("width"):
                    e.dxf.width = 0
        except Exception:
            continue


def render_dxf(dxf, out_pdf, report=lambda f, t="": None):
    """DXF -> PDF. עמוד ראשון: המודל; אחריו כל גיליון נייר שיש בו תוכן של ממש.
    מחזיר רשימה: לכל עמוד הקנ"מ המשוער (או None)."""
    _extra_path()
    import pymupdf
    from ezdxf import recover
    from ezdxf.addons.drawing import Frontend, RenderContext, config
    report(0.02, "קורא את השרטוט")
    doc, _aud = recover.readfile(dxf)
    try:
        _fix_texts(doc)
    except Exception:
        pass
    report(0.30, "מצייר")
    msp = doc.modelspace()
    targets = []
    if len(msp):
        targets.append((msp, True))
    for lay in doc.layouts:
        if lay.name == "Model":
            continue
        if any(e.dxftype() != "VIEWPORT" for e in lay):
            targets.append((lay, False))
    if not targets:
        raise RuntimeError("השרטוט ריק")
    total = sum(len(t[0]) for t in targets) or 1
    done = [0, time.time()]

    def tick():
        done[0] += 1
        if done[0] % 200 == 0 and time.time() - done[1] > 0.2:
            done[1] = time.time()
            report(0.30 + 0.55 * min(1.0, done[0] / total), "מצייר")

    cfg = config.Configuration(background_policy=config.BackgroundPolicy.WHITE,
                               color_policy=config.ColorPolicy.COLOR,
                               lineweight_policy=config.LineweightPolicy.ABSOLUTE, min_lineweight=0.05)
    try:
        ins = int(doc.header.get("$INSUNITS", 0) or 0)
    except Exception:
        ins = 0
    unit_mm = UNIT_MM.get(ins)
    pdf = pymupdf.open()
    scales = []
    ctx = RenderContext(doc)
    for n, (lay, is_model) in enumerate(targets):
        sink = PdfSink()
        try:
            Frontend(ctx, _make_backend(sink, tick), config=cfg).draw_layout(lay, finalize=True)
        except Exception:
            if n == 0 and len(targets) == 1:
                raise
            continue
        report(0.86 + 0.1 * n / len(targets), "כותב PDF")
        if is_model:
            sc, ok = sink.write_page(pdf, unit_mm=unit_mm)
        else:
            sc, ok = sink.write_page(pdf, unit_mm=1.0, fixed_scale=1)
        if ok:
            scales.append(sc)
    if pdf.page_count == 0:
        raise RuntimeError("לא נמצא בשרטוט שום דבר שאפשר לצייר")
    return pdf, scales


def stamp(src):
    """חתימת קובץ המקור: לפיה יודעים אם ה-PDF שכבר קיים ליד המקור עדיין מעודכן."""
    st = os.stat(src)
    return "%s:%d:%d" % (MARK, int(st.st_mtime), st.st_size)


def is_current(pdf_path, src):
    """האם קובץ ה-PDF הזה הומר מהשרטוט הזה כמו שהוא עכשיו (אז פותחים אותו מיד, בלי המרה)."""
    try:
        import pymupdf
        d = pymupdf.open(pdf_path)
        try:
            return (d.metadata or {}).get("keywords", "") == stamp(src)
        finally:
            d.close()
    except Exception:
        return False


def job_main(src, dst, conn):
    """תהליך הרקע. שולח ("prog", חלק 0–1, שלב) ובסוף ("ok", עמודים, קנ"מ לכל עמוד) או ("err", הודעה)."""
    import shutil
    import tempfile
    part = dst + ".part"
    work = tempfile.mkdtemp(prefix="tiktin-cad-")

    def report(f, t=""):
        try:
            conn.send(("prog", float(f), t))
        except Exception:
            pass

    try:
        ext = os.path.splitext(src)[1].lower()
        if ext == ".dwf":
            import w2d_open
            report(0.05, "קורא את השרטוט")
            pdf, scales = w2d_open.render(src, report)
        else:
            dxf = src
            if ext == ".dwg":
                report(0.01, "ממיר את קובץ ה-DWG")
                dxf = dwg_to_dxf(src, work)
            pdf, scales = render_dxf(dxf, part, report)
        report(0.97, "שומר")
        pdf.set_metadata({"keywords": stamp(src), "producer": "TIKTINPDF",
                          "title": os.path.splitext(os.path.basename(src))[0]})
        n = pdf.page_count
        pdf.save(part, deflate=True, garbage=0)
        pdf.close()
        os.replace(part, dst)
        conn.send(("ok", n, scales))
    except Exception as e:  # noqa
        try:
            if os.path.exists(part):
                os.remove(part)
        except OSError:
            pass
        try:
            conn.send(("err", str(e)[:300]))
        except Exception:
            pass
    finally:
        shutil.rmtree(work, ignore_errors=True)


class CadJob:
    """המרת שרטוט ברקע מצד החלון הראשי: הפעלה, קריאת התקדמות, ביטול."""

    def __init__(self, src, target):
        self.src, self.target = src, target
        self.frac, self.stage = 0.0, "פותח"
        self.result = None
        self.proc = self.rr = None
        self.t0 = time.time()
        self.size = max(1, os.path.getsize(src))

    def start(self):
        ctx = mp.get_context("spawn")
        self.rr, rw = ctx.Pipe(duplex=False)
        self.proc = ctx.Process(target=job_main, args=(self.src, self.target, rw), daemon=True)
        self.proc.start()
        self.t0 = time.time()

    def poll(self):
        if self.result is not None or self.rr is None:
            return
        try:
            while self.rr.poll():
                msg = self.rr.recv()
                if msg[0] == "prog":
                    self.frac, self.stage = max(self.frac, msg[1]), msg[2] or self.stage
                    self.t_stage = time.time()
                else:
                    self.result = msg
        except (EOFError, OSError):
            if self.result is None:
                self.result = ("err", "ההמרה נעצרה באופן לא צפוי")
        if self.result is None and self.proc is not None and not self.proc.is_alive() and not self.rr.poll():
            self.result = ("err", "ההמרה נעצרה באופן לא צפוי")

    @property
    def running(self):
        return self.result is None

    @property
    def ok(self):
        return self.result is not None and self.result[0] == "ok" and os.path.exists(self.target)

    def percent(self):
        """אחוזים להצגה. בזמן הקריאה (שהספרייה לא מדווחת עליה) ההתקדמות מוערכת לפי גודל הקובץ."""
        f = self.frac
        if f < 0.30:
            est = (time.time() - self.t0) / max(1.0, self.size / 0.8e6)
            f = max(f, min(0.29, 0.02 + 0.27 * est))
        return int(max(1, min(99, round(f * 100))))

    def left(self):
        p = self.percent() / 100.0
        el = time.time() - self.t0
        if p < 0.05 or el < 1.0:
            return None
        return max(1, int(el * (1 - p) / p))

    def cancel(self):
        try:
            if self.proc is not None and self.proc.is_alive():
                self.proc.terminate()
                self.proc.join(1.0)
        except Exception:
            pass
        try:
            if os.path.exists(self.target + ".part"):
                os.remove(self.target + ".part")
        except OSError:
            pass
        if self.result is None:
            self.result = ("err", "ההמרה בוטלה")
