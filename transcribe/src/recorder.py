# -*- coding: utf-8 -*-
"""הקלטת ישיבה בחלונות: המיקרופון + הקול שיוצא מהרמקולים/אוזניות (קול המשתתפים)."""
import threading
import time
import wave
import warnings

import numpy as np

RATE = 16000          # קצב הדגימה שהמודל צריך
BLOCK = 1600          # עשירית שנייה בכל קריאה


_audio_ready = threading.Event()
_audio_error = []
_audio_started = threading.Lock()


def _audio_host():
    """תהליכון קבוע שטוען את ספריית ההקלטה ונשאר חי, כדי שמערכת הקול של חלונות תישאר מאותחלת.

    הספרייה מאתחלת את COM בעצמה בזמן הטעינה, ולכן אסור לאתחל אותו לפניה באותו תהליכון.
    """
    try:
        warnings.simplefilter("ignore")
        import soundcard  # noqa: F401
    except Exception as exc:
        _audio_error.append(exc)
    _audio_ready.set()
    threading.Event().wait()


def init_audio(timeout=30):
    """טוען את ספריית ההקלטה פעם אחת. מותר לקרוא מכל תהליכון, כמה פעמים שרוצים."""
    if _audio_started.acquire(blocking=False):
        threading.Thread(target=_audio_host, daemon=True).start()
    if not _audio_ready.wait(timeout):
        raise RuntimeError("מערכת הקול של Windows לא נטענה בזמן")
    if _audio_error:
        raise _audio_error[0]


class Track(threading.Thread):
    """מקליט מקור אחד ('mic' או 'loopback') ישר לקובץ WAV בדיסק."""

    def __init__(self, kind, path, stop_event, device_id=None):
        super().__init__(daemon=True)
        self.kind = kind
        self.path = path
        self.stop_event = stop_event
        self.device_id = device_id   # ההתקן שזום משתמשת בו; None = ברירת המחדל של חלונות
        self.start_time = None     # מתי הגיע הדגימה הראשונה (לסנכרון בין המקורות)
        self.level = 0.0           # עוצמה נוכחית, לתצוגה
        self.error = None
        self.device_name = ""

    def run(self):
        import ctypes
        ole32 = None
        try:
            init_audio()                    # טעינת ספריית ההקלטה בתהליכון הקבוע שלה
            ole32 = ctypes.windll.ole32
            ole32.CoInitializeEx(None, 0)   # כל תהליכון הקלטה מאתחל COM בעצמו
            warnings.simplefilter("ignore")
            import soundcard as sc
            dev = None
            if self.device_id:
                try:
                    dev = sc.get_microphone(id=str(self.device_id), include_loopback=(self.kind != "mic"))
                except Exception:
                    dev = None
            if dev is None and self.kind == "mic":
                dev = sc.default_microphone()
            elif dev is None:
                speaker = sc.default_speaker()
                dev = sc.get_microphone(id=str(speaker.id), include_loopback=True)
            self.device_name = dev.name
            with dev.recorder(samplerate=RATE, channels=1) as rec, \
                    wave.open(self.path, "wb") as out:
                out.setnchannels(1)
                out.setsampwidth(2)
                out.setframerate(RATE)
                while not self.stop_event.is_set():
                    data = rec.record(numframes=BLOCK)
                    mono = data.reshape(len(data), -1)[:, 0]
                    if self.start_time is None:
                        self.start_time = time.monotonic() - len(mono) / RATE
                    self.level = float(np.sqrt(np.mean(mono ** 2))) if len(mono) else 0.0
                    out.writeframes(to_pcm(mono))
        except Exception as exc:  # נשמר ומוצג למשתמש
            self.error = exc
        finally:
            self.level = 0.0
            if ole32 is not None:
                ole32.CoUninitialize()


