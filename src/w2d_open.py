# קורא לקובצי DWF בפורמט הישן (זרם שרטוט W2D / WHIP!), וממיר אותם ל-PDF דרך הכותב המהיר שב-cad_open.
# נטען רק כשפותחים קובץ כזה, ורץ בתהליך הרקע. כל גיליון בקובץ הופך לעמוד.
# הפורמט: רצף פקודות – בית בודד (בינרי או אות), פקודה מורחבת בטקסט "( ... )", או מורחבת בינרית "{ אורך קוד ... }".
# קואורדינטות יחסיות מצטברות מהנקודה הקודמת. פקודה לא מוכרת מהסוג המורחב מדלגים עליה; בית בודד לא מוכר עוצר
# את הגיליון (מה שכבר נקרא – מצויר).
import math
import os
import struct
import zipfile

WS = b" \t\r\n"


class Stop(Exception):
    pass


class Reader:
    def __init__(self, data):
        self.d = data
        self.i = 0
        self.n = len(data)

    def u8(self):
        v = self.d[self.i]
        self.i += 1
        return v

    def fmt(self, f, size):
        v = struct.unpack_from(f, self.d, self.i)
        self.i += size
        return v

    def count(self):
        c = self.u8()
        if c == 0:
            c = self.fmt("<H", 2)[0] + 256
        return c

    def ws(self):
        d = self.d
        while self.i < self.n and d[self.i] in WS:
            self.i += 1

    def token(self):
        """מילה בטקסט עד רווח או סוגר."""
        self.ws()
        d, j = self.d, self.i
        while j < self.n and d[j] not in b" \t\r\n()":
            j += 1
        t = d[self.i:j]
        self.i = j
        return t

    def a_int(self):
        self.ws()
        d, j = self.d, self.i
        while j < self.n and (d[j] in b"+-0123456789.eE"):
            j += 1
        t = d[self.i:j]
        self.i = j
        return float(t) if (b"." in t or b"e" in t or b"E" in t) else int(t)

    def a_point(self):
        x = self.a_int()
        self.ws()
        if self.d[self.i] == 0x2C:
            self.i += 1
        y = self.a_int()
        return x, y

    def string(self):
        """מחרוזת: 'טקסט', "טקסט", {אורך + UTF-16}, או מילה בלי מירכאות."""
        self.ws()
        d = self.d
        c = d[self.i]
        if c in (0x27, 0x22):
            self.i += 1
            out = bytearray()
            while d[self.i] != c:
                if d[self.i] == 0x5C:
                    self.i += 1
                out.append(d[self.i])
                self.i += 1
            self.i += 1
            return out.decode("utf-8", "replace")
        if c == 0x7B:
            ln = struct.unpack_from("<I", d, self.i + 1)[0]
            s = d[self.i + 5:self.i + 5 + ln * 2].decode("utf-16-le", "replace")
            self.i += 5 + ln * 2 + 1
            return s
        return self.token().decode("utf-8", "replace")

    def skip_ext(self, start):
        """מדלג על פקודה מורחבת בטקסט שמתחילה ב-start (על הסוגר הפותח)."""
        d = self.d
        i, depth = start, 0
        while i < self.n:
            c = d[i]
            if c == 0x28:
                depth += 1
                i += 1
            elif c == 0x29:
                depth -= 1
                i += 1
                if depth == 0:
                    break
            elif c in (0x27, 0x22):
                i += 1
                while i < self.n and d[i] != c:
                    if d[i] == 0x5C:
                        i += 1
                    i += 1
                i += 1
            elif c == 0x7B:
                ln = struct.unpack_from("<I", d, i + 1)[0]
                if i + 6 + ln * 2 <= self.n and d[i + 5 + ln * 2] == 0x7D:
                    i += 6 + ln * 2                      # מחרוזת יוניקוד
                elif i + 5 + ln <= self.n and d[i + 4 + ln] == 0x7D:
                    i += 5 + ln                          # נתונים בינריים
                else:
                    i += 1
            else:
                i += 1
        self.i = i


