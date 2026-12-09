// קריאת חדרים מהמודל ומהקישורים: צורת החדר (כל צורה), עמודים בתוכו ודלת הכניסה
using System;
using System.Collections.Generic;
using System.Linq;
using Autodesk.Revit.DB;
using Autodesk.Revit.DB.Architecture;
using Tiktin.MeterRoom.Engine;

namespace Tiktin.MeterRoom.RevitSide
{
    public class RoomRef
    {
        public Room Room; public RevitLinkInstance Link; public Transform T = Transform.Identity;
        public string Display;
        public override string ToString() => Display;
    }

    /// <summary>מערכת צירים של חדר מלבני / מוצע (לשרטוט החדר המוצע).</summary>
    public class RoomFrame
    {
        public XYZ O, U, V; public double WidthCm, LengthCm, DoorCenterCm; public bool DoorFound;
        public const double Cm = 1 / 30.48;
        public XYZ At(double xCm, double yCm) => O + U * (xCm * Cm) + V * (yCm * Cm);
    }

    public static class RoomSource
    {
        public static List<RoomRef> Collect(Document doc)
        {
            var list = new List<RoomRef>();
            void Add(Document d, RevitLinkInstance link)
            {
                foreach (Room r in new FilteredElementCollector(d).OfCategory(BuiltInCategory.OST_Rooms).WhereElementIsNotElementType().OfType<Room>())
                {
                    if (r.Area <= 0 || r.Location == null) continue;
                    string lvl = r.Level != null ? r.Level.Name : "";
                    string src = link == null ? "מודל" : "קישור " + Short(link.Name);
                    string nm = (r.Name ?? "").Replace(" " + r.Number, "").Trim('‏', ' ');
                    list.Add(new RoomRef { Room = r, Link = link, T = link?.GetTotalTransform() ?? Transform.Identity,
                        Display = $"{r.Number} – {nm} · {lvl} · {src} · {r.Area * 0.09290304:0.0} מ\"ר" });
                }
            }
            Add(doc, null);
            foreach (RevitLinkInstance li in new FilteredElementCollector(doc).OfClass(typeof(RevitLinkInstance)))
            {
                var ld = li.GetLinkDocument(); if (ld == null) continue;
                Add(ld, li);
            }
            return list;
        }

        static string Short(string n) { int i = n.IndexOf(" : "); return i > 0 ? n.Substring(0, i) : n; }
        static V2 V(XYZ p) => new V2(p.X * 30.48, p.Y * 30.48);

        /// <summary>מיקום דלת הכניסה לחדר (מרכז הדלת) בס"מ, אם נמצאה במודל של החדר.</summary>
        public static V2? FindDoor(RoomRef rr)
        {
            var d = rr.Room.Document;
            foreach (FamilyInstance fi in new FilteredElementCollector(d).OfCategory(BuiltInCategory.OST_Doors).WhereElementIsNotElementType().OfType<FamilyInstance>())
            {
                Room a = null, b = null;
                try { a = fi.FromRoom; b = fi.ToRoom; } catch { }
                if (((a != null && a.Id == rr.Room.Id) || (b != null && b.Id == rr.Room.Id)) && fi.Location is LocationPoint lp)
                    return V(rr.T.OfPoint(lp.Point));
            }
            return null;
        }

        /// <summary>צורת החדר: חדר מלבני (אחרי איחוד קטעים ישרים) מקבל מערכת צירים; אחר – פוליגון.</summary>
        static readonly BuiltInCategory[] ObstacleCats = { BuiltInCategory.OST_ElectricalEquipment, BuiltInCategory.OST_MechanicalEquipment, BuiltInCategory.OST_SpecialityEquipment,
            BuiltInCategory.OST_Columns, BuiltInCategory.OST_StructuralColumns, BuiltInCategory.OST_PlumbingFixtures };

