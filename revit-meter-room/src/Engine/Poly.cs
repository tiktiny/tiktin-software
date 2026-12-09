// חדר בכל צורה: העמדה לאורך הקירות (מהקיר השמאלי בכניסה, בכיוון השעון) ובדיקת כל ארון לפי הדרישות של 1.1:
// גוף בתוך החדר, מרווח בין ארונות, דלת פתוחה + מרחק פנוי מולה, מילוט מהמשקוף הרחוק, דלת החדר פנויה, וחורים ברצפה.
// כל הקואורדינטות בס"מ במישור התוכנית.
using System;
using System.Collections.Generic;
using System.Linq;

namespace Tiktin.MeterRoom.Engine
{
    public struct V2
    {
        public double X, Y;
        public V2(double x, double y) { X = x; Y = y; }
        public static V2 operator +(V2 a, V2 b) => new V2(a.X + b.X, a.Y + b.Y);
        public static V2 operator -(V2 a, V2 b) => new V2(a.X - b.X, a.Y - b.Y);
        public static V2 operator *(V2 a, double k) => new V2(a.X * k, a.Y * k);
        public double Dot(V2 b) => X * b.X + Y * b.Y;
        public double Cross(V2 b) => X * b.Y - Y * b.X;
        public double Len => Math.Sqrt(X * X + Y * Y);
        public V2 Norm { get { double l = Len; return l < 1e-12 ? this : new V2(X / l, Y / l); } }
        public V2 Left => new V2(-Y, X);
        public V2 Neg => new V2(-X, -Y);
    }

    /// <summary>מלבן מסובב: 4 פינות.</summary>
    public class Quad
    {
        public V2[] P;
        public Quad(V2 s, V2 u, V2 n, double a1, double a2, double o1, double o2)
        { P = new[] { s + u * a1 + n * o1, s + u * a2 + n * o1, s + u * a2 + n * o2, s + u * a1 + n * o2 }; }
        public Quad Shrink(double t)
        {
            var c = (P[0] + P[1] + P[2] + P[3]) * 0.25;
            return new Quad { P = P.Select(q => { var d = q - c; var l = d.Len; return l <= t * 1.5 ? c : c + d.Norm * (l - t * 1.4142); }).ToArray() };
        }
        Quad() { }
    }

    public class Placed { public Item It; public V2 Back, Face; public double Dep, Off; public Quad Body, Swing, Zone; public int Edge; public string Pk; }
    public class PlacedHole { public Hole H; public V2 Origin, Face; }   // Origin = אמצע השפה הקרובה לקיר; Face = כיוון אל הקיר

    public class PolyResult
    {
        public List<Placed> Items = new List<Placed>(); public List<PlacedHole> Holes = new List<PlacedHole>();
        public List<string> Msg = new List<string>(), Warn = new List<string>(); public List<Item> Left = new List<Item>();
        public bool Ok => Left.Count == 0;
        public double Area;
    }

    public static class Poly
    {
        const double Tol = 2.0, DoorBody = 60;

        static bool InsidePt(V2 p, List<V2> P)
        {
            bool c = false;
            for (int i = 0, j = P.Count - 1; i < P.Count; j = i++)
                if (((P[i].Y > p.Y) != (P[j].Y > p.Y)) && (p.X < (P[j].X - P[i].X) * (p.Y - P[i].Y) / (P[j].Y - P[i].Y) + P[i].X)) c = !c;
            return c;
        }
        static bool Inside(V2 p, List<V2> outer, List<List<V2>> holes) => InsidePt(p, outer) && !holes.Any(h => InsidePt(p, h));

        static bool SegCross(V2 a, V2 b, V2 c, V2 d)
        {
            double d1 = (b - a).Cross(c - a), d2 = (b - a).Cross(d - a), d3 = (d - c).Cross(a - c), d4 = (d - c).Cross(b - c);
            return ((d1 > 0 && d2 < 0) || (d1 < 0 && d2 > 0)) && ((d3 > 0 && d4 < 0) || (d3 < 0 && d4 > 0));
        }