def to_pcm(samples):
    return (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2").tobytes()


class _Reader:
    """קורא מקור אחד, עם שקט בהתחלה (אם התחיל מאוחר) ושקט בסוף (אם נגמר מוקדם)."""

    def __init__(self, path, lead):
        self.wav = wave.open(path, "rb")
        self.lead = lead
        self.total = lead + self.wav.getnframes()

    def read(self, n):
        out = np.zeros(n, dtype=np.float32)
        i = min(n, self.lead)
        self.lead -= i
        if i < n:
            raw = self.wav.readframes(n - i)
            chunk = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
            out[i:i + len(chunk)] = chunk
        return out

    def close(self):
        self.wav.close()


FRAME = 320    # 20 אלפיות שנייה – יחידת הזמן לבדיקת עוצמות


def _energies(path, lead, total):
    """עוצמת הקול (RMS) בכל 20 אלפיות שנייה של מקור אחד, מיושר לציר הזמן המשותף."""
    reader = _Reader(path, lead)
    out = np.zeros(total // FRAME + 1, dtype=np.float32)
    step = FRAME * 1500
    try:
        for pos in range(0, total, step):
            n = min(step, total - pos)
            buf = reader.read(n)
            k = n // FRAME
            if k:
                e = np.sqrt(np.mean(buf[:k * FRAME].reshape(k, FRAME) ** 2, axis=1))
                out[pos // FRAME:pos // FRAME + k] = e
    finally:
        reader.close()
    return out


def mic_gains(mic_e, loop_e, loop_floor=0.003, margin=3.0):
    """מניעת הקלטה כפולה: מתי להשתיק את המיקרופון כי הוא רק קולט את המשתתפים מהרמקול.

    כשהמשתתפים מדברים, המיקרופון קולט אותם שוב דרך הרמקול בעוצמה יחסית קבועה ("יחס הדליפה").
    מודדים את היחס הזה מתוך ההקלטה, ומשאירים את המיקרופון רק כשהוא חזק ממנו בבירור –
    כלומר כשבעל המיקרופון באמת מדבר. עם אוזניות היחס כמעט אפס והמיקרופון לא מושתק בכלל.
    מחזיר מקדם (0 או 1) לכל 20 אלפיות שנייה.
    """
    n = len(mic_e)
    # קול המשתתפים "נמרח" בזמן: עיכוב של הרמקול והד של החדר (עד כ-300 אלפיות שנייה אחרי, 60 לפני)
    spread = np.zeros(n, dtype=np.float32)
    for shift in range(-3, 16):
        if shift >= 0:
            spread[shift:] = np.maximum(spread[shift:], loop_e[:n - shift])
        else:
            spread[:shift] = np.maximum(spread[:shift], loop_e[-shift:])
    active = spread > loop_floor
    if active.sum() < 50:
        return np.ones(n, dtype=np.float32)
    leak = float(np.percentile(mic_e[active] / spread[active], 40))
    keep = ~active | (mic_e > margin * leak * spread)
    # החלקה: מתעלמים מקפיצות בודדות, כדי שלא ייחתכו או יידלפו שברי מילים
    padded = np.concatenate([keep[:1].repeat(3), keep, keep[-1:].repeat(3)]).astype(np.float32)
    smooth = np.convolve(padded, np.ones(7) / 7, mode="valid") > 0.5
    return smooth.astype(np.float32)


def mix(tracks, out_path):
    """מאחד את המקורות לקובץ אחד. tracks = רשימה של (נתיב, זמן התחלה, סוג). מחזיר אורך בשניות.

    כשיש גם מיקרופון וגם קול המשתתפים, המיקרופון מושתק בקטעים שבהם הוא רק קולט את
    המשתתפים מהרמקול – כדי שהם לא יוקלטו פעמיים.
    """
    t0 = min(start for _, start, _kind in tracks)
    leads = [int(round((start - t0) * RATE)) for _, start, _kind in tracks]
    readers = [_Reader(path, lead) for (path, _s, _k), lead in zip(tracks, leads)]
    kinds = [kind for _, _s, kind in tracks]
    total = max(r.total for r in readers)
    gains = None
    if "mic" in kinds and "loopback" in kinds:
        mic_i, loop_i = kinds.index("mic"), kinds.index("loopback")
        gains = mic_gains(_energies(tracks[mic_i][0], leads[mic_i], total),
                          _energies(tracks[loop_i][0], leads[loop_i], total))
    step = RATE * 30
    try:
        with wave.open(out_path, "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(RATE)
            for pos in range(0, total, step):
                n = min(step, total - pos)
                buf = np.zeros(n, dtype=np.float32)
                for r, kind in zip(readers, kinds):
                    chunk = r.read(n)
                    if kind == "mic" and gains is not None:
                        # מעבר הדרגתי בין השתקה להשמעה, בלי קליקים
                        centers = (np.arange(len(gains)) + 0.5) * FRAME
                        chunk *= np.interp(np.arange(pos, pos + n), centers, gains)
                    buf += chunk
                out.writeframes(to_pcm(buf))
    finally:
        for r in readers:
            r.close()
    return total / RATE
