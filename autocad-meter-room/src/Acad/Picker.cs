// בחירת החדר בשרטוט: פוליליין סגור, או לחיצה בתוך החדר (זיהוי גבול כמו ב-BOUNDARY), דלת, ועמודים/ציוד קיים.
// כל הנקודות מוחזרות ביחידות השרטוט במערכת העולם (WCS).
using System;
using System.Collections.Generic;
using System.Linq;
using Autodesk.AutoCAD.ApplicationServices;
using Autodesk.AutoCAD.DatabaseServices;
using Autodesk.AutoCAD.EditorInput;
using Autodesk.AutoCAD.Geometry;
using Tiktin.MeterRoom.Engine;
using Tiktin.MeterRoom.Geom;

namespace Tiktin.MeterRoom.Acad
{
    public static class Picker
    {
        static V2 V(Point3d p) => new V2(p.X, p.Y);
        static Point3d Wcs(Editor ed, Point3d ucs) => ucs.TransformBy(ed.CurrentUserCoordinateSystem);

        /// <summary>נקודות לאורך עקומה סגורה (קשתות – מחולקות לקטעים).</summary>
        public static List<V2> Sample(Curve c)
        {
            var pts = new List<V2>();
            if (c is Polyline pl)
            {
                int n = pl.NumberOfVertices, segs = pl.Closed ? n : n - 1;
                for (int i = 0; i < segs; i++)
                {
                    pts.Add(V(pl.GetPoint3dAt(i)));
                    if (pl.GetSegmentType(i) == SegmentType.Arc)
                        for (int k = 1; k < 12; k++) pts.Add(V(pl.GetPointAtParameter(i + k / 12.0)));
                }
                if (!pl.Closed && n > 0) pts.Add(V(pl.GetPoint3dAt(n - 1)));
                return pts;
            }
            if (c is Polyline2d || c is Polyline3d)
            {
                double s = c.StartParam, e = c.EndParam;
                for (double t = s; t < e - 1e-9; t += 1.0 / 12) pts.Add(V(c.GetPointAtParameter(t)));
                return pts;
            }
            {
                double s = c.StartParam, e = c.EndParam;
                for (int k = 0; k < 96; k++) pts.Add(V(c.GetPointAtParameter(s + (e - s) * k / 96.0)));
                return pts;
            }
        }

        static bool IsClosed(Curve c)
        {
            if (c is Polyline pl && pl.Closed) return true;
            try { return c.Closed || c.StartPoint.DistanceTo(c.EndPoint) < 1e-6 * Math.Max(1, c.StartPoint.GetAsVector().Length); } catch { return false; }
        }

        static double Area(List<V2> P) { double s = 0; for (int i = 0; i < P.Count; i++) s += P[i].Cross(P[(i + 1) % P.Count]); return Math.Abs(s / 2); }
        static bool InPoly(V2 p, List<V2> P)
        {
            bool c = false;
            for (int i = 0, j = P.Count - 1; i < P.Count; j = i++)
                if (((P[i].Y > p.Y) != (P[j].Y > p.Y)) && (p.X < (P[j].X - P[i].X) * (p.Y - P[i].Y) / (P[j].Y - P[i].Y) + P[i].X)) c = !c;
            return c;
        }

        /// <summary>בחירת פוליליין סגור. null = בוטל.</summary>
        public static RawRoom PickPolyline(Document doc)
        {
            var ed = doc.Editor;
            var o = new PromptEntityOptions("\nבחרו פוליליין סגור של חדר המונים (הקו הפנימי של הקירות): ");
            o.SetRejectMessage("\nיש לבחור פוליליין.");
            o.AddAllowedClass(typeof(Polyline), true); o.AddAllowedClass(typeof(Polyline2d), true); o.AddAllowedClass(typeof(Polyline3d), true);
            var r = ed.GetEntity(o);
            if (r.Status != PromptStatus.OK) return null;
            var raw = new RawRoom { Source = "פוליליין" };
            using (var tr = doc.Database.TransactionManager.StartOpenCloseTransaction())
            {
                var c = (Curve)tr.GetObject(r.ObjectId, OpenMode.ForRead);
                if (!IsClosed(c)) raw.Error = "הפוליליין שנבחר לא סגור. סגרו אותו (PEDIT ← Close) או השתמשו ב\"לחיצה בתוך החדר\".";
                else raw.Outer = Sample(c);
                tr.Commit();
            }
            if (raw.Error == null) { DoorAndObstacles(doc, raw); }
            return raw;
        }

