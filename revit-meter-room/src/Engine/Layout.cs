// חישוב חדר המונים – העתקה נאמנה של אפליקציה 1.1 (meter-room/index.html):
// הצעת פילרים (suggest), סידור בשתי דפנות (build), מרחק מול דלת פתוחה (clearanceCheck),
// מילוט ליד דלת החדר (escapeGap) וחורים ברצפה (holesOf / manHoles). כל המידות בס"מ.
using System;
using System.Collections.Generic;
using System.Linq;

namespace Tiktin.MeterRoom.Engine
{
    public enum BuildingHeight { Lt29, H29to42, H42to128 }

    /// <summary>מידות פריט ציוד (ניתנות לשינוי בחלון).</summary>
    public class EqDim
    {
        public string Key, Name;
        public double W, D, H, Door1, Door2;   // Door2 > 0 רק בפילר 1000 (דלת שמאל + ימין)
        public EqDim Clone() => (EqDim)MemberwiseClone();
    }

    public class Inputs
    {
        public BuildingHeight Height = BuildingHeight.Lt29;
        public int Units;
        public string PubSize = "3X63";
        public bool PubFromBase;
        public int F1000, F2, F0;
        public int F1000Width = 144;
        public bool HasBase; public string BaseSize = "3X400";
        public bool HasComm; public List<string> CommSizes = new List<string> { "3X25" };
        public bool HasPv; public string PvSize = "3X100";
        // מרווחים ובטיחות
        public double Gap = 15, SgLe = 10, MinClear = 62, RoomDoor = 80, Escape = 65, Reserve = 10, Width = 320, WallOff = 4;
        public bool MbTop, MbNoDoor;
        public Dictionary<string, EqDim> Eq = Layout.DefaultEq();
        // חורים ברצפה
        public bool Holes = true, ManHole = true;
        public Dictionary<string, double[]> HoleSize = Layout.DefaultHoles();
        public double HoleOff = 10, ManSize = 80;
        public bool AvoidExisting = true;   // ציוד קיים בחדר הוא מכשול

        public Inputs Clone()
        {
            var q = (Inputs)MemberwiseClone();
            q.CommSizes = new List<string>(CommSizes);
            q.Eq = Eq.ToDictionary(k => k.Key, k => k.Value.Clone());
            q.HoleSize = HoleSize.ToDictionary(k => k.Key, k => (double[])k.Value.Clone());
            return q;
        }
    }

    public class Extra { public bool Pair, Gt; public int Amps; public string Label; public string K; public int Meters; }

    /// <summary>פריט מוצב על דופן.</summary>
    public class Item
    {
        public string K, Label, Name, Apts;
        public char Wall;              // 'A' או 'B'
        public double Start, End, W;   // לאורך הדופן, מהכניסה
        public double? GapBefore;
        public int No, Amps, Meters;
        public bool Comm, Top;
        public Item Copy() => (Item)MemberwiseClone();
    }

    public class WallRes { public List<Item> Items = new List<Item>(); public double Len, EscGap; }

    public class Hole
    {
        public char Wall; public string K, Text;
        public double Along, FromWall, SizeAlong, SizeDepth;   // Along = מרכז הפתח לאורך הדופן; FromWall = מרחק השפה הקרובה מהקיר
        public bool Man;                                        // פתח אדם 80×80 (מיקום בקואורדינטות חדר: X לאורך, Y לרוחב)
        public double X1, Y1, X2, Y2;
    }

    public class Result
    {
        public int A, B, N12, N6, Meters;
        public WallRes WA, WB;
        public double Raw, L, ResActual, RoomLen, Width;
        public List<string> Msg = new List<string>(), Warn = new List<string>();
        public double ReqWidth, WorstClear; public string WorstText;
        public bool Ok = true;
        public List<Hole> Holes = new List<Hole>();
        public double Total;
        public IEnumerable<Item> All => WA.Items.Concat(WB.Items);
    }

