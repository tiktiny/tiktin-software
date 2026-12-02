# -*- coding: utf-8 -*-
"""חיבור לתוכנת ZOOM: זיהוי המיקרופון והרמקול שזום משתמשת בהם, ופתיחת זום."""
import os

ACTIVE = 1   # מצב "פעיל" של ערוץ קול בחלונות


def _is_zoom(name):
    return (name or "").lower().startswith("zoom")


def is_running():
    try:
        import psutil
        return any(_is_zoom(p.info.get("name")) for p in psutil.process_iter(["name"]))
    except Exception:
        return False


def _find(flow):
    """ההתקן (0 = רמקולים, 1 = מיקרופונים) שזום פתחה עליו ערוץ קול. מחזיר (מזהה, שם) או None."""
    import psutil
    from pycaw.pycaw import AudioUtilities, IAudioSessionControl2
    best = None
    for device in AudioUtilities.GetAllDevices(flow, 1):      # 1 = התקנים פעילים בלבד
        try:
            sessions = device.AudioSessionManager.GetSessionEnumerator()
            for i in range(sessions.GetCount()):
                control = sessions.GetSession(i).QueryInterface(IAudioSessionControl2)
                pid = control.GetProcessId()
                if not pid or not _is_zoom(psutil.Process(pid).name()):
                    continue
                found = (device.id, device.FriendlyName or "")
                if control.GetState() == ACTIVE:
                    return found          # ערוץ פעיל – זה ההתקן שבשימוש עכשיו
                best = best or found
        except Exception:
            continue
    return best


def find_devices():
    """ההתקנים שזום משתמשת בהם כרגע: {'mic': (מזהה, שם) או None, 'loopback': ...}."""
    result = {"mic": None, "loopback": None}
    try:
        result["loopback"] = _find(0)
        result["mic"] = _find(1)
    except Exception:
        pass
    return result


def launch():
    """פותח את תוכנת זום. מחזיר True אם נמצאה והופעלה."""
    candidates = [
        os.path.join(os.environ.get("APPDATA", ""), "Zoom", "bin", "Zoom.exe"),
        os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Zoom", "bin", "Zoom.exe"),
        os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "Zoom", "bin", "Zoom.exe"),
    ]
    for path in candidates:
        if os.path.isfile(path):
            os.startfile(path)
            return True
    try:
        os.startfile("zoommtg://")     # אם זום מותקנת במקום אחר – דרך הקישור הרשום בחלונות
        return True
    except Exception:
        return False
