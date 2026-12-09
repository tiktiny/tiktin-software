// מקווי השרטוט לחדר של המנוע: המרת יחידות השרטוט לס"מ, זיהוי חדר מלבני (כמו בתוסף הרוויט) וקיר הכניסה.
// בלי תלות באוטוקד – נבדק ב-test.
using System;
using System.Collections.Generic;
using System.Linq;
using Tiktin.MeterRoom.Engine;

namespace Tiktin.MeterRoom.Geom
{
    /// <summary>חדר כפי שנקרא מהשרטוט – ביחידות השרטוט (מערכת העולם).</summary>
    public class RawRoom
    {
        public List<V2> Outer;
        public List<List<V2>> Holes = new List<List<V2>>();
        public List<Obstacle> Obstacles = new List<Obstacle>();
        public V2? Door;
        public string Source;    // תיאור קצר: "פוליליין" / "גבול שזוהה"
        public string Error;
    }

    public static class Units
    {
        // יחידות שרטוט בס"מ אחד
        public static readonly (string Key, string Name, double PerCm)[] All =
        {
            ("mm", "מילימטר", 10), ("cm", "סנטימטר", 1), ("m", "מטר", 0.01), ("in", "אינץ׳", 1 / 2.54),
        };
        public static double PerCm(string key) => All.FirstOrDefault(u => u.Key == key).PerCm is double d && d > 0 ? d : 10;
    }

    public static class RoomFromOutline
    {
        static double Area(List<V2> P) { double s = 0; for (int i = 0; i < P.Count; i++) s += P[i].Cross(P[(i + 1) % P.Count]); return s / 2; }
        static V2 Cm(V2 p, double perCm) => new V2(p.X / perCm, p.Y / perCm);

        /// <summary>raw ביחידות השרטוט; perCm = כמה יחידות שרטוט בס"מ. התוצאה בס"מ, באותה מערכת צירים (מוכפלת).</summary>
        public static RoomGeom Make(RawRoom raw, double perCm)
        {
            var g = new RoomGeom();
            if (raw == null) { g.Error = "לא נבחר חדר."; return g; }
            if (raw.Error != null) { g.Error = raw.Error; return g; }
            if (raw.Outer == null || raw.Outer.Count < 3) { g.Error = "קו החדר לא סגור או קצר מדי."; return g; }
            var outer = Dedup(raw.Outer.Select(p => Cm(p, perCm)).ToList());
            if (outer.Count < 3) { g.Error = "קו החדר לא סגור או קצר מדי."; return g; }
            double m2 = Math.Abs(Area(outer)) / 10000;
            if (m2 < 1) { g.Error = $"שטח החדר יוצא {m2:0.00} מ״ר – כנראה יחידות השרטוט שגויות (בחרו יחידות אחרות בכרטיס 7)."; return g; }
            if (m2 > 2000) { g.Error = $"שטח החדר יוצא {m2:0} מ״ר – כנראה יחידות השרטוט שגויות (בחרו יחידות אחרות בכרטיס 7)."; return g; }
            g.Outer = outer;
            g.Holes = raw.Holes.Select(h => Dedup(h.Select(p => Cm(p, perCm)).ToList())).Where(h => h.Count >= 3).ToList();
            g.Obstacles = raw.Obstacles.Select(o => new Obstacle { Name = o.Name, Pts = o.Pts.Select(p => Cm(p, perCm)).ToList() }).ToList();
            g.Door = raw.Door.HasValue ? Cm(raw.Door.Value, perCm) : (V2?)null;
            g.DoorFound = g.Door.HasValue;

            var P4 = Poly.Simplify(outer);
            if (P4.Count == 4 && g.Holes.Count == 0)
            {
                bool right = true;
                for (int i = 0; i < 4; i++) { var d1 = (P4[(i + 1) % 4] - P4[i]).Norm; var d2 = (P4[(i + 2) % 4] - P4[(i + 1) % 4]).Norm; if (Math.Abs(d1.Dot(d2)) > 0.035) right = false; }
                if (right) { RectFrame(g, P4); g.Rect = true; }
            }
            return g;
        }

        static List<V2> Dedup(List<V2> pts)
        {
            var o = new List<V2>();
            foreach (var p in pts) if (o.Count == 0 || (p - o[o.Count - 1]).Len > 0.05) o.Add(p);
            while (o.Count > 1 && (o[0] - o[o.Count - 1]).Len <= 0.05) o.RemoveAt(o.Count - 1);
            return o;
        }

        static double DistSeg(V2 p, V2 a, V2 b) { var ab = b - a; double L2 = ab.Dot(ab); double t = L2 < 1e-9 ? 0 : Math.Max(0, Math.Min(1, (p - a).Dot(ab) / L2)); return (a + ab * t - p).Len; }

        /// <summary>חדר מלבני: קיר הכניסה = הקרוב לדלת (או הקצר); O = פינת הכניסה בצד שמאל למי שנכנס. (כמו RoomSource.RectFrame ברוויט)</summary>
        static void RectFrame(RoomGeom g, List<V2> c)
        {
            var center = (c[0] + c[1] + c[2] + c[3]) * 0.25;
            int best = 0; double bd = double.MaxValue;
            for (int i = 0; i < 4; i++)
            {
                double v = g.Door.HasValue ? DistSeg(g.Door.Value, c[i], c[(i + 1) % 4]) : (c[(i + 1) % 4] - c[i]).Len;
                if (v < bd) { bd = v; best = i; }
            }
            V2 p0 = c[best], p1 = c[(best + 1) % 4], mid = (p0 + p1) * 0.5;
            var inward = (center - mid).Norm; var left = inward.Left;
            var O = (p0 - mid).Dot(left) > 0 ? p0 : p1; var other = O.Equals(p0) ? p1 : p0;
            g.O = O; g.U = inward; g.V = (other - O).Norm; g.W = (other - O).Len;
            g.L = (c[(best + 2) % 4] - c[(best + 1) % 4]).Len;
            g.DoorC = g.Door.HasValue ? Math.Max(0, Math.Min(g.W, (g.Door.Value - O).Dot(g.V))) : g.W / 2;
        }

        /// <summary>חדר מוצע מפינה וכיוון (ביחידות שרטוט) – כמו בתוסף הרוויט. a = פינת הכניסה משמאל, b = נקודה לאורך הקיר השמאלי.</summary>
        public static RoomGeom Proposed(Inputs p, V2 a, V2 b, double perCm, out double lengthCm)
        {
            var r0 = Layout.Build(p, p.Width); lengthCm = r0.L;
            var u = (b - a).Norm; var v = new V2(u.Y, -u.X);
            return new RoomGeom { Rect = true, O = Cm(a, perCm), U = u, V = v, W = p.Width, L = r0.L, DoorC = p.Width / 2, DoorFound = true };
        }
    }
}