    public static class Layout
    {
        public static readonly string[] Sizes = { "3X25", "3X40", "3X63", "3X80", "3X100", "3X125", "3X160", "3X200", "3X250", "3X315", "3X400", "3X500", "3X630", "3X800", "3X910" };
        public static readonly string[] Keys = { "f1000", "f2", "f0", "c12", "c6", "me", "mb" };

        public static Dictionary<string, EqDim> DefaultEq() => new Dictionary<string, EqDim>
        {
            ["f1000"] = new EqDim { Key = "f1000", Name = "פילר 1000", W = 144, D = 46, H = 153, Door1 = 81, Door2 = 61 },
            ["f2"] = new EqDim { Key = "f2", Name = "פילר 2 רגיל", W = 115, D = 34, H = 135, Door1 = 60 },
            ["f0"] = new EqDim { Key = "f0", Name = "פילר 0", W = 62, D = 34, H = 135, Door1 = 61 },
            ["c12"] = new EqDim { Key = "c12", Name = "ארון 12 מונים", W = 115, D = 34, H = 204, Door1 = 60 },
            ["c6"] = new EqDim { Key = "c6", Name = "ארון 6 מונים", W = 62, D = 34, H = 204, Door1 = 62 },
            ["me"] = new EqDim { Key = "me", Name = "ארון מדידה", W = 68, D = 42, H = 115, Door1 = 68 },
            ["mb"] = new EqDim { Key = "mb", Name = "מפסק ראשי", W = 60, D = 30, H = 60, Door1 = 60 },
        };

        // טבלת המשרד "פתחים לארונות חברת חשמל": [לאורך הקיר, עומק]
        public static Dictionary<string, double[]> DefaultHoles() => new Dictionary<string, double[]>
        {
            ["c6"] = new double[] { 40, 20 }, ["c12"] = new double[] { 40, 20 }, ["f0"] = new double[] { 50, 30 },
            ["f2"] = new double[] { 90, 30 }, ["f1000"] = new double[] { 110, 35 }, ["mb"] = new double[] { 30, 20 },
            ["me"] = new double[] { 40, 20 }, ["meBig"] = new double[] { 60, 30 },
        };

        public static readonly Dictionary<BuildingHeight, string> PubDefault = new Dictionary<BuildingHeight, string>
        { [BuildingHeight.Lt29] = "3X63", [BuildingHeight.H29to42] = "3X200", [BuildingHeight.H42to128] = "3X400" };

        public const int FillerLimit = 600, AptGroup = 36, AptGroupA = 315, F1000A = 1000;
        public const double MeBigHeight = 170;

        public static int Amps(string sz) { if (string.IsNullOrEmpty(sz)) return 0; var p = sz.Split('X'); return p.Length > 1 && int.TryParse(p[1], out var a) ? a : 0; }

        // ---------- מידות ודלתות
        static Inputs P;
        static double W(string k) => P.Eq[k].W;
        static double Off(string k) => (k == "mb" || k == "f1000") ? 0 : P.WallOff;
        public static int Doors(Inputs p, string k)
        {
            if (k == "mb" && p.MbNoDoor) return 0;
            var e = p.Eq[k];
            if (e.Door2 > 0) return 2;
            return e.Door1 >= e.W * 0.9 ? 1 : 2;
        }
        public static double[] Leaves(Inputs p, string k)
        {
            int n = Doors(p, k); var e = p.Eq[k];
            if (n == 0) return new double[0];
            if (n == 1) return new[] { e.Door1 };
            return new[] { e.Door1, e.Door2 > 0 ? e.Door2 : e.Door1 };
        }
        static double DoorLen(string k) { var l = Leaves(P, k); return l.Length == 0 ? 0 : l.Max(); }
        public static double MbDepth(int a) => a <= 160 ? 30 : a <= 500 ? 40 : 50;
        static bool MbOnTop(int a) => P.MbTop && a > 0 && a <= 315;
        public static double Depth(Inputs p, Item it)
        {
            if (it.K == "mb" && it.Amps > 0) return (p.MbTop && it.Amps <= 315) ? 40 : MbDepth(it.Amps);
            return p.Eq[it.K].D;
        }
        public static double Offset(Inputs p, string k) => (k == "mb" || k == "f1000") ? 0 : p.WallOff;
        static double Reach(Item it) => Off(it.K) + Depth(P, it) + DoorLen(it.K);

