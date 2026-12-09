// בדיקות התוסף לאוטוקד שלא דורשות אוטוקד
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using Tiktin.MeterRoom.Engine;
using Tiktin.MeterRoom.Geom;
using Tiktin.MeterRoom.Ui;

static class Program
{
    static int fails;
    static void Check(string what, bool ok, string info = "") { if (!ok) fails++; Console.WriteLine((ok ? "ok   " : "FAIL ") + what + " " + info); }
    static bool Near(double a, double b, double t = 0.01) => Math.Abs(a - b) <= t;

    static List<V2> Rect(double x, double y, double w, double h, double ang = 0)
    {
        var c = Math.Cos(ang); var s = Math.Sin(ang);
        V2 R(double px, double py) => new V2(x + px * c - py * s, y + px * s + py * c);
        return new List<V2> { R(0, 0), R(w, 0), R(w, h), R(0, h) };
    }

    static Inputs Case(int units)
    {
        var p = new Inputs { Height = BuildingHeight.Lt29, Units = units, PubSize = "3X63" };
        var s = Layout.Suggest(p); p.F1000 = s.F1000; p.F2 = s.F2; p.F0 = s.F0;
        return p;
    }

    [STAThread]
    static int Main(string[] args)
    {
        if (args.Contains("--ui")) return Ui(args);

        // 1. חדר מלבני 290×320 ס"מ בשרטוט במ"מ, הדלת באמצע הקיר הקצר (x=1000)
        var raw = new RawRoom { Outer = Rect(1000, 2000, 2900, 3200), Door = new V2(1000, 2000 + 1600) };
        var g = RoomFromOutline.Make(raw, 10);
        Check("rect mm", g.Error == null && g.Rect, g.Error);
        Check("rect dims", Near(g.W, 320) && Near(g.L, 290), $"W={g.W} L={g.L}");
        Check("rect door centre", Near(g.DoorC, 160), $"DoorC={g.DoorC}");
        Check("rect origin cm", Near(g.O.X, 100) && (Near(g.O.Y, 200) || Near(g.O.Y, 520)), $"O=({g.O.X},{g.O.Y})");
        // אותו מקרה כמו בבדיקת הרוויט (30 דירות, רוחב 320) – אורך 290
        var pl = Planner.Make(Case(30), g);
        Check("rect plan ok", pl.Ok && pl.Rect && pl.R.L == 290, $"L={pl.R?.L} ok={pl.Ok}");
        bool inside = pl.Items.All(c => { var q = c.Back; return q.X >= 100 - 0.01 && q.X <= 390 + 0.01 && q.Y >= 200 - 0.01 && q.Y <= 520 + 0.01; });
        Check("rect items inside", inside);

        // 2. אותו חדר בס"מ ובמטרים – אותה תוצאה
        var gcm = RoomFromOutline.Make(new RawRoom { Outer = Rect(100, 200, 290, 320), Door = new V2(100, 360) }, 1);
        var gm = RoomFromOutline.Make(new RawRoom { Outer = Rect(1, 2, 2.9, 3.2), Door = new V2(1, 3.6) }, 0.01);
        Check("cm == mm", Near(gcm.W, g.W) && Near(gcm.L, g.L) && Near(gcm.DoorC, g.DoorC));
        Check("m == mm", Near(gm.W, g.W) && Near(gm.L, g.L) && Near(gm.DoorC, g.DoorC));

        // 3. יחידות שגויות – הודעה ולא חישוב
        var bad = RoomFromOutline.Make(new RawRoom { Outer = Rect(0, 0, 2900, 3200) }, 0.01);
        Check("wrong units error", bad.Error != null && bad.Error.Contains("יחידות"), bad.Error);

        // 4. חדר מסובב 30° – אותו חישוב
        var rr = Rect(0, 0, 2900, 3200, Math.PI / 6);
        var gr = RoomFromOutline.Make(new RawRoom { Outer = rr, Door = (rr[0] + rr[3]) * 0.5 }, 10);
        var plr = Planner.Make(Case(30), gr);
        Check("rotated rect", gr.Rect && Near(gr.W, 320) && Near(gr.L, 290) && Near(gr.DoorC, 160) && plr.Ok && plr.R.L == 290, $"W={gr.W} L={gr.L} DoorC={gr.DoorC}");

        // 5. חדר בצורת L (לא מלבני) – העמדה לאורך הקירות
        var Lr = new List<V2> { new V2(0, 0), new V2(6000, 0), new V2(6000, 2000), new V2(2500, 2000), new V2(2500, 4000), new V2(0, 4000) };
        var gl = RoomFromOutline.Make(new RawRoom { Outer = Lr, Door = new V2(1250, 4000) }, 10);
        var pll = Planner.Make(Case(30), gl);
        Check("L room poly", !gl.Rect && pll.PR != null, $"items={pll.Items.Count} ok={pll.Ok}");
        Check("L room fits", pll.Ok, string.Join(" | ", pll.Warn));

        // 6. עמוד מבודד בתוך החדר – חדר לא מלבני, הארונות עוקפים
        var gh = RoomFromOutline.Make(new RawRoom { Outer = Rect(0, 0, 4000, 3200), Holes = { Rect(1500, 50, 400, 400) }, Door = new V2(0, 1600) }, 10);
        var plh = Planner.Make(Case(30), gh);
        Check("column hole", !gh.Rect && gh.Holes.Count == 1 && plh.Items.Count > 0, $"items={plh.Items.Count} ok={plh.Ok}");
        bool clear = plh.Items.All(c => !c.Body.P.Any(q => q.X > 150 && q.X < 190 && q.Y > 5 && q.Y < 45));
        Check("column avoided", clear);

        // 7. חדר קטן מדי – הצעות לשינוי
        var gs = RoomFromOutline.Make(new RawRoom { Outer = Rect(0, 0, 2400, 2200), Door = new V2(0, 1100) }, 10);
        var pc = Case(30);
        var pls = Planner.Make(pc, gs);
        var fx = Planner.Fixes(pc, gs); var adv = Planner.SizeAdvice(pc, gs);
        Check("small room not ok", !pls.Ok, string.Join(" | ", pls.Warn));
        Check("small room advice", fx.Count > 0 || adv != null, (fx.Count > 0 ? string.Join(" / ", fx.Select(f => f.Text)) : "") + " " + adv);

        // 8. חדר מוצע מפינה וכיוון
        var gp = RoomFromOutline.Proposed(Case(30), new V2(0, 0), new V2(0, 5000), 10, out double len);
        Check("proposed", gp.Rect && len == 290 && Near(gp.V.X, 1) && Near(gp.U.Y, 1), $"len={len}");

        Console.WriteLine(fails == 0 ? "OK – כל הבדיקות עברו" : $"{fails} כשלים");
        return fails == 0 ? 0 : 1;
    }