def _default_map():
    try:
        from ezdxf.colors import DXF_DEFAULT_COLORS
        return [((c >> 16) & 255, (c >> 8) & 255, c & 255) for c in DXF_DEFAULT_COLORS[:256]]
    except Exception:
        return [(0, 0, 0)] * 256


class Sheet:
    """מפענח זרם W2D אחד אל PdfSink."""

    def __init__(self, data, sink, debug=False):
        self.r = Reader(data)
        self.sink = sink
        self.debug = debug
        self.cur = (0, 0)               # הנקודה המצטברת
        self.color = "#000000"
        self.cmap = None
        self.fill = False
        self.visible = True
        self.lw = 0                     # עובי קו ביחידות לוגיות
        self.font = {"name": "", "height": 0, "rotation": 0, "bold": False, "italic": False, "wscale": 1024}
        self.to_paper = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)      # a b c d e f : x' = a x + c y + e
        self.paper = None               # (רוחב, גובה) במ"מ
        self.texts = []                 # (x, y, גובה, זווית, טקסט, צבע, מודגש, נטוי, שם גופן, רוחב, יישור)
        self.halign = 0                 # 0 שמאל, 1 ימין, 2 מרכז
        self.images = []
        self.unknown = {}
        self.macros = {}
        self.np = __import__("numpy")

    # ----- עזר
    def pts(self, n, f, size):
        """n נקודות יחסיות (כל אחת יחסית לקודמת) -> מערך מוחלט."""
        np = self.np
        r = self.r
        a = np.frombuffer(r.d, dtype=f, count=n * 2, offset=r.i).astype(np.float64).reshape(n, 2)
        r.i += n * 2 * size
        a = np.cumsum(a, axis=0) + np.array(self.cur, dtype=np.float64)
        self.cur = (a[-1, 0], a[-1, 1])
        return a

    def P(self, a):
        """הנקודות נשמרות ביחידות לוגיות; הכותב ממיר את כולן לנייר בבת אחת (sink.affine)."""
        return a

    def PP(self, a):
        """יחידות לוגיות -> מ"מ על הנייר (לטקסט ולתמונות, שנשמרים בנפרד)."""
        m = self.to_paper
        np = self.np
        out = np.empty_like(a)
        out[:, 0] = a[:, 0] * m[0] + a[:, 1] * m[2] + m[4]
        out[:, 1] = a[:, 0] * m[1] + a[:, 1] * m[3] + m[5]
        return out

    def k(self):
        m = self.to_paper
        return math.sqrt(abs(m[0] * m[3] - m[1] * m[2])) or 1.0

    def width(self):
        return max(0.0, self.lw * self.k())

    def poly(self, a, closed=None):
        if not self.visible or len(a) < 1:
            return
        p = self.P(a)
        if self.fill if closed is None else closed:
            if len(p) >= 3:
                self.sink.fill([(p, None)], self.color)
        else:
            self.sink.stroke(p, None, self.color, self.width())

    def tristrip(self, a):
        if not self.visible or len(a) < 3:
            return
        p = self.P(a)
        self.sink.fill([(p[j:j + 3], None) for j in range(len(p) - 2)], self.color, nonzero=True)

    def arc(self, cx, cy, rx, ry, a0, a1, tilt=0.0):
        """קשת/אליפסה. זוויות ב-1/65536 של סיבוב, נגד כיוון השעון."""
        np = self.np
        s, e = a0 / 65536.0 * 2 * math.pi, a1 / 65536.0 * 2 * math.pi
        full = (a0 == a1) or (a0 == 0 and a1 >= 65535)
        if full:
            s, e = 0.0, 2 * math.pi
        elif e <= s:
            e += 2 * math.pi
        n = max(8, int(64 * (e - s) / (2 * math.pi)))
        t = np.linspace(s, e, n + 1)
        x, y = rx * np.cos(t), ry * np.sin(t)
        if tilt:
            tl = tilt / 65536.0 * 2 * math.pi
            x, y = x * math.cos(tl) - y * math.sin(tl), x * math.sin(tl) + y * math.cos(tl)
        a = np.column_stack([x + cx, y + cy])
        if self.fill and not full:
            a = np.vstack([a, [[cx, cy]]])
        self.poly(a)

    def set_color_index(self, idx):
        if self.cmap is None:
            self.cmap = _default_map()
        r, g, b = self.cmap[idx] if idx < len(self.cmap) else (0, 0, 0)
        self.color = "#%02x%02x%02x" % (r, g, b)

    # ----- הלולאה הראשית
    def run(self, report=None):
        r = self.r
        d = r.d
        r.i = 12 if d[:2] in (b"(D", b"(W") else 0
        n = r.n
        last = 0
        try:
            while r.i < n:
                c = d[r.i]
                if c in WS:
                    r.i += 1
                    continue
                if report and r.i - last > 2000000:
                    last = r.i
                    report(r.i / n)
                if c == 0x28:
                    self.ext_ascii()
                elif c == 0x7B:
                    self.ext_binary()
                else:
                    r.i += 1
                    self.single(c)
        except Stop:
            pass
        except (IndexError, struct.error, ValueError):
            if self.debug:
                raise

    def single(self, c):
        r = self.r
        if c == 0x0C:                                       # קו, 16 סיביות
            self.poly(self.pts(2, "<i2", 2), closed=False)
        elif c == 0x6C:                                     # l
            self.poly(self.pts(2, "<i4", 4), closed=False)
        elif c == 0x4C:                                     # L
            a = r.a_point()
            b = r.a_point()
            self.cur = b
            self.poly(self.np.array([a, b], dtype=float), closed=False)
        elif c == 0x10:                                     # קו שבור / מצולע, 16 סיביות
            self.poly(self.pts(r.count(), "<i2", 2))
        elif c == 0x70:                                     # p
            self.poly(self.pts(r.count(), "<i4", 4))
        elif c == 0x50:                                     # P
            k = r.a_int()
            a = self.np.array([r.a_point() for _ in range(k)], dtype=float)
            self.cur = (a[-1, 0], a[-1, 1])
            self.poly(a)
        elif c == 0x14:                                     # רצועת משולשים, 16 סיביות
            self.tristrip(self.pts(r.count(), "<i2", 2))
        elif c == 0x74:                                     # t
            self.tristrip(self.pts(r.count(), "<i4", 4))
        elif c == 0x54:                                     # T
            k = r.a_int()
            a = self.np.array([r.a_point() for _ in range(k)], dtype=float)
            self.cur = (a[-1, 0], a[-1, 1])
            self.tristrip(a)
        elif c == 0x12:                                     # עיגול, 16 סיביות
            a = self.pts(1, "<i2", 2)
            rad = r.fmt("<H", 2)[0]
            self.arc(a[0, 0], a[0, 1], rad, rad, 0, 0)
        elif c == 0x72:                                     # r
            a = self.pts(1, "<i4", 4)
            rad = r.fmt("<I", 4)[0]
            self.arc(a[0, 0], a[0, 1], rad, rad, 0, 0)
        elif c == 0x92:                                     # קשת
            a = self.pts(1, "<i4", 4)
            rad, s, e = r.fmt("<IHH", 8)
            self.arc(a[0, 0], a[0, 1], rad, rad, s, e)
        elif c == 0x52:                                     # R
            x, y = r.a_point()
            rad = r.a_int()
            s = e = 0
            r.ws()
            if r.d[r.i] in b"0123456789":
                s, e = r.a_point()
            self.cur = (x, y)
            self.arc(x, y, rad, rad, s, e)
        elif c == 0x65:                                     # e אליפסה
            a = self.pts(1, "<i4", 4)
            rx, ry, s, e, tilt = r.fmt("<IIHHH", 14)
            self.arc(a[0, 0], a[0, 1], rx, ry, s, e, tilt)
        elif c == 0x45:                                     # E
            x, y = r.a_point()
            rx, ry = r.a_point()
            s, e = r.a_point()
            tilt = r.a_int()
            self.cur = (x, y)
            self.arc(x, y, rx, ry, s, e, tilt)
        elif c == 0x03:                                     # צבע RGBA
            rr, g, b, _a = r.fmt("<BBBB", 4)
            self.color = "#%02x%02x%02x" % (rr, g, b)
        elif c == 0x63:                                     # c צבע לפי מספר
            self.set_color_index(r.u8())
        elif c == 0x43:                                     # C
            self.set_color_index(r.a_int())
        elif c == 0x46:
            self.fill = True
        elif c == 0x66:
            self.fill = False
        elif c == 0x56:
            self.visible = True
        elif c == 0x76:
            self.visible = False
        elif c == 0x17:                                     # עובי קו
            self.lw = r.fmt("<i", 4)[0]
        elif c == 0x4F:                                     # O נקודת מוצא
            x, y = r.fmt("<ii", 8)
            self.cur = (x, y)
        elif c == 0x06:
            self.set_font()
        elif c == 0x18:
            self.text_basic()
        elif c == 0x78:
            self.text_complex()
        elif c == 0x0B:                                     # קבוצת קווי מתאר, 16 סיביות
            self.contours("<i2", 2)
        elif c == 0x6B:                                     # k
            self.contours("<i4", 4)
        elif c == 0x4E:                                     # N מספר עצם, 32 סיביות
            r.i += 4
        elif c == 0x6E:                                     # n מספר עצם, 16 סיביות
            r.i += 2
        elif c == 0x0E:                                     # העצם הבא
            pass
        elif c == 0x8E:
            pass
        elif c == 0xAC:                                     # שכבה
            r.count()
        elif c == 0x53:                                     # S גודל סמן
            r.a_int()
        elif c == 0x73:
            r.fmt("<I", 4)
        elif c == 0x47:                                     # G
            r.a_int()
        elif c == 0x87:
            r.fmt("<H", 2)
        elif c == 0xCC:                                     # דגם קו
            r.count()
        elif c == 0x8D:                                     # סמנים / מאקרו, 16 סיביות
            self.markers(self.pts(r.count(), "<i2", 2))
        elif c == 0x6D:                                     # m
            self.markers(self.pts(r.count(), "<i4", 4))
        elif c == 0x4D:                                     # M
            k = r.a_int()
            a = self.np.array([r.a_point() for _ in range(k)], dtype=float)
            self.cur = (a[-1, 0], a[-1, 1])
            self.markers(a)
        elif c == 0x02:                                     # עקומות בזייה, 16 סיביות
            self.bezier("<i2", 2)
        elif c == 0x62:
            self.bezier("<i4", 4)
        elif c == 0x07:                                     # רצועת משולשים בגוונים, 16 סיביות
            self.gouraud("<i2", 2, tri=True)
        elif c == 0x67:
            self.gouraud("<i4", 4, tri=True)
        elif c == 0x11:                                     # קו שבור בגוונים
            self.gouraud("<i2", 2, tri=False)
        elif c == 0x71:
            self.gouraud("<i4", 4, tri=False)
        else:
            self.unknown[c] = self.unknown.get(c, 0) + 1
            if self.debug:
                raise ValueError("unknown opcode 0x%02x at %d: %s" % (c, r.i - 1, r.d[r.i - 1:r.i + 40].hex(" ")))
            raise Stop()

    def markers(self, a):
        pass

    def bezier(self, f, size):
        r = self.r
        k = r.count()
        a = self.pts(1 + 3 * k, f, size)
        if self.visible:
            p = self.P(a)
            self.sink.stroke(p, [3] * k, self.color, self.width())

    def gouraud(self, f, size, tri):
        """משולשים/קווים עם צבע לכל קודקוד: מציירים בצבע הקודקוד הראשון."""
        r = self.r
        np = self.np
        k = r.count()
        dt = np.dtype([("p", f, 2), ("c", "u1", 4)])
        raw = np.frombuffer(r.d, dtype=dt, count=k, offset=r.i)
        r.i += k * dt.itemsize
        if not k:
            return
        a = np.cumsum(raw["p"].astype(np.float64), axis=0) + np.array(self.cur, dtype=np.float64)
        self.cur = (a[-1, 0], a[-1, 1])
        b, g, rr, _a = raw["c"][0].tolist()
        keep = self.color
        self.color = "#%02x%02x%02x" % (rr, g, b)
        if tri:
            self.tristrip(a)
        else:
            self.poly(a, closed=False)
        self.color = keep

    def contours(self, f, size):
        r = self.r
        nc = r.count()
        counts = [r.count() for _ in range(nc)]
        a = self.pts(sum(counts), f, size)
        if not self.visible:
            return
        p = self.P(a)
        parts, j = [], 0
        for k in counts:
            if k >= 3:
                parts.append((p[j:j + k], None))
            j += k
        if parts:
            self.sink.fill(parts, self.color)

    # ----- גופן וטקסט
    def set_font(self):
        r = self.r
        bits = r.fmt("<H", 2)[0]
        f = self.font
        if bits & 0x0001:
            f["name"] = r.string()
        if bits & 0x0002:
            r.u8()
        if bits & 0x0004:
            r.u8()
        if bits & 0x0008:
            r.u8()
        if bits & 0x0010:
            st = r.u8()
            f["bold"], f["italic"] = bool(st & 1), bool(st & 2)
        if bits & 0x0020:
            f["height"] = r.fmt("<i", 4)[0]
        if bits & 0x0040:
            f["rotation"] = r.fmt("<H", 2)[0]
        if bits & 0x0080:
            f["wscale"] = r.fmt("<H", 2)[0]
        if bits & 0x0100:
            r.fmt("<H", 2)
        if bits & 0x0200:
            r.fmt("<H", 2)
        if bits & 0x0400:
            r.fmt("<i", 4)

    def add_text(self, x, y, s):
        if not self.visible or not s.strip():
            return
        f = self.font
        np = self.np
        p = self.PP(np.array([[x, y]], dtype=float))[0]
        h = abs(f["height"]) * self.k()
        m = self.to_paper
        base = math.degrees(math.atan2(m[1], m[0]))
        ang = f["rotation"] / 65536.0 * 360.0 + base
        self.texts.append((p[0], p[1], h, ang, s, self.color, f["bold"], f["italic"], f["name"],
                           f["wscale"] / 1024.0, self.halign))

    def text_basic(self):
        """טקסט (0x18): מיקום, מחרוזת, קו עילי, קו תחתי, שמונה ערכי מסגרת, ושדה שמור."""
        r = self.r
        a = self.pts(1, "<i4", 4)
        s = r.string()
        for _ in range(2):
            k = r.count()
            r.i += 2 * (k - 1)
        r.i += 32
        k = r.count()
        r.i += 2 * (k - 1)
        self.add_text(a[0, 0], a[0, 1], s)

    def text_complex(self):
        r = self.r
        a = self.pts(1, "<i4", 4)
        s = r.string()
        self.add_text(a[0, 0], a[0, 1], s)

    def skip_block(self):
        r = self.r
        ln = struct.unpack_from("<I", r.d, r.i + 1)[0]
        r.i += 5 + ln

    # ----- פקודות מורחבות
    def ext_ascii(self):
        r = self.r
        start = r.i
        r.i += 1
        name = r.token()
        try:
            if name == b"PlotInfo":
                self.plot_info()
            elif name == b"Color":
                rr, g = r.a_point()
                b, _a = r.a_point()
                self.color = "#%02x%02x%02x" % (int(rr) & 255, int(g) & 255, int(b) & 255)
            elif name == b"ColorMap":
                k = r.a_int()
                cm = []
                for _ in range(k):
                    rr, g = r.a_point()
                    b, _a = r.a_point()
                    cm.append((int(rr) & 255, int(g) & 255, int(b) & 255))
                self.cmap = cm
            elif name == b"LineWeight":
                self.lw = r.a_int()
            elif name == b"Text":
                x, y = r.a_point()
                s = r.string()
                self.cur = (x, y)
                self.add_text(x, y, s)
            elif name == b"Font":
                self.font_ascii(start)
            elif name == b"Origin":
                self.cur = r.a_point()
            elif name == b"Viewport":
                self.viewport(start)
                return
            elif name == b"EndOfDWF":
                raise Stop()
            elif name in (b"Macro", b"MacroDefine") or name == b"Bezier" or name == b"ContourSet":
                self.unknown[name] = self.unknown.get(name, 0) + 1
            else:
                self.unknown[name] = self.unknown.get(name, 0) + 1
        except Stop:
            raise
        except Exception:
            if self.debug:
                raise
        r.skip_ext(start)

    def viewport(self, start):
        """חלון תצוגה: מה שמצויר אחריו נחתך לקו המתאר שלו. בלי קו מתאר – החיתוך מתבטל."""
        r = self.r
        np = self.np
        r.string()
        parts = None
        r.ws()
        if r.d[r.i:r.i + 8] == b"(Contour":
            r.i += 8
            nc = r.a_int()
            counts = [r.a_int() for _ in range(nc)]
            parts = []
            for k in counts:
                a = np.array([r.a_point() for _ in range(k)], dtype=float)
                if k >= 3:
                    parts.append((self.P(a), None))
        self.sink.clip(parts or None)
        r.skip_ext(start)

    def font_ascii(self, start):
        r = self.r
        f = self.font
        end_guard = r.n
        while r.i < end_guard:
            r.ws()
            c = r.d[r.i]
            if c == 0x29:
                break
            if c != 0x28:
                r.i += 1
                continue
            sub = r.i
            r.i += 1
            key = r.token()
            if key == b"Name":
                f["name"] = r.string()
            elif key == b"Height":
                f["height"] = r.a_int()
            elif key == b"Rotation":
                f["rotation"] = r.a_int()
            elif key == b"Style":
                f["bold"] = f["italic"] = False
                while True:
                    r.ws()
                    if r.d[r.i] == 0x29:
                        break
                    t = r.token()
                    if t == b"bold":
                        f["bold"] = True
                    elif t == b"italic":
                        f["italic"] = True
                    if not t:
                        break
            elif key == b"WidthScale":
                f["wscale"] = r.a_int()
            r.skip_ext(sub)

    def plot_info(self):
        r = self.r
        r.token()                       # show / hide
        rot = r.a_int()
        r.token()                       # mm / in
        unit = 25.4 if r.d[r.i - 2:r.i] == b"in" else 1.0
        pw, ph = r.a_int(), r.a_int()
        for _ in range(4):
            r.a_int()
        # מטריצה 3x3: ((a b 0)(c d 0)(e f 1))
        vals = []
        while len(vals) < 9:
            r.ws()
            c = r.d[r.i]
            if c in b"()":
                r.i += 1
                continue
            vals.append(float(r.a_int()))
        a, b, _z, c2, d2, _z2, e, f2, _o = vals
        self.to_paper = (a * unit, b * unit, c2 * unit, d2 * unit, e * unit, f2 * unit)
        self.sink.affine = self.to_paper
        self.paper = (pw * unit, ph * unit)
        self.rotation = rot

    def ext_binary(self):
        r = self.r
        ln, op = struct.unpack_from("<IH", r.d, r.i + 1)
        start = r.i
        end = start + 5 + ln
        if ln == 0 or end > r.n:
            raise Stop()
        try:
            if op == 0x0001:                                # מפת צבעים
                r.i = start + 7
                k = r.u8() or 256
                cm = []
                for _ in range(k):
                    rr, g, b, _a = r.fmt("<BBBB", 4)
                    cm.append((rr, g, b))
                self.cmap = cm
            elif op == 0x0173:                              # יישור אופקי של טקסט
                self.halign = r.d[start + 7]
            elif op in (0x0006, 0x0007, 0x0008, 0x000C):    # תמונות: RGB, RGBA, JPEG, PNG
                self.image(op, start + 7, end - 1)
            elif 0x0002 <= op <= 0x000D:                    # תמונה מסוג שלא מצויר: רק מקדמים את הנקודה
                x1, y1, x2, y2 = struct.unpack_from("<iiii", r.d, start + 11)
                self.cur = (self.cur[0] + x1 + x2, self.cur[1] + y1 + y2)
                self.unknown[op] = self.unknown.get(op, 0) + 1
            else:
                self.unknown[op] = self.unknown.get(op, 0) + 1
        except Exception:
            if self.debug:
                raise
        r.i = end

    def image(self, op, i, end):
        d = self.r.d
        cols, rows, x1, y1, x2, y2, _ident, size = struct.unpack_from("<HHiiiiii", d, i)
        data = d[i + 28:i + 28 + size]
        # פינות התמונה יחסיות (כמו כל נקודה בזרם) ומזיזות את הנקודה המצטברת
        x1, y1 = self.cur[0] + x1, self.cur[1] + y1
        x2, y2 = x1 + x2, y1 + y2
        self.cur = (x2, y2)
        if len(data) != size or not self.visible:
            return
        np = self.np
        p = self.PP(np.array([[x1, y1], [x2, y2]], dtype=float))
        png = None
        if op in (0x0008, 0x000C):
            png = bytes(data)
        else:
            try:
                import pymupdf
                nch = 3 if op == 0x0006 else 4
                pix = pymupdf.Pixmap(pymupdf.csRGB, cols, rows, bytes(data), nch == 4)
                png = pix.tobytes("png")
            except Exception:
                png = None
        if png:
            self.sink.images.append((png, p[0, 0], p[0, 1], p[1, 0], p[1, 1]))