        // ---------- מיקום החיבור הציבורי
        public class Placement { public int Slot, MLe, MGt; public string Txt; }
        public static Placement PubPlacement(string sz)
        {
            if (sz == "none") return new Placement { Txt = "אין חיבור ציבורי בניין בחדר – הציבורי מוזן מחיבור המרתף." };
            int a = Amps(sz);
            if (a <= 100) return new Placement { Slot = 1, Txt = $"חיבור ציבורי {sz} – מונה בארון המונים (תופס מקום אחד)." };
            if (a <= 315) return new Placement { MLe = 1, Txt = $"חיבור ציבורי {sz} – ארון מדידה עד 3X315 + מפסק ראשי." };
            return new Placement { MGt = 1, Txt = $"חיבור ציבורי {sz} – ארון מדידה מעל 3X315 + מפסק ראשי." };
        }
        public static string PubVal(Inputs p) => (p.PubFromBase || string.IsNullOrEmpty(p.PubSize)) ? "none" : p.PubSize;
        public static string BaseVal(Inputs p) => p.HasBase ? p.BaseSize : "none";
        public static string PvVal(Inputs p) => p.HasPv ? p.PvSize : "none";

        class Conn { public string T; public int A; }
        static List<Conn> ConnAmps(Inputs p)
        {
            var L = new List<Conn>();
            if (PubVal(p) != "none") L.Add(new Conn { T = "ציבורי בניין " + PubVal(p), A = Amps(PubVal(p)) });
            if (BaseVal(p) != "none") L.Add(new Conn { T = "מרתף " + BaseVal(p), A = Amps(BaseVal(p)) });
            if (p.HasComm) for (int i = 0; i < p.CommSizes.Count; i++) L.Add(new Conn { T = $"מסחר {i + 1} {p.CommSizes[i]}", A = Amps(p.CommSizes[i]) });
            if (PvVal(p) != "none") L.Add(new Conn { T = "PV " + PvVal(p), A = Amps(PvVal(p)) });
            return L;
        }

        public class Suggestion { public int F1000, F2, F0; public int Total; public List<string> Msg = new List<string>(); }
        /// <summary>הצעת המערכת לפילרים הראשיים – לפי כללי המשרד.</summary>
        public static Suggestion Suggest(Inputs p)
        {
            var s = new Suggestion(); int units = p.Units;
            int groups = (int)Math.Ceiling(units / (double)AptGroup), aptA = groups * AptGroupA;
            var conn = ConnAmps(p); int connA = conn.Sum(c => c.A), total = aptA + connA;
            s.Total = total;
            s.Msg.Add($"חישוב זרם: {units} דירות ← {groups} × {AptGroupA}A = {aptA}A" +
                (conn.Count > 0 ? " + " + string.Join(" + ", conn.Select(c => c.T + " (" + c.A + "A)")) + $" = {total}A." : $" – סה\"כ {total}A."));
            if (p.Height == BuildingHeight.H42to128 || total > FillerLimit)
            {
                s.F1000 = Math.Max(1, (int)Math.Ceiling(total / (double)F1000A));
                s.Msg.Add(total > FillerLimit ? $"סה\"כ מעל {FillerLimit}A – פילר 1000 ({s.F1000}, פילר אחד לכל {F1000A}A)." : $"בניין מעל 42 מ׳ – פילר 1000 ({s.F1000}).");
            }
            else if (p.Height == BuildingHeight.Lt29)
            {
                if (units < AptGroup) s.Msg.Add($"בניין עד 29 מ׳ עם פחות מ-{AptGroup} דירות ועד {FillerLimit}A – לא נדרש פילר ראשי.");
                else { s.F0 = 1; s.Msg.Add($"בניין עד 29 מ׳, עד {FillerLimit}A – מוצע פילר 0."); }
            }
            else { s.F2 = 1; s.Msg.Add($"בניין 29–42 מ׳, עד {FillerLimit}A – מוצע פילר 2."); }
            return s;
        }

