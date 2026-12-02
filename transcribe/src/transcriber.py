# -*- coding: utf-8 -*-
"""תמלול עברי במחשב עצמו, עם המודל הפתוח של ivrit.ai, ועריכת התמלול לפי נושאים."""
import html
import os
import threading

import topics

MODEL_NAME = "ivrit-ai/whisper-large-v3-turbo-ct2"
RLM = "‏"   # סימן כיווניות – כדי שכל שורה תוצג מימין לשמאל
FULL = "התמלול המלא לפי סדר הישיבה"

_model = None


def _folder_size(folder):
    total = 0
    for base, _dirs, files in os.walk(folder):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(base, name))
            except OSError:
                pass
    return total


def ensure_model(model_dir, on_status, on_progress):
    """מוריד את מודל התמלול בפעם הראשונה (כ-1.6 ג'יגה) ומחזיר את התיקייה שלו."""
    done_flag = os.path.join(model_dir, "download.complete")
    if os.path.exists(done_flag):
        return model_dir
    from huggingface_hub import HfApi, snapshot_download
    os.makedirs(model_dir, exist_ok=True)
    on_status("מוריד את מודל התמלול העברי (פעם אחת בלבד, כ-1.6 ג'יגה)...")
    total = 0
    try:
        info = HfApi().model_info(MODEL_NAME, files_metadata=True)
        total = sum((s.size or 0) for s in info.siblings)
    except Exception:
        pass
    stop = threading.Event()

    def watch():
        while not stop.wait(1.0):
            if total:
                fraction = min(0.99, _folder_size(model_dir) / total)
                on_progress(fraction)
                on_status("מוריד את מודל התמלול העברי (פעם אחת בלבד)... %d%%" % (fraction * 100))

    threading.Thread(target=watch, daemon=True).start()
    try:
        snapshot_download(MODEL_NAME, local_dir=model_dir)
    except Exception as exc:
        raise RuntimeError("הורדת מודל התמלול נכשלה. בדקו את החיבור לאינטרנט ונסו שוב. (%s)" % exc)
    finally:
        stop.set()
    with open(done_flag, "w") as f:
        f.write("ok")
    on_progress(0.0)
    return model_dir


def _attempts():
    import ctranslate2
    options = []
    try:
        if ctranslate2.get_cuda_device_count() > 0:
            options.append(("cuda", "float16"))   # כרטיס מסך של NVIDIA – מהיר בהרבה
    except Exception:
        pass
    options.append(("cpu", "int8"))
    return options


def transcribe(path, model_dir, on_progress=lambda fraction: None, on_status=lambda text: None,
               fast=False):
    """מחזיר רשימה של (התחלה, סוף, טקסט). מנסה כרטיס מסך, ואם נכשל – מעבד רגיל."""
    global _model
    model_path = ensure_model(model_dir, on_status, on_progress)
    from faster_whisper import WhisperModel

    attempts = [None] if _model is not None else _attempts()
    threads = max(4, (os.cpu_count() or 8) // 2)
    last_error = None
    for attempt in attempts:
        try:
            if attempt is not None:
                on_status("טוען את מודל התמלול...")
                _model = WhisperModel(model_path, device=attempt[0], compute_type=attempt[1],
                                      cpu_threads=threads)
            on_status("מתמלל...")
            segments, info = _model.transcribe(
                path, language="he", vad_filter=True,
                beam_size=1 if fast else 5,     # מצב מהיר: בלי בדיקת חלופות – מהיר יותר, קצת פחות מדויק
                condition_on_previous_text=False)
            result = []
            for seg in segments:
                text = seg.text.strip()
                if text:
                    result.append((seg.start, seg.end, text))
                if info.duration:
                    on_progress(min(1.0, seg.end / info.duration))
            on_progress(1.0)
            return result
        except Exception as exc:
            last_error = exc
            _model = None
    raise last_error


def stamp(seconds):
    seconds = int(seconds)
    return "%02d:%02d:%02d" % (seconds // 3600, seconds % 3600 // 60, seconds % 60)


def to_paragraphs(segments, max_gap=1.5, max_chars=450):
    """מאחד קטעים קצרים לפסקאות קריאות. מחזיר רשימה של (התחלה, סוף, טקסט)."""
    paragraphs = []
    start = prev_end = None
    text = ""
    for seg_start, seg_end, seg_text in segments:
        if text and (seg_start - prev_end > max_gap or len(text) + len(seg_text) > max_chars):
            paragraphs.append((start, prev_end, text))
            text = ""
        if not text:
            start = seg_start
        text = (text + " " + seg_text).strip()
        prev_end = seg_end
    if text:
        paragraphs.append((start, prev_end, text))
    return paragraphs


def to_sections(segments, categories):
    """רשימה של (שם פרק, פסקאות): קודם הנושאים בסדר שנקבע, אחר כך השאר, ובסוף התמלול המלא."""
    paragraphs = to_paragraphs(segments)
    if not paragraphs:
        return []
    groups = topics.classify(paragraphs, categories)
    sections = [(name, groups[name]) for name, _words in categories]
    sections.append((topics.OTHER, groups[topics.OTHER]))
    sections.append((FULL, paragraphs))
    return sections


def to_text(sections, title=""):
    lines = [RLM + title, ""] if title else []
    if not sections:
        lines.append(RLM + "לא זוהה דיבור בהקלטה.")
    for name, paragraphs in sections:
        lines += [RLM + "=" * 60, RLM + name, RLM + "=" * 60, ""]
        if not paragraphs:
            lines += [RLM + "לא נמצאו קטעים בנושא זה.", ""]
        for start, _end, text in paragraphs:
            lines += [RLM + "[" + stamp(start) + "]", RLM + text, ""]
    return "\r\n".join(lines)


def to_html(sections, title=""):
    """תצוגת התמלול בחלון, בצבעי טיקטין."""
    out = ['<div dir="rtl">']
    if title:
        out.append('<p style="font-size:15pt;font-weight:700;color:#17364c;margin:0 0 6px 0">%s</p>'
                   % html.escape(title))
    if not sections:
        out.append('<p style="color:#5b6b76">לא זוהה דיבור בהקלטה.</p>')
    for name, paragraphs in sections:
        out.append('<p style="font-size:13pt;font-weight:700;color:#c8202f;margin:18px 0 0 0">%s</p><hr>'
                   % html.escape(name))
        if not paragraphs:
            out.append('<p style="color:#5b6b76;margin:4px 0">לא נמצאו קטעים בנושא זה.</p>')
        for start, _end, text in paragraphs:
            out.append('<p style="margin:8px 0"><span style="color:#5b6b76;font-size:9pt">%s</span><br>%s</p>'
                       % (stamp(start), html.escape(text)))
    out.append("</div>")
    return "".join(out)