def _streams(path, with_paper=False):
    """זרמי ה-W2D שבקובץ, לפי סדר הגיליונות. קובץ DWF מלפני שנת 2000 הוא הזרם עצמו.
    with_paper: מחזיר זוגות (זרם, גודל הנייר במ"מ מתיאור הגיליון או None)."""
    import re
    with open(path, "rb") as f:
        head = f.read(4)
    try:
        z = zipfile.ZipFile(path)
    except Exception:
        if head[:2] == b"PK":
            raise
        with open(path, "rb") as f:
            data = f.read()
        return [(data, None)] if with_paper else [data]
    names = [n for n in z.namelist() if n.lower().endswith(".w2d")]
    order = {}
    try:
        man = z.read("manifest.xml").decode("utf-8", "replace")
        for k, n in enumerate(names):
            p = man.find(n)
            order[n] = p if p >= 0 else 10 ** 9 + k
    except Exception:
        order = {n: k for k, n in enumerate(names)}
    names.sort(key=lambda n: order.get(n, 0))
    if not with_paper:
        return [z.read(n) for n in names]
    out = []
    for n in names:
        paper = None
        try:
            x = z.read(n.rsplit("/", 1)[0] + "/descriptor.xml").decode("utf-8", "replace")
            m = re.search(r"<[^>]*Paper[^>]*>", x)
            if m:
                t = m.group(0)
                w = float(re.search(r'width="([0-9.]+)"', t).group(1))
                h = float(re.search(r'height="([0-9.]+)"', t).group(1))
                u = 25.4 if 'units="in"' in t else 1.0
                paper = (w * u, h * u)
        except Exception:
            paper = None
        out.append((z.read(n), paper))
    return out


