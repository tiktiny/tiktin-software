# -*- coding: utf-8 -*-
"""מיון פסקאות התמלול לנושאים לפי מילות מפתח: חשמל ותאורה, תקשורת, כללי, וכל השאר."""
import os
import re

KEYWORDS_FILE = "מילות מפתח.txt"
OTHER = "שאר הנושאים"

DEFAULT_KEYWORDS = """\
# קובץ מילות המפתח למיון התמלול לפי נושאים.
# שורה שמתחילה בסולמית ורווח היא שם נושא, והשורות שאחריה הן מילות המפתח שלו.
# סדר הנושאים כאן הוא הסדר שבו הם יופיעו בתחילת התמלול. אפשר להוסיף, למחוק ולשנות.
# אין צורך לכתוב צורות רבים או אותיות שימוש (ה, ב, ל...) – התוכנה מזהה אותן לבד.

# חשמל ותאורה
חשמל
חשמלאי
תאורה
גוף תאורה
גופי תאורה
תאורת חירום
מאור
לד
לדים
שקע
מפסק
מאמ"ת
מא"ז
ממסר פחת
כבל
מוליך
הארקה
גנרטור
שנאי
טרנספורמטור
חדר טרפו
מתח גבוה
מתח נמוך
מתח
אמפר
קילוואט
קו"ט
הזנה
מונה
מונים
חח"י
חברת החשמל
חיבור חשמל
גודל חיבור
לוח חשמל
לוחות חשמל
לוח דירתי
לוח ראשי
תעלה
תעלות
סולם כבלים
אל פסק
אל-פסק
טעינה
עמדת טעינה
פוטו וולטאי
סולארי
תלת פאזי
חד פאזי
זרם קצר
זרמי קצר
עומס
עומסים
פחת

# תקשורת
תקשורת
ארון תקשורת
נקודת תקשורת
נקודת רשת
רשת מחשבים
מחשוב
אינטרנט
סיב
סיבים
אופטי
טלפון
טלפוניה
בזק
הוט
סלקום
פרטנר
מתח נמוך מאוד
מנ"מ
מצלמה
מצלמות
אינטרקום
גילוי אש
כריזה
פריצה
אזעקה
בקרת כניסה
בקרת מבנה
בית חכם
ווייפיי
וויפי
אנטנה
טלוויזיה
טלויזיה
נתב
סוויץ
מסד

# כללי – לוחות זמנים ומשימות
לוח זמנים
לוחות זמנים
לו"ז
לוז
תאריך
מועד
דדליין
אבן דרך
אבני דרך
הגשה
עיכוב
איחור
משימה
אחראי
תקציב
היתר
טופס 4
אכלוס
מסירה
ישיבה הבאה
פגישה הבאה
שבוע הבא
"""

PREFIX = "[ובהלמכש]{0,2}"
SUFFIX = "(?:ים|ות|י|יים|ית)?"
HEB = "א-ת"


def parse_keywords(text):
    """מחזיר רשימה של (שם נושא, רשימת מילות מפתח) לפי סדר הקובץ."""
    categories = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("#"):
            name = line.lstrip("#").strip()
            # שורת הסבר (ארוכה או מסתיימת בנקודה) אינה שם נושא
            if name and not name.endswith(".") and not name.endswith(":") and len(name) < 45 \
                    and "קובץ" not in name:
                categories.append((name, []))
        elif categories:
            categories[-1][1].append(line)
    return [(name, words) for name, words in categories if words]


def load_keywords(folder):  # folder = תיקיית הנתונים של התוכנה
    """קורא את קובץ מילות המפתח שליד התוכנה; אם אינו קיים או ריק – ברירת המחדל."""
    path = os.path.join(folder, KEYWORDS_FILE)
    try:
        with open(path, encoding="utf-8-sig") as f:
            categories = parse_keywords(f.read())
        if categories:
            return categories
    except OSError:
        pass
    return parse_keywords(DEFAULT_KEYWORDS)


def _pattern(words):
    parts = []
    for word in sorted(words, key=len, reverse=True):
        body = r"[\s\-]+".join(re.escape(p) for p in re.split(r"[\s\-]+", word) if p)
        parts.append(body)
    return re.compile("(?<![%s])%s(?:%s)%s(?![%s\"'׳״])" % (HEB, PREFIX, "|".join(parts), SUFFIX, HEB))


def classify(paragraphs, categories, max_gap=1.5):
    """paragraphs = רשימה של (התחלה, סוף, טקסט). מחזיר מילון: שם נושא -> רשימת פסקאות.

    פסקה שייכת לנושא שבו נמצאו הכי הרבה מילות מפתח (בשוויון – לנושא שקודם בסדר).
    פסקה בלי מילות מפתח שממשיכה ברצף את הפסקה שלפניה נשארת באותו נושא.
    """
    patterns = [(name, _pattern(words)) for name, words in categories]
    groups = {name: [] for name, _ in categories}
    groups[OTHER] = []
    prev_name, prev_end = OTHER, None
    for para in paragraphs:
        start, end, text = para
        best, best_hits = None, 0
        for name, pattern in patterns:
            hits = len(pattern.findall(text))
            if hits > best_hits:
                best, best_hits = name, hits
        if best is None:
            continued = prev_end is not None and start - prev_end <= max_gap
            best = prev_name if continued else OTHER
        groups[best].append(para)
        prev_name, prev_end = best, end
    return groups