        public static void ApplyF1000Width(Inputs p)
        {
            var e = p.Eq["f1000"];
            if (p.F1000Width == 160) { e.W = 160; e.Door1 = 80; e.Door2 = 80; }
            else { e.W = 144; e.Door1 = 81; e.Door2 = 61; }
        }

        // ---------- ציוד נוסף בסדר השעון אחרי מוני הדירות
        public static List<Extra> Extras(Inputs p, out int pubSlot)
        {
            var ex = new List<Extra>();
            var plPub = PubPlacement(PubVal(p)); var plBase = PubPlacement(BaseVal(p));
            if (plPub.MLe + plPub.MGt > 0) ex.Add(new Extra { Pair = true, Gt = plPub.MGt > 0, Amps = Amps(PubVal(p)), Label = "ציבורי בניין" });
            if (plBase.MLe + plBase.MGt > 0) ex.Add(new Extra { Pair = true, Gt = plBase.MGt > 0, Amps = Amps(BaseVal(p)), Label = "מרתף" });
            int commMeters = 0;
            if (p.HasComm) for (int i = 0; i < p.CommSizes.Count; i++)
                {
                    int a = Amps(p.CommSizes[i]);
                    if (a <= 100) commMeters++; else ex.Add(new Extra { Pair = true, Gt = a > 315, Amps = a, Label = $"מסחר {i + 1}" });
                }
            int pvMeter = 0;
            if (PvVal(p) != "none") { int a = Amps(PvVal(p)); if (a <= 100) pvMeter = 1; else ex.Add(new Extra { Pair = true, Gt = a > 315, Amps = a, Label = "PV" }); }
            string small = commMeters > 0 && pvMeter > 0 ? "מסחר + PV" : pvMeter > 0 ? "PV" : "מסחר";
            for (int left = commMeters + pvMeter; left > 0;)
            {
                int n = left > 6 ? Math.Min(12, left) : left;
                ex.Add(new Extra { K = n > 6 ? "c12" : "c6", Meters = n, Label = small }); left -= n;
            }
            pubSlot = plPub.Slot + plBase.Slot;
            return ex;
        }

        static WallRes LayoutWall(List<Item> items, double gap, double startGap, double endGap)
        {
            var r = new WallRes();
            if (items.Count == 0) { r.Len = 0; return r; }
            double x = 0;
            for (int i = 0; i < items.Count; i++)
            {
                var it = items[i].Copy();
                double g = i == 0 ? startGap : (it.GapBefore ?? gap);
                double start = x + g, w = W(it.K);
                it.Name = P.Eq[it.K].Name + (string.IsNullOrEmpty(it.Label) ? "" : " – " + it.Label);
                it.W = w; it.Start = start; it.End = start + w;
                r.Items.Add(it);
                x = Math.Max(x, start + w);
            }
            r.Len = x + endGap;
            return r;
        }

        // מילוט: קצה הדלת הפתוחה של הארון הקרוב לכניסה – לפחות 65 מהמשקוף הרחוק
        static double EscapeGap(Item it, double farJamb)
        {
            double dy = farJamb - Reach(it);
            return dy >= P.Escape ? 0 : Math.Ceiling(Math.Sqrt(P.Escape * P.Escape - Math.Max(0, dy) * Math.Max(0, dy)));
        }

