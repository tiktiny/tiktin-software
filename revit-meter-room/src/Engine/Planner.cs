// תכנון אחד לחלון ולהעמדה: חדר מלבני – החישוב המדויק של 1.1; חדר בכל צורה – Poly.Fit.
// ואם לא נכנס – חיפוש שינוי שיעבוד (כמו ב-1.1: מפסק מעל ארון המדידה וללא דלת, 60 במקום 62, הקטנת מרווח מפסק↔מדידה).
using System;
using System.Collections.Generic;
using System.Linq;

namespace Tiktin.MeterRoom.Engine
{
    public class RoomGeom
    {
        public bool Rect; public V2 O, U, V; public double W, L, DoorC; public bool DoorFound;
        public List<V2> Outer; public List<List<V2>> Holes; public V2? Door;
        public List<Obstacle> Obstacles = new List<Obstacle>();   // ציוד קיים בחדר (במודל הנוכחי)
        public string Error;
    }

    public class Obstacle { public string Name; public List<V2> Pts; }

    public class Plan
    {
        public bool Ok, Rect; public List<string> Msg = new List<string>(), Warn = new List<string>();
        public List<Placed> Items = new List<Placed>(); public List<PlacedHole> Holes = new List<PlacedHole>();
        public Result R; public PolyResult PR;
    }

    public class Fix { public string Text; public Action<Inputs> Apply; }

    public static class Planner
    {
        /// <summary>g == null → חדר מוצע (מלבני, רוחב מהחלון, אורך מחושב) במערכת צירים מקומית.</summary>
        public static Plan Make(Inputs p, RoomGeom g)
        {
            var pl = new Plan();
            bool obs = g != null && p.AvoidExisting && g.Obstacles.Count > 0;
            if (g == null || (g.Rect && !obs))
            {
                pl.Rect = true;
                double w = g == null ? p.Width : g.W;
                var r = g == null ? Layout.Build(p, w) : Layout.Build(p, w, g.DoorC, g.L > 0 ? g.L : (double?)null);
                pl.R = r; pl.Ok = r.Ok; pl.Msg.AddRange(r.Msg); pl.Warn.AddRange(r.Warn);
                var O = g == null ? new V2(0, 0) : g.O; var U = g == null ? new V2(1, 0) : g.U; var V = g == null ? new V2(0, 1) : g.V;
                V2 At(double x, double y) => O + U * x + V * y;
                foreach (var it in r.All)
                {
                    double dep = Layout.Depth(p, it), off = Layout.Offset(p, it.K), a = (it.Start + it.End) / 2;
                    pl.Items.Add(new Placed { It = it, Dep = dep, Off = off, Back = it.Wall == 'A' ? At(a, off) : At(a, w - off), Face = it.Wall == 'A' ? V : V.Neg });
                }
                foreach (var h in r.Holes)
                {
                    if (h.Man) pl.Holes.Add(new PlacedHole { H = h, Origin = At((h.X1 + h.X2) / 2, h.Y1), Face = V.Neg });
                    else if (h.Wall == 'A') pl.Holes.Add(new PlacedHole { H = h, Origin = At(h.Along, h.FromWall), Face = V.Neg });
                    else pl.Holes.Add(new PlacedHole { H = h, Origin = At(h.Along, w - h.FromWall), Face = V });
                }
            }
            else
            {
                var pr = Poly.Fit(p, g.Outer, obs ? g.Holes.Concat(g.Obstacles.Select(o => o.Pts)).ToList() : g.Holes, g.Door);
                if (obs) pr.Msg.Add("ציוד קיים בחדר נלקח בחשבון: " + string.Join(", ", g.Obstacles.Select(o => o.Name)) + ".");
                pl.PR = pr; pl.Ok = pr.Ok; pl.Msg.AddRange(pr.Msg); pl.Warn.AddRange(pr.Warn);
                pl.Items = pr.Items; pl.Holes = pr.Holes;
            }
            return pl;
        }