    // הצגת החלון מחוץ לאוטוקד וצילום שלו: --ui <קובץ PNG> [רוחב גובה]
    static int Ui(string[] args)
    {
        var rest = args.Where(a => a != "--ui").ToArray();
        string png = rest.Length > 0 ? rest[0] : "ui.png";
        double w = rest.Length > 2 ? double.Parse(rest[1]) : 1280, h = rest.Length > 2 ? double.Parse(rest[2]) : 680;
        var app = new Application();
        RawRoom Fake() => new RawRoom { Outer = Rect(0, 0, 2400, 2200), Door = new V2(0, 1100), Source = "פוליליין" };
        var win = new MainWindow("mm", Fake, Fake) { Width = w, Height = h, WindowStartupLocation = WindowStartupLocation.Manual, Left = 0, Top = 0 };
        win.ContentRendered += (s, e) =>
        {
            var units = Find<System.Windows.Controls.TextBox>(win).FirstOrDefault(t => t.HorizontalAlignment == HorizontalAlignment.Stretch);
            if (units != null) units.Text = "30";
            var pick = Find<System.Windows.Controls.Button>(win).FirstOrDefault(b => (b.Content as string) == "בחירת פוליליין סגור");
            pick?.RaiseEvent(new RoutedEventArgs(System.Windows.Controls.Primitives.ButtonBase.ClickEvent));
            win.Dispatcher.BeginInvoke(new Action(() =>
            {
                var rtb = new RenderTargetBitmap((int)win.ActualWidth, (int)win.ActualHeight, 96, 96, PixelFormats.Pbgra32);
                rtb.Render((Visual)win.Content);
                var enc = new PngBitmapEncoder(); // התוכן מימין לשמאל מצולם הפוך – היפוך חזרה לצילום
                var flip = new TransformedBitmap(rtb, new ScaleTransform(-1, 1));
                enc.Frames.Add(BitmapFrame.Create(flip));
                using (var f = File.Create(png)) enc.Save(f);
                var sv = Find<System.Windows.Controls.ScrollViewer>(win).First();
                Console.WriteLine($"window {win.ActualWidth}x{win.ActualHeight} · content {sv.ExtentWidth:0}x{sv.ExtentHeight:0} viewport {sv.ViewportWidth:0}x{sv.ViewportHeight:0} · horizontal overflow: {sv.ExtentWidth > sv.ViewportWidth + 1}");
                win.Close();
            }), System.Windows.Threading.DispatcherPriority.ApplicationIdle);
        };
        app.Run(win);
        return 0;
    }

    static IEnumerable<T> Find<T>(DependencyObject root) where T : DependencyObject
    {
        int n = VisualTreeHelper.GetChildrenCount(root);
        for (int i = 0; i < n; i++)
        {
            var c = VisualTreeHelper.GetChild(root, i);
            if (c is T t) yield return t;
            foreach (var x in Find<T>(c)) yield return x;
        }
    }
}
