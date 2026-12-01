# עלייה מהירה: תהליך הציור הראשון מופעל כבר בתחילת ההפעלה, לפני טעינת הממשק,
# כך שעד שהחלון מופיע הוא כבר מוכן לצייר. מודול קל בכוונה – בלי ממשק גרפי ובלי מנוע ה-PDF.
worker = None        # (תהליך, צינור עבודות, צינור תוצאות) – נאסף על ידי RenderPool


def start():
    global worker
    try:
        import multiprocessing as mp
        from render_worker import worker_main
        ctx = mp.get_context("spawn")
        jr, jw = ctx.Pipe(duplex=False)
        rr, rw = ctx.Pipe(duplex=False)
        p = ctx.Process(target=worker_main, args=(jr, rw, 0), daemon=True)
        p.start()
        worker = (p, jw, rr)
    except Exception:
        worker = None


def take():
    global worker
    w, worker = worker, None
    return w