def _draw_texts(page, sheet, tf, H):
    """טקסטים אמיתיים (ניתנים לחיפוש) בגופן מהמחשב שיש בו עברית."""
    import pymupdf
    import dwf_open
    fonts = {}

    def font(bold):
        if bold not in fonts:
            data = dwf_open._system_font(bold)
            fonts[bold] = pymupdf.Font(fontbuffer=data) if data else pymupdf.Font("helv")
        return fonts[bold]

    for x, y, h, ang, s, color, bold, _it, _name, _ws, hal in sheet.texts:
        try:
            if h * tf[0] < 0.3:
                continue
            if dwf_open.HEB.search(s):
                s = dwf_open._visual(s)
            px, py = tf[1](x, y)
            size = h * tf[0] / 0.72
            ft = font(bold)
            rgb = tuple(int(color[k:k + 2], 16) / 255.0 for k in (1, 3, 5))
            if sum(rgb) > 2.8:
                rgb = (0, 0, 0)
            tw = pymupdf.TextWriter(page.rect, color=rgb)
            if hal in (1, 2):                           # יישור לימין / למרכז: מזיזים לאורך כיוון הטקסט
                wd = ft.text_length(s, fontsize=size) * (1.0 if hal == 1 else 0.5)
                px -= wd * math.cos(math.radians(ang))
                py += wd * math.sin(math.radians(ang))
            tw.append((px, py), s, font=ft, fontsize=size)
            if abs(ang) > 0.01:
                tw.write_text(page, morph=(pymupdf.Point(px, py), pymupdf.Matrix(-ang)))
            else:
                tw.write_text(page)
        except Exception:
            continue