        /// <summary>ציוד קיים בחדר (במודל הנוכחי) – טביעת הרגל האמיתית שלו בתוכנית, כמכשול.</summary>
        static List<Obstacle> Obstacles(Document host, RoomRef rr, List<V2> outer)
        {
            var res = new List<Obstacle>();
            double z0 = rr.T.OfPoint(new XYZ(0, 0, rr.Room.Level.Elevation)).Z, z1 = z0 + 3.0 / 0.3048;
            var filter = new ElementMulticategoryFilter(ObstacleCats.ToList());
            foreach (var e in new FilteredElementCollector(host).WherePasses(filter).WhereElementIsNotElementType())
            {
                if (!(e is FamilyInstance fi)) continue;
                if (fi.Symbol?.Family?.Name?.StartsWith(FamilyMaker.Prefix) == true) continue;   // העמדה קודמת של התוסף
                var bb = fi.get_BoundingBox(null); if (bb == null || bb.Max.Z < z0 + 0.03 || bb.Min.Z > z1) continue;
                var c = V((bb.Min + bb.Max) / 2);
                if (!InPoly(c, outer)) continue;
                List<V2> pts = null;
                try
                {
                    var gi = fi.get_Geometry(new Options()).OfType<GeometryInstance>().FirstOrDefault();
                    var lb = gi?.GetSymbolGeometry()?.GetBoundingBox();
                    if (lb != null)
                    {
                        var t = fi.GetTransform();
                        pts = new[] { new XYZ(lb.Min.X, lb.Min.Y, 0), new XYZ(lb.Max.X, lb.Min.Y, 0), new XYZ(lb.Max.X, lb.Max.Y, 0), new XYZ(lb.Min.X, lb.Max.Y, 0) }.Select(q => V(t.OfPoint(q))).ToList();
                    }
                }
                catch { }
                if (pts == null) pts = new List<V2> { V(bb.Min), new V2(bb.Max.X * 30.48, bb.Min.Y * 30.48), V(bb.Max), new V2(bb.Min.X * 30.48, bb.Max.Y * 30.48) };
                res.Add(new Obstacle { Name = fi.Symbol.Family.Name + " : " + fi.Name, Pts = pts });
            }
            return res;
        }

        static bool InPoly(V2 p, List<V2> P)
        {
            bool c = false;
            for (int i = 0, j = P.Count - 1; i < P.Count; j = i++)
                if (((P[i].Y > p.Y) != (P[j].Y > p.Y)) && (p.X < (P[j].X - P[i].X) * (p.Y - P[i].Y) / (P[j].Y - P[i].Y) + P[i].X)) c = !c;
            return c;
        }

        public static RoomGeom Geom(RoomRef rr, V2? doorOverride = null, Document host = null)
        {
            var g = new RoomGeom();
            var loops = rr.Room.GetBoundarySegments(new SpatialElementBoundaryOptions { SpatialElementBoundaryLocation = SpatialElementBoundaryLocation.Finish });
            if (loops == null || loops.Count == 0) { g.Error = "לחדר אין גבולות סגורים במודל."; return g; }
            var polys = new List<List<V2>>();
            foreach (var lp in loops)
            {
                var pts = new List<V2>();
                foreach (var s in lp)
                {
                    var c = s.GetCurve();
                    var tess = c is Line ? new List<XYZ> { c.GetEndPoint(0) } : c.Tessellate().Take(c.Tessellate().Count - 1).ToList();
                    foreach (var q in tess) pts.Add(V(rr.T.OfPoint(q)));
                }
                if (pts.Count >= 3) polys.Add(pts);
            }
            double Area(List<V2> P) { double s = 0; for (int i = 0; i < P.Count; i++) s += P[i].Cross(P[(i + 1) % P.Count]); return Math.Abs(s / 2); }
            var outer = polys.OrderByDescending(Area).First();
            g.Outer = outer; g.Holes = polys.Where(x => x != outer).ToList();
            if (host != null) try { g.Obstacles = Obstacles(host, rr, outer); } catch { }
            g.Door = doorOverride ?? FindDoor(rr); g.DoorFound = g.Door.HasValue;

            var P4 = Poly.Simplify(outer);
            if (P4.Count == 4 && g.Holes.Count == 0)
            {
                bool right = true;
                for (int i = 0; i < 4; i++) { var d1 = (P4[(i + 1) % 4] - P4[i]).Norm; var d2 = (P4[(i + 2) % 4] - P4[(i + 1) % 4]).Norm; if (Math.Abs(d1.Dot(d2)) > 0.035) right = false; }
                if (right) { RectFrame(g, P4); g.Rect = true; }
            }
            return g;
        }

        static double DistSeg(V2 p, V2 a, V2 b) { var ab = b - a; double L2 = ab.Dot(ab); double t = L2 < 1e-9 ? 0 : Math.Max(0, Math.Min(1, (p - a).Dot(ab) / L2)); return (a + ab * t - p).Len; }

        /// <summary>חדר מלבני: קיר הכניסה = הקרוב לדלת (או הקצר); O = פינת הכניסה בצד שמאל למי שנכנס.</summary>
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
    }
}