        /// <summary>לחיצה בתוך החדר – זיהוי הגבול (כמו BOUNDARY), כולל עמודים מבודדים בתוכו. null = בוטל.</summary>
        public static RawRoom PickInside(Document doc)
        {
            var ed = doc.Editor;
            var pr = ed.GetPoint(new PromptPointOptions("\nלחצו בתוך חדר המונים: "));
            if (pr.Status != PromptStatus.OK) return null;
            var pt = Wcs(ed, pr.Value);
            var raw = new RawRoom { Source = "גבול שזוהה בלחיצה" };
            DBObjectCollection objs = null;
            try { objs = ed.TraceBoundary(pt, true); } catch { objs = null; }
            if (objs == null || objs.Count == 0) { raw.Error = "לא נמצא גבול סגור סביב הנקודה. בדקו שקירות החדר סגורים, או בחרו פוליליין."; return raw; }
            var loops = new List<List<V2>>();
            foreach (DBObject ob in objs)
            {
                try { if (ob is Curve c) { var s = Sample(c); if (s.Count >= 3) loops.Add(s); } }
                finally { ob.Dispose(); }
            }
            if (loops.Count == 0) { raw.Error = "הגבול שזוהה לא נקרא. בחרו פוליליין סגור."; return raw; }
            var outer = loops.Where(l => InPoly(V(pt), l)).OrderBy(Area).FirstOrDefault() ?? loops.OrderByDescending(Area).First();
            raw.Outer = outer;
            raw.Holes = loops.Where(l => l != outer && InPoly(l[0], outer)).ToList();
            DoorAndObstacles(doc, raw);
            return raw;
        }

        static void DoorAndObstacles(Document doc, RawRoom raw)
        {
            var ed = doc.Editor;
            var po = new PromptPointOptions("\nלחצו ליד דלת הכניסה לחדר (Enter – בלי דלת: הקיר הקצר הוא קיר הכניסה): ") { AllowNone = true };
            var d = ed.GetPoint(po);
            if (d.Status == PromptStatus.OK) raw.Door = V(Wcs(ed, d.Value));

            var so = new PromptSelectionOptions { MessageForAdding = "\nבחרו עמודים או ציוד קיים בתוך החדר שהארונות צריכים לעקוף (Enter – אין): " };
            var sr = ed.GetSelection(so);
            if (sr.Status != PromptStatus.OK || sr.Value == null) return;
            using (var tr = doc.Database.TransactionManager.StartOpenCloseTransaction())
            {
                foreach (SelectedObject s in sr.Value)
                {
                    if (s == null) continue;
                    var e = tr.GetObject(s.ObjectId, OpenMode.ForRead) as Entity; if (e == null) continue;
                    List<V2> pts = null; string name = e.GetType().Name;
                    try
                    {
                        if (e is Curve c && IsClosed(c)) { pts = Sample(c); name = "קו סגור"; }
                        else
                        {
                            var ex = e.GeometricExtents;
                            pts = new List<V2> { new V2(ex.MinPoint.X, ex.MinPoint.Y), new V2(ex.MaxPoint.X, ex.MinPoint.Y), new V2(ex.MaxPoint.X, ex.MaxPoint.Y), new V2(ex.MinPoint.X, ex.MaxPoint.Y) };
                            if (e is BlockReference br) name = "בלוק " + BlockName(tr, br);
                        }
                    }
                    catch { pts = null; }
                    if (pts != null && pts.Count >= 3) raw.Obstacles.Add(new Obstacle { Name = name, Pts = pts });
                }
                tr.Commit();
            }
        }

        static string BlockName(Transaction tr, BlockReference br)
        {
            try { var id = br.IsDynamicBlock ? br.DynamicBlockTableRecord : br.BlockTableRecord; return ((BlockTableRecord)tr.GetObject(id, OpenMode.ForRead)).Name; } catch { return ""; }
        }

        /// <summary>חדר מוצע: פינת הכניסה משמאל ונקודה לאורך הקיר השמאלי. false = בוטל.</summary>
        public static bool PickCornerAndDirection(Document doc, out V2 a, out V2 b)
        {
            var ed = doc.Editor; a = b = default(V2);
            var r1 = ed.GetPoint(new PromptPointOptions("\nחדר מוצע: לחצו על הפינה הפנימית של החדר בקיר הכניסה, בצד שמאל למי שנכנס: "));
            if (r1.Status != PromptStatus.OK) return false;
            var o2 = new PromptPointOptions("\nלחצו נקודה לאורך הקיר השמאלי – בכיוון אורך החדר (פנימה מהכניסה): ") { UseBasePoint = true, BasePoint = r1.Value, UseDashedLine = true };
            var r2 = ed.GetPoint(o2);
            if (r2.Status != PromptStatus.OK) return false;
            a = V(Wcs(ed, r1.Value)); b = V(Wcs(ed, r2.Value));
            return true;
        }
    }
}