        static bool QuadInRoom(Quad q, List<V2> outer, List<List<V2>> holes)
        {
            var s = q.Shrink(Tol);
            if (!s.P.All(p => Inside(p, outer, holes))) return false;
            foreach (var loop in new[] { outer }.Concat(holes))
                for (int i = 0; i < loop.Count; i++)
                {
                    var a = loop[i]; var b = loop[(i + 1) % loop.Count];
                    for (int k = 0; k < 4; k++) if (SegCross(a, b, s.P[k], s.P[(k + 1) % 4])) return false;
                    if (InsidePt(a, s.P.ToList())) return false;
                }
            return true;
        }

        static bool Overlap(Quad a, Quad b, double t = 0.5)
        {
            foreach (var q in new[] { a, b })
                for (int i = 0; i < 4; i++)
                {
                    var ax = (q.P[(i + 1) % 4] - q.P[i]).Left.Norm;
                    double amin = a.P.Min(p => p.Dot(ax)), amax = a.P.Max(p => p.Dot(ax)), bmin = b.P.Min(p => p.Dot(ax)), bmax = b.P.Max(p => p.Dot(ax));
                    if (amax <= bmin + t || bmax <= amin + t) return false;
                }
            return true;
        }

        static double DistPtSeg(V2 p, V2 a, V2 b) { var ab = b - a; double L2 = ab.Dot(ab); double t = L2 < 1e-9 ? 0 : Math.Max(0, Math.Min(1, (p - a).Dot(ab) / L2)); return (a + ab * t - p).Len; }
        static double DistPtQuad(V2 p, Quad q)
        {
            if (InsidePt(p, q.P.ToList())) return 0;
            double d = double.MaxValue; for (int i = 0; i < 4; i++) d = Math.Min(d, DistPtSeg(p, q.P[i], q.P[(i + 1) % 4])); return d;
        }

        /// <summary>איחוד קטעים כמעט ישרים (עד 6°) והסרת קטעים זעירים.</summary>
        public static List<V2> Simplify(List<V2> pts)
        {
            var P = new List<V2>(pts);
            bool ch = true;
            while (ch && P.Count > 3)
            {
                ch = false;
                for (int i = 0; i < P.Count && P.Count > 3; i++)
                {
                    var a = P[(i - 1 + P.Count) % P.Count]; var b = P[i]; var c = P[(i + 1) % P.Count];
                    double l1 = (b - a).Len, l2 = (c - b).Len;
                    bool tiny = l1 < 3 || l2 < 3;
                    double ang = Math.Abs(Math.Asin(Math.Max(-1, Math.Min(1, (b - a).Norm.Cross((c - b).Norm)))));
                    bool straight = (b - a).Dot(c - b) > 0 && ang < 6 * Math.PI / 180;
                    // קטע זעיר שאינו ישר – רק אם הסטייה של b מהקו a-c קטנה
                    bool smallDev = DistPtSeg(b, a, c) < 4;
                    if (straight || (tiny && smallDev)) { P.RemoveAt(i); ch = true; break; }
                }
            }
            return P;
        }

        static double Area(List<V2> P) { double s = 0; for (int i = 0; i < P.Count; i++) s += P[i].Cross(P[(i + 1) % P.Count]); return s / 2; }

        class Unit { public List<Item> Items = new List<Item>(); public List<double> Gaps = new List<double>(); }