        /// <summary>שינויים שבעזרתם החדר עובר – לפי הסדר של 1.1.</summary>
        public static List<Fix> Fixes(Inputs p, RoomGeom g)
        {
            var outL = new List<Fix>();
            if (Make(p, g).Ok) return outL;
            var ex = Layout.Extras(p, out _);
            bool smallPair = ex.Any(e => e.Pair && e.Amps <= 315);
            var cands = new List<Fix>();
            if (smallPair && !(p.MbTop && p.MbNoDoor))
                cands.Add(new Fix { Text = "מפסק ראשי מעל ארון המדידה וללא דלת (חיבורים עד 3X315)", Apply = q => { q.MbTop = true; q.MbNoDoor = true; } });
            if (p.MinClear > 60)
                cands.Add(new Fix { Text = "הקטנת המרחק מול דלת ארון פתוחה ל-60 ס״מ (המינימום של חח״י)", Apply = q => q.MinClear = 60 });
            if (smallPair && !p.MbTop)
                foreach (var s in new double[] { 5, 0, -10, -20, -30 })
                    if (s < p.SgLe) { double v = s; cands.Add(new Fix { Text = $"הקטנת המרווח בין ארון מדידה למפסק ראשי ל-{v} ס״מ" + (v < 0 ? " (חפיפה – המפסק מעל)" : ""), Apply = q => q.SgLe = v }); }
            if (p.F1000 > 0 && p.F1000Width == 160)
                cands.Add(new Fix { Text = "פילר 1000 ברוחב 144 במקום 160", Apply = q => { q.F1000Width = 144; Layout.ApplyF1000Width(q); } });
            if (p.Gap > 15)
                cands.Add(new Fix { Text = "מרווח בין ארונות 15 ס״מ (החובה)", Apply = q => q.Gap = 15 });

            bool Pass(params Fix[] fx) { var q = p.Clone(); foreach (var f in fx) f.Apply(q); return Make(q, g).Ok; }
            foreach (var c in cands) if (Pass(c)) { outL.Add(c); if (outL.Count >= 3) break; }
            if (outL.Count == 0)
                for (int i = 0; i < cands.Count && outL.Count == 0; i++)
                    for (int j = i + 1; j < cands.Count; j++)
                        if (Pass(cands[i], cands[j])) { var a = cands[i]; var b = cands[j]; outL.Add(new Fix { Text = a.Text + " + " + b.Text, Apply = q => { a.Apply(q); b.Apply(q); } }); break; }
            if (outL.Count == 0)
            {
                var all = cands.ToArray();
                if (all.Length > 1 && Pass(all)) outL.Add(new Fix { Text = string.Join(" + ", all.Select(c => c.Text)), Apply = q => { foreach (var c in all) c.Apply(q); } });
            }
            return outL;
        }

        /// <summary>כמה חסר בחדר (כשאין שינוי שעוזר).</summary>
        public static string SizeAdvice(Inputs p, RoomGeom g)
        {
            var pl = Make(p, g);
            if (pl.Ok) return null;
            if (pl.Rect && pl.R != null)
            {
                var r = pl.R; var t = new List<string>();
                if (g != null && g.L > 0 && r.L > g.L + 0.5) t.Add($"להאריך את החדר ב-{Math.Ceiling(r.L - g.L)} ס״מ (לפחות {r.L})");
                if (r.WorstClear < p.MinClear) t.Add($"להרחיב את החדר ל-{r.ReqWidth} ס״מ");
                return t.Count == 0 ? null : "שינוי בחדר: " + string.Join(", ", t) + ".";
            }
            if (pl.PR != null && pl.PR.Left.Count > 0)
            {
                double need = pl.PR.Left.Sum(i => p.Eq[i.K].W + p.Gap);
                return $"שינוי בחדר: חסר כ-{Math.Ceiling(need / 10) * 10} ס״מ של קיר פנוי לארונות שלא נכנסו – להגדיל את החדר או לבחור \"חדר מוצע\".";
            }
            return null;
        }
    }
}
