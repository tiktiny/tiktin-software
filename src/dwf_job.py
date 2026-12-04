# ניהול המרת DWFx ברקע מצד החלון הראשי: הפעלת התהליך, קריאת ההודעות שלו, וחישוב אחוזים וזמן שנותר.
# השרטוט מוצג מיד מתוך עותק XPS, וההמרה ל-PDF ממשיכה ברקע עמוד אחר עמוד.
import multiprocessing as mp
import os
import time

RATE0 = 1.2e6           # קצב התחלתי משוער (יחידות משקל לשנייה), עד שיש מדידה אמיתית מהעמוד הראשון


class DwfJob:
    def __init__(self, src, target, xps):
        self.src, self.target, self.xps = src, target, xps
        self.weights = []
        self.done_pages = 0
        self.t0 = time.time()
        self.t_page = self.t0           # מתי התחיל העמוד הנוכחי
        self.rate = RATE0
        self.result = None              # ("ok", עמודים, תיקונים) / ("err", הודעה)
        self.ready = False              # עותק ה-XPS מוכן להצגה
        self.proc = None
        self.rr = None

    def start(self):
        import dwf_open
        ctx = mp.get_context("spawn")
        self.rr, rw = ctx.Pipe(duplex=False)
        self.proc = ctx.Process(target=dwf_open.job_main, args=(self.src, self.target, self.xps, rw), daemon=True)
        self.proc.start()
        self.t0 = self.t_page = time.time()

    def poll(self):
        """קורא את ההודעות שהצטברו. מחזיר True אם משהו השתנה."""
        if self.result is not None or self.rr is None:
            return False
        changed = False
        try:
            while self.rr.poll():
                msg = self.rr.recv()
                changed = True
                if msg[0] == "xps":
                    self.ready = True
                    self.weights = list(msg[2]) or [1]
                    self.t0 = self.t_page = time.time()
                elif msg[0] == "page":
                    self.done_pages = msg[1] + 1
                    now = time.time()
                    done_w = sum(self.weights[:self.done_pages])
                    if now - self.t0 > 0.3 and done_w > 0:
                        self.rate = done_w / (now - self.t0)
                    self.t_page = now
                elif msg[0] == "restart":
                    self.done_pages = 0
                    self.t0 = self.t_page = time.time()
                else:
                    self.result = msg
        except (EOFError, OSError):
            if self.result is None:
                self.result = ("err", "ההמרה נעצרה באופן לא צפוי")
        if self.result is None and self.proc is not None and not self.proc.is_alive() and not self.rr.poll():
            self.result = ("err", "ההמרה נעצרה באופן לא צפוי")
            changed = True
        return changed

    @property
    def running(self):
        return self.result is None

    @property
    def ok(self):
        return self.result is not None and self.result[0] == "ok" and os.path.exists(self.target)

    def progress(self):
        """(אחוזים 0–100, שניות שנותרו). בתוך עמוד אין דיווח מהמנוע, ולכן שם ההתקדמות מוערכת לפי הקצב שנמדד."""
        if self.result is not None:
            return 100, 0
        total = float(sum(self.weights)) or 1.0
        done = float(sum(self.weights[:self.done_pages]))
        cur = float(self.weights[self.done_pages]) if self.done_pages < len(self.weights) else 0.0
        now = time.time()
        within = min(cur * 0.97, self.rate * (now - self.t_page))
        if cur and within >= cur * 0.97:
            # העמוד לוקח יותר מהצפוי: הקצב האמיתי נמוך יותר – מעדכנים, כדי שהזמן שנותר לא ייתקע על אפס
            self.rate = max(1.0, cur * 0.97 / max(0.1, now - self.t_page))
        prog = done + within
        pct = int(max(0, min(99, round(100.0 * prog / total))))
        left = max(1, int(round((total - prog) / max(self.rate, 1.0))))
        return pct, left

    def text(self):
        pct, left = self.progress()
        n = len(self.weights)
        pages = f"  ·  עמוד {min(self.done_pages + 1, n)} מתוך {n}" if n > 1 else ""
        return f"ממיר ל-PDF  {pct}%{pages}  ·  נשארו כ-{left // 60}:{left % 60:02d}"

    def cancel(self):
        """עוצר את ההמרה ומוחק קבצים חלקיים."""
        try:
            if self.proc is not None and self.proc.is_alive():
                self.proc.terminate()
                self.proc.join(1.0)
        except Exception:
            pass
        for f in (self.target + ".part", self.xps + ".conv.xps"):
            try:
                if os.path.exists(f):
                    os.remove(f)
            except OSError:
                pass
        if self.result is None:
            self.result = ("err", "ההמרה בוטלה")

    def cleanup(self):
        """מוחק את עותק ה-XPS הזמני (אחרי שהתצוגה עברה ל-PDF או שהכרטיסייה נסגרה)."""
        try:
            if os.path.exists(self.xps):
                os.remove(self.xps)
        except OSError:
            pass