        /// <summary>רשימת היחידות לפי סדר 1.1 (פילרים, ארונות 12, ארון 6, מדידה+מפסק, מסחר) עם מספור.</summary>
        static List<Unit> Units(Inputs p)
        {
            var ex = Layout.Extras(p, out int pubSlot);
            int meters = p.Units + pubSlot;
            int n12 = meters <= 0 ? 0 : meters / 12 + (meters % 12 > 6 ? 1 : 0);
            int n6 = (meters > 0 && meters % 12 != 0 && meters % 12 <= 6) ? 1 : 0;
            var U = new List<Unit>();
            void One(Item it) { var u = new Unit(); u.Items.Add(it); U.Add(u); }
            for (int i = 0; i < p.F1000; i++) One(new Item { K = "f1000" });
            for (int i = 0; i < p.F2; i++) One(new Item { K = "f2" });
            for (int i = 0; i < p.F0; i++) One(new Item { K = "f0" });
            int no = 0;
            void Apt(string k)
            {
                no++; int from = (no - 1) * 12 + 1, to = Math.Min(no * 12, meters), aTo = Math.Min(to, p.Units); bool hasPub = to > p.Units && from <= meters;
                string apt = from <= aTo ? (from == aTo ? $"{from}" : $"{from}–{aTo}") : "";
                One(new Item { K = k, No = no, Apts = apt + (hasPub ? (apt.Length > 0 ? " + ציבורי" : "ציבורי") : "") });
            }
            for (int i = 0; i < n12; i++) Apt("c12");
            for (int i = 0; i < n6; i++) Apt("c6");
            int cn = 0;
            foreach (var e in ex)
            {
                if (e.Pair)
                {
                    bool top = p.MbTop && e.Amps > 0 && e.Amps <= 315;
                    var u = new Unit(); string pk = "P" + U.Count;
                    u.Items.Add(new Item { K = "me", Label = e.Label, Amps = e.Amps });
                    u.Items.Add(new Item { K = "mb", Label = e.Label, Amps = e.Amps, Top = top });
                    u.Gaps.Add(e.Gt ? 10 : (top ? -p.Eq["mb"].W / 2 : p.SgLe));
                    U.Add(u);
                }
                else { no++; int n = e.K == "c12" ? Math.Min(12, e.Meters) : e.Meters; One(new Item { K = e.K, Comm = true, Meters = e.Meters, Label = e.Label, No = no, Apts = $"{(string.IsNullOrEmpty(e.Label) ? "מסחר" : e.Label)} {cn + 1}–{cn + n}" }); cn += n; }
            }
            foreach (var u in U) foreach (var it in u.Items) it.Name = p.Eq[it.K].Name + (string.IsNullOrEmpty(it.Label) ? "" : " – " + it.Label);
            return U;
        }

        static double DoorLen(Inputs p, string k) { var l = Layout.Leaves(p, k); return l.Length == 0 ? 0 : l.Max(); }