def render(path, report=lambda f, t="": None, debug=False):
    """DWF ישן -> מסמך PDF (עמוד לכל גיליון). מחזיר (מסמך, קנ"מ לכל עמוד – כאן תמיד None)."""
    import cad_open
    cad_open._extra_path()
    import pymupdf
    streams = _streams(path, with_paper=True)
    if not streams:
        raise RuntimeError("לא נמצא שרטוט בקובץ ה-DWF")
    pdf = pymupdf.open()
    total = float(sum(len(s[0]) for s in streams)) or 1.0
    done = 0.0
    for data, desc_paper in streams:
        sink = cad_open.PdfSink()
        sink.exact_colors = True        # צבעי ההדפסה כמו שהם: מילוי לבן נשאר לבן
        sh = Sheet(data, sink, debug=debug)
        base = done
        sh.run(lambda f, base=base, ln=len(data): report(0.05 + 0.85 * (base + f * ln) / total, "מצייר"))
        done += len(data)
        report(0.05 + 0.85 * done / total, "כותב PDF")
        box = None
        if sh.paper:
            b = sink.bounds(False)
            pw, ph = sh.paper
            if b is not None:
                for w, h in ((pw, ph), (ph, pw)):
                    if b[0] >= -0.02 * w and b[1] >= -0.02 * h and b[2] <= 1.02 * w and b[3] <= 1.02 * h:
                        box = (0.0, 0.0, w, h)
                        break
        if sh.paper:
            res = sink.write_page(pdf, unit_mm=1.0, fixed_scale=1, box=box, want_tf=True, lw_factor=1.0,
                                  robust=False)
        else:
            # בלי נתוני הדפסה בזרם (קבצים מרוויט): מתאימים את השרטוט לגודל הנייר שבתיאור הגיליון
            res = sink.write_page(pdf, max_mm=desc_paper or cad_open.A0, want_tf=True, lw_factor=1.0,
                                  robust=False, margin=0.0 if desc_paper else None, lw_units=True)
        if res[1] and sh.texts:
            page = pdf[-1]
            _draw_texts(page, sh, res[2], page.rect.height)
        if debug and sh.unknown:
            print("unknown:", sh.unknown)
    if pdf.page_count == 0:
        raise RuntimeError("לא נמצא בקובץ שום דבר שאפשר לצייר")
    return pdf, [None] * pdf.page_count