        /// <summary>
        /// סידור הציוד. width = רוחב החדר (קיר הכניסה); doorCenter = מרכז דלת החדר מדופן A (null = באמצע);
        /// roomLen = אורך חדר קיים (null = חדר מוצע – האורך מחושב).
        /// </summary>
        public static Result Build(Inputs p, double width, double? doorCenter = null, double? roomLen = null)
        {
            P = p;
            var res = new Result { Width = width };
            var ex = Extras(p, out int pubSlot);
            int meters = p.Units + pubSlot;
            int n12 = meters <= 0 ? 0 : meters / 12 + (meters % 12 > 6 ? 1 : 0);
            int n6 = (meters > 0 && meters % 12 != 0 && meters % 12 <= 6) ? 1 : 0;
            double dc = doorCenter ?? width / 2;
            double farA = dc + p.RoomDoor / 2, farB = (width - dc) + p.RoomDoor / 2;

            var fixedA = new List<Item>();
            for (int i = 0; i < p.F1000; i++) fixedA.Add(new Item { K = "f1000" });
            for (int i = 0; i < p.F2; i++) fixedA.Add(new Item { K = "f2" });
            for (int i = 0; i < p.F0; i++) fixedA.Add(new Item { K = "f0" });
            var tailB = new List<Item>();
            for (int i = 0; i < n6; i++) tailB.Add(new Item { K = "c6" });
            foreach (var e in ex)
            {
                if (e.Pair)
                {
                    tailB.Add(new Item { K = "me", Label = e.Label, Amps = e.Amps });
                    tailB.Add(new Item { K = "mb", GapBefore = e.Gt ? 10 : (MbOnTop(e.Amps) ? -W("mb") / 2 : p.SgLe), Label = e.Label, Amps = e.Amps, Top = MbOnTop(e.Amps) });
                }
                else tailB.Add(new Item { K = e.K, Comm = true, Meters = e.Meters, Label = e.Label });
            }

            WallRes bestA = null, bestB = null; double bestL = 0, bestD = 0; int bestAc = 0;
            for (int a = 0; a <= n12; a++)
            {
                var itA = new List<Item>(fixedA); for (int i = 0; i < a; i++) itA.Add(new Item { K = "c12" });
                var itB = new List<Item>(); for (int i = 0; i < n12 - a; i++) itB.Add(new Item { K = "c12" }); itB.AddRange(tailB);
                double sA = itA.Count > 0 ? Math.Max(p.Gap, EscapeGap(itA[0], farA)) : p.Gap;
                double eB = itB.Count > 0 ? Math.Max(p.Gap, EscapeGap(itB[itB.Count - 1], farB)) : p.Gap;
                var A = LayoutWall(itA, p.Gap, sA, p.Gap); var B = LayoutWall(itB, p.Gap, p.Gap, eB);
                A.EscGap = sA; B.EscGap = eB;
                double L = Math.Max(A.Len, B.Len), d = Math.Abs(A.Len - B.Len);
                if (bestA == null || L < bestL || (L == bestL && d < bestD)) { bestA = A; bestB = B; bestL = L; bestD = d; bestAc = a; }
            }
            res.A = bestAc; res.B = n12 - bestAc; res.N12 = n12; res.N6 = n6; res.Meters = meters;
            res.WA = bestA; res.WB = bestB;
            res.Raw = bestL;
            res.L = Math.Ceiling(res.Raw / 10) * 10 + p.Reserve;
            res.ResActual = res.L - res.Raw;
            res.RoomLen = roomLen ?? res.L;
            foreach (var it in res.WA.Items) it.Wall = 'A';
            // דופן B סודרה בכיוון השעון מהקצה הרחוק – המרה למרחק מהכניסה
            foreach (var it in res.WB.Items) { it.Wall = 'B'; double s0 = it.Start; it.Start = res.RoomLen - it.End; it.End = res.RoomLen - s0; }

            // מספור ארונות מונים: דופן A משמאל לימין, ואחר כך דופן B; 12 דירות לארון
            int no = 0;
            var aptCabs = res.WA.Items.Concat(res.WB.Items).Where(it => !it.Comm && (it.K == "c12" || it.K == "c6")).ToList();
            foreach (var it in aptCabs)
            {
                no++; int from = (no - 1) * 12 + 1, to = Math.Min(no * 12, meters);
                int aTo = Math.Min(to, p.Units); bool hasPub = to > p.Units && from <= meters;
                string apt = from <= aTo ? (from == aTo ? $"{from}" : $"{from}–{aTo}") : "";
                it.No = no; it.Apts = apt + (hasPub ? (apt.Length > 0 ? " + ציבורי" : "ציבורי") : "");
            }
            int cn = 0;
            foreach (var it in res.WB.Items.Where(i => i.Comm))
            {
                no++; it.No = no; int n = it.K == "c12" ? Math.Min(12, it.Meters) : it.Meters;
                it.Apts = $"{(string.IsNullOrEmpty(it.Label) ? "מסחר" : it.Label)} {cn + 1}–{cn + n}"; cn += n;
            }

            Check(res, p, width, roomLen);
            if (p.Holes) res.Holes = HolesOf(res, p, dc);
            return res;
        }