        /// <summary>העמדה בחדר בכל צורה. outer/holes בס"מ; door = מרכז דלת החדר (או null – הקיר הקצר ביותר).</summary>
        public static PolyResult Fit(Inputs p, List<V2> outerIn, List<List<V2>> holes, V2? door)
        {
            var R = new PolyResult();
            var P = Simplify(outerIn);
            if (Area(P) < 0) P.Reverse();          // נגד כיוון השעון
            holes = holes ?? new List<List<V2>>();
            R.Area = Math.Abs(Area(P)) / 10000;
            int N = P.Count;
            V2 Nin(int i) { var u = (P[(i + 1) % N] - P[i]).Norm; return u.Left; }   // פוליגון נגד השעון: שמאל = פנימה

            // קיר הכניסה ומשקופים
            int d = 0; double best = double.MaxValue;
            for (int i = 0; i < N; i++)
            {
                double v = door.HasValue ? DistPtSeg(door.Value, P[i], P[(i + 1) % N]) : (P[(i + 1) % N] - P[i]).Len;
                if (v < best) { best = v; d = i; }
            }
            V2 dS = P[d], dE = P[(d + 1) % N], du = (dE - dS).Norm;
            double dLen = (dE - dS).Len;
            double dc = door.HasValue ? Math.Max(0, Math.Min(dLen, (door.Value - dS).Dot(du))) : dLen / 2;
            double half = p.RoomDoor / 2;
            V2 J1 = dS + du * (dc - half), J2 = dS + du * (dc + half);
            var doorZone = new Quad(dS, du, Nin(d), dc - half, dc + half, 0, 100);

            // סדר הקירות: מהקיר השמאלי למי שנכנס, בכיוון השעון (בפוליגון נגד השעון – אחורה)
            // הנכנס פונה ל-Nin(d); שמאלו = Nin(d).Left = ‎-du → הקודקוד השמאלי הוא dS → הקיר השמאלי הוא d-1, נסרק מ-dS אחורה
            var walk = new List<(V2 S, V2 E, int idx)>();
            for (int k = 1; k < N; k++) { int i = (d - k + N) % N; walk.Add((P[(i + 1) % N], P[i], i)); }
            // לבסוף קיר הכניסה עצמו – משני צדי הדלת
            walk.Add((dS, J1, d)); walk.Add((J2, dE, d));

            var placed = new List<Placed>();
            var units = Units(p);
            int wi = 0; double tStart = p.Gap;
            foreach (var u in units)
            {
                bool ok = false;
                for (int w = wi; w < walk.Count && !ok; w++)
                {
                    var (S, E, idx) = walk[w];
                    V2 uu = (E - S).Norm, n = uu.Neg.Left;   // קיר נסרק מ-S ל-E; פנימה = ימין של הכיוון אחורה...
                    // פנימה: הנורמל של הקלע המקורי
                    n = Nin(idx);
                    double len = (E - S).Len;
                    double t0 = w == wi ? tStart : p.Gap;
                    double totalW = 0; for (int j = 0; j < u.Items.Count; j++) totalW += p.Eq[u.Items[j].K].W + (j > 0 ? u.Gaps[j - 1] : 0);
                    for (double t = t0; t + totalW <= len - p.Gap + 0.01 || (t + totalW <= len + 0.01 && w == walk.Count - 1); t += 1)
                    {
                        var cand = Build(p, u, S, uu, n, t, idx);
                        if (cand == null) continue;
                        if (cand.All(c => Valid(p, c, cand, placed, P, holes, J1, J2, doorZone, idx == d)))
                        {
                            placed.AddRange(cand); ok = true; wi = w;
                            double end = cand.Max(c => (c.Back - S).Dot(uu) + p.Eq[c.It.K].W / 2);
                            tStart = end + p.Gap;
                            break;
                        }
                    }
                }
                if (!ok) R.Left.AddRange(u.Items);
            }
            R.Items = placed;
            foreach (var c in placed) c.It.Wall = 'A';
            R.Msg.Add($"חדר לא מלבני ({N} קירות אחרי איחוד קטעים ישרים), שטח {R.Area:0.0} מ״ר – הארונות הועמדו לאורך הקירות מהקיר השמאלי בכניסה, בכיוון השעון.");
            R.Msg.Add($"הועמדו {placed.Count} פריטים; כל פריט נבדק: בתוך החדר, מרווח {p.Gap} בין ארונות, דלת פתוחה + {p.MinClear} פנויים מולה, מילוט {p.Escape} מהמשקוף הרחוק, דלת החדר פנויה.");
            if (R.Left.Count > 0) R.Warn.Add("לא נכנסו לפי הדרישות: " + string.Join(", ", R.Left.Select(i => i.Name + (i.No > 0 ? " " + i.No : ""))) + ".");

            // חורים
            if (p.Holes)
            {
                foreach (var c in placed)
                {
                    string hk = c.It.K == "me" ? (c.It.Amps > 315 ? "meBig" : "me") : c.It.K;
                    if (!p.HoleSize.TryGetValue(hk, out var sz) || sz[0] <= 0 || sz[1] <= 0) continue;
                    double o1 = c.It.K == "mb" ? c.Off + c.Dep / 2 - sz[1] / 2 : p.HoleOff;
                    var wallPt = c.Back - c.Face * c.Off;
                    R.Holes.Add(new PlacedHole { H = new Hole { K = c.It.K, SizeAlong = sz[0], SizeDepth = sz[1], Text = $"{sz[0]}×{sz[1]}" }, Origin = wallPt + c.Face * o1, Face = c.Face.Neg });
                }
                if (p.ManHole) R.Holes.AddRange(ManHoles(p, P, holes, placed, doorZone, (J1 + J2) * 0.5, R.Area));
            }
            return R;
        }

        static List<Placed> Build(Inputs p, Unit u, V2 S, V2 uu, V2 n, double t, int idx)
        {
            var list = new List<Placed>(); double a = t; string pk = u.Items.Count > 1 ? Guid.NewGuid().ToString() : null;
            for (int j = 0; j < u.Items.Count; j++)
            {
                var it = u.Items[j].Copy();
                if (j > 0) a += u.Gaps[j - 1];
                double w = p.Eq[it.K].W, dep = Layout.Depth(p, it), off = Layout.Offset(p, it.K), dl = DoorLen(p, it.K);
                var c = new Placed { It = it, Face = n, Dep = dep, Off = off, Edge = idx, Pk = pk, Back = S + uu * (a + w / 2) + n * off };
                it.Start = a; it.End = a + w; it.W = w;
                c.Body = new Quad(S, uu, n, a, a + w, off, off + dep);
                c.Swing = new Quad(S, uu, n, a, a + w, off + dep, off + dep + dl);
                c.Zone = new Quad(S, uu, n, a, a + w, off + dep, off + dep + dl + p.MinClear);
                list.Add(c);
                a += w;
            }
            return list;
        }