        static void Check(Result r, Inputs p, double width, double? roomLen)
        {
            // מרחק מול דלת פתוחה: לפחות MinClear לקיר ממול או לדלת הפתוחה ממול
            double worst = double.MaxValue, reqW = 0; string wt = null;
            var pairs = new[] { (r.WA.Items, r.WB.Items), (r.WB.Items, r.WA.Items) };
            foreach (var (mine, opp) in pairs)
                foreach (var it in mine)
                {
                    var o = opp.Where(q => q.Start < it.End && q.End > it.Start).ToList();
                    double oppReach = o.Count > 0 ? o.Max(Reach) : 0;
                    reqW = Math.Max(reqW, Reach(it) + oppReach + p.MinClear);
                    double clear = width - Reach(it) - oppReach;
                    if (clear < worst) { worst = clear; wt = it.Name + (o.Count > 0 ? " מול " + o.OrderByDescending(Reach).First().Name : " מול הקיר"); }
                }
            r.ReqWidth = Math.Ceiling(reqW / 10) * 10;
            r.WorstClear = worst == double.MaxValue ? width : worst;
            r.WorstText = wt;
            if (r.All.Any() && r.WorstClear < p.MinClear)
            {
                r.Ok = false;
                r.Warn.Add($"מרחק מול דלת פתוחה {Math.Round(r.WorstClear)} ס\"מ ({wt}) – נדרש לפחות {p.MinClear}. רוחב חדר נדרש: {r.ReqWidth} ס\"מ.");
            }
            if (roomLen.HasValue && r.L > roomLen.Value + 0.5)
            {
                r.Ok = false;
                r.Warn.Add($"החדר קצר מדי: אורך הציוד הנדרש {Math.Round(r.Raw)} ס\"מ + רזרבה = {r.L} ס\"מ, ואורך החדר {Math.Round(roomLen.Value)} ס\"מ.");
            }
            r.Msg.Add($"מונים: {r.Meters} · ארונות 12: {r.N12} (A: {r.A}, B: {r.B}) · ארונות 6: {r.N6}");
            r.Msg.Add($"אורך חדר נדרש: {r.L} ס\"מ (ציוד {Math.Round(r.Raw)} + רזרבה {Math.Round(r.ResActual)}) · רוחב: {Math.Round(width)} ס\"מ · רוחב מינימלי: {r.ReqWidth} ס\"מ");
            if (r.WA.EscGap > p.Gap) r.Msg.Add($"דופן A: הארון הראשון הוזז {Math.Round(r.WA.EscGap)} ס\"מ מקיר הכניסה – מילוט 65 ס\"מ מהמשקוף.");
            if (r.WB.EscGap > p.Gap) r.Msg.Add($"דופן B: הארון האחרון הוזז {Math.Round(r.WB.EscGap)} ס\"מ מקיר הכניסה – מילוט 65 ס\"מ מהמשקוף.");
        }