        static bool Valid(Inputs p, Placed c, List<Placed> unit, List<Placed> placed, List<V2> P, List<List<V2>> holes, V2 J1, V2 J2, Quad doorZone, bool onDoorWall)
        {
            if (!c.It.Top && !QuadInRoom(c.Body, P, holes)) return false;
            if (!QuadInRoom(c.Zone, P, holes)) return false;
            if (!c.It.Top && Overlap(c.Body, doorZone)) return false;
            if (Overlap(c.Zone, doorZone)) return false;
            foreach (var o in placed)
            {
                if (c.Pk != null && o.Pk == c.Pk) continue;
                var grown = Grow(o.Body, p.Gap - 0.5);
                if (!c.It.Top && !o.It.Top && Overlap(c.Body, grown)) return false;
                if (Overlap(c.Zone, o.Body) || Overlap(c.Zone, o.Swing)) return false;
                if (Overlap(o.Zone, c.Body) || Overlap(o.Zone, c.Swing)) return false;
            }
            // מילוט: קצה הדלת הפתוחה – לפחות Escape מהמשקוף הרחוק
            double d1 = DistPtQuad(J1, c.Swing), d2 = DistPtQuad(J2, c.Swing);
            if (Math.Max(d1, d2) < p.Escape) return false;
            if (Math.Min(d1, d2) < 1 && Math.Max(d1, d2) < p.Escape + 10) return false;
            // ארון על קיר הכניסה – לפחות 60 מהדלת
            if (onDoorWall && Math.Min(DistPtQuad(J1, c.Body), DistPtQuad(J2, c.Body)) < DoorBody) return false;
            return true;
        }

        static Quad Grow(Quad q, double g)
        {
            var u = (q.P[1] - q.P[0]).Norm; var n = (q.P[3] - q.P[0]).Norm;
            double a = (q.P[1] - q.P[0]).Len, b = (q.P[3] - q.P[0]).Len;
            return new Quad(q.P[0], u, n, -g, a + g, -g, b + g);
        }

        static IEnumerable<PlacedHole> ManHoles(Inputs p, List<V2> P, List<List<V2>> holes, List<Placed> placed, Quad doorZone, V2 doorC, double area)
        {
            int cnt = area > 20 ? 2 : 1; double S = p.ManSize, g = p.HoleOff; int N = P.Count;
            var found = new List<Quad>();
            var cands = new List<(Quad q, V2 o, V2 face, double score)>();
            for (int i = 0; i < N; i++)
            {
                V2 a = P[i], b = P[(i + 1) % N], uu = (b - a).Norm, n = uu.Left; double len = (b - a).Len;
                for (double t = g; t + S <= len - g + 0.01; t += 5)
                {
                    var q = new Quad(a, uu, n, t, t + S, g, g + S);
                    bool corner = t <= g + 0.01 || t + S >= len - g - 0.01;
                    var mid = (q.P[0] + q.P[2]) * 0.5;
                    cands.Add((q, a + uu * (t + S / 2) + n * g, n.Neg, (corner ? 100000 : 0) + (mid - doorC).Len));
                }
            }
            foreach (var cnd in cands.OrderByDescending(x => x.score))
            {
                if (found.Count >= cnt) break;
                var q = cnd.q;
                if (!QuadInRoom(q, P, holes)) continue;
                if (placed.Any(c => Overlap(q, Grow(c.Body, 10)))) continue;
                if (Overlap(q, doorZone)) continue;
                if (found.Any(f => Overlap(q, Grow(f, 30)))) continue;
                found.Add(q);
                yield return new PlacedHole { H = new Hole { Man = true, K = "man", SizeAlong = S, SizeDepth = S, Text = $"{S}×{S}" }, Origin = cnd.o, Face = cnd.face };
            }
        }
    }
}