        // ---------- חורים ברצפה כפולה (קואורדינטות חדר: X לאורך מהכניסה, Y מדופן A לכיוון דופן B)
        static List<Hole> HolesOf(Result r, Inputs p, double doorCenter)
        {
            var outL = new List<Hole>(); double width = r.Width;
            var cabRects = new List<double[]>();
            foreach (var it in r.All)
            {
                double dep = Depth(p, it), off = Offset(p, it.K);
                double y1 = off, y2 = off + dep;
                cabRects.Add(it.Wall == 'A' ? new[] { it.Start, y1, it.End, y2 } : new[] { it.Start, width - y2, it.End, width - y1 });
                string hk = it.K == "me" ? (it.Amps > 315 ? "meBig" : "me") : it.K;
                if (!p.HoleSize.TryGetValue(hk, out var sz) || sz[0] <= 0 || sz[1] <= 0) continue;
                double m = (it.Start + it.End) / 2;
                double o1 = it.K == "mb" ? off + dep / 2 - sz[1] / 2 : p.HoleOff;
                var h = new Hole { Wall = it.Wall, K = it.K, Along = m, FromWall = o1, SizeAlong = sz[0], SizeDepth = sz[1], Text = $"{sz[0]}×{sz[1]}" };
                h.X1 = m - sz[0] / 2; h.X2 = m + sz[0] / 2;
                if (it.Wall == 'A') { h.Y1 = o1; h.Y2 = o1 + sz[1]; } else { h.Y1 = width - o1 - sz[1]; h.Y2 = width - o1; }
                outL.Add(h);
            }
            if (p.ManHole) outL.AddRange(ManHoles(r, p, doorCenter, cabRects));
            return outL;
        }

        static bool Overlap(double[] a, double[] b, double t = 0.5) => a[0] < b[2] - t && b[0] < a[2] - t && a[1] < b[3] - t && b[1] < a[3] - t;

        static List<Hole> ManHoles(Result r, Inputs p, double dc, List<double[]> cabs)
        {
            double L = r.RoomLen, Wd = r.Width, S = p.ManSize, g = p.HoleOff;
            int n = L * Wd / 10000 > 20 ? 2 : 1;
            var doorZ = new[] { -1.0, dc - p.RoomDoor / 2 - 10, 120, dc + p.RoomDoor / 2 + 10 };   // X: 0..120 מהכניסה
            var found = new List<double[]>();
            bool Bad(double[] q)
            {
                if (q[0] < -0.01 || q[1] < -0.01 || q[2] > L + 0.01 || q[3] > Wd + 0.01) return true;
                if (cabs.Any(c => Overlap(q, new[] { c[0] - 10, c[1] - 10, c[2] + 10, c[3] + 10 }))) return true;
                if (Overlap(q, doorZ)) return true;
                return found.Any(a => Overlap(q, new[] { a[0] - 30, a[1] - 30, a[2] + 30, a[3] + 30 }));
            }
            for (int i = 0; i < n; i++)
            {
                // 1. פינה – 10 ס"מ משני הקירות, הרחוקה מהדלת קודם
                var cands = new List<double[]>
                {
                    new[] { g, g, g + S, g + S }, new[] { L - g - S, g, L - g, g + S },
                    new[] { g, Wd - g - S, g + S, Wd - g }, new[] { L - g - S, Wd - g - S, L - g, Wd - g },
                };
                cands = cands.OrderByDescending(q => Math.Sqrt(Math.Pow((q[0] + q[2]) / 2, 2) + Math.Pow((q[1] + q[3]) / 2 - dc, 2))).ToList();
                // 2. אחרת – לאורך הקיר הרחוק או קיר הכניסה, 10 ס"מ ממנו
                for (double t = 0; t <= Wd - S; t += 5) { cands.Add(new[] { L - g - S, t, L - g, t + S }); }
                for (double t = 0; t <= Wd - S; t += 5) { cands.Add(new[] { g, t, g + S, t + S }); }
                var hit = cands.FirstOrDefault(q => !Bad(q));
                if (hit == null) break;
                found.Add(hit);
            }
            return found.Select(q => new Hole { Man = true, K = "man", X1 = q[0], Y1 = q[1], X2 = q[2], Y2 = q[3], SizeAlong = S, SizeDepth = S, Text = $"{S}×{S}" }).ToList();
        }

        public static string DoorText(Inputs p, string k)
        {
            var L = Leaves(p, k);
            if (L.Length == 0) return "ללא דלת";
            if (L.Length == 1) return L[0].ToString();
            return L[0] == L[1] ? $"2×{L[0]}" : $"{L[0]}+{L[1]}";
        }
    }
}
