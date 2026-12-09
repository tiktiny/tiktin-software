// העמדת הציוד במודל לפי תוצאת החישוב (חדר מלבני או חדר בכל צורה)
using System;
using System.Collections.Generic;
using System.Linq;
using Autodesk.Revit.DB;
using Autodesk.Revit.DB.Structure;
using Tiktin.MeterRoom.Engine;

namespace Tiktin.MeterRoom.RevitSide
{
    public class FamilyChoice
    {
        public bool UseExisting;                                         // false = משפחות חדשות של התוסף
        public Dictionary<string, FamilySymbol> Map = new Dictionary<string, FamilySymbol>();   // מפתח פריט → סוג קיים (null = חדשה)
        public bool ExistingFacePlusY;                                   // משפחות קיימות שהחזית שלהן לכיוון ‎+Y
    }

    public class PlaceReport { public int Cabinets, Holes, Lines; public List<ElementId> Created = new List<ElementId>(); }

    class QuietWarnings : IFailuresPreprocessor
    {
        public FailureProcessingResult PreprocessFailures(FailuresAccessor a)
        {
            foreach (var f in a.GetFailureMessages())
                if (f.GetSeverity() == FailureSeverity.Warning) a.DeleteWarning(f);
            return FailureProcessingResult.Continue;
        }
    }

    public static class Placer
    {
        const double Cm = 1 / 30.48;
        static XYZ X(V2 v, double z = 0) => new XYZ(v.X * Cm, v.Y * Cm, z);
        static V2 V(XYZ p) => new V2(p.X * 30.48, p.Y * 30.48);

        public static Transaction Begin(Document doc, string name)
        {
            var t = new Transaction(doc, name);
            var o = t.GetFailureHandlingOptions(); o.SetFailuresPreprocessor(new QuietWarnings()); o.SetClearAfterRollback(true);
            t.SetFailureHandlingOptions(o);
            t.Start();
            return t;
        }

        public static PlaceReport Place(Document doc, Level level, View view, Inputs p, List<Placed> items, List<PlacedHole> holes, FamilyChoice fc, RoomFrame drawRoom)
        {
            var rep = new PlaceReport();
            using (var t = Begin(doc, "העמדת ארונות חדר מונים"))
            {
                foreach (var c in items)
                {
                    var it = c.It; var e = p.Eq[it.K];
                    double h = it.K == "me" && it.Amps > 315 ? Layout.MeBigHeight : e.H;
                    FamilySymbol sym = null; bool own = true;
                    if (fc.UseExisting && fc.Map.TryGetValue(it.K, out var ex) && ex != null) { sym = ex; own = false; if (!sym.IsActive) sym.Activate(); }
                    if (sym == null)
                    {
                        string lbl = it.K == "me" ? (it.Amps > 315 ? "ארון מדידה מעל 315A" : "ארון מדידה עד 315A") : e.Name;
                        sym = FamilyMaker.Equipment(doc, lbl, e.W, it.K == "mb" ? c.Dep : e.D, h, Layout.Leaves(p, it.K));
                    }
                    double elev = it.Top ? (it.Amps > 315 ? Layout.MeBigHeight : p.Eq["me"].H) : 0;
                    var fi = Put(doc, level, sym, X(c.Back), X(c.Face), elev, own, fc.ExistingFacePlusY);
                    string desc = it.Name + (it.No > 0 ? $" מס׳ {it.No}" : "") + (string.IsNullOrEmpty(it.Apts) ? "" : $" – {it.Apts}");
                    SetText(fi, "מספר ארון", it.No > 0 ? it.No.ToString() : "");
                    SetText(fi, "דירות", it.Apts ?? "");
                    SetText(fi, "תיאור", it.Name);
                    SetText(fi, "גודל חיבור", it.Amps > 0 ? "3X" + it.Amps : "");
                    Comment(fi, "חדר מונים: " + desc);
                    rep.Cabinets++; rep.Created.Add(fi.Id);
                }
                foreach (var hl in holes)
                {
                    var sym = FamilyMaker.FloorHole(doc, hl.H.SizeAlong, hl.H.SizeDepth, hl.H.Man);
                    var fi = Put(doc, level, sym, X(hl.Origin), X(hl.Face), 0, true, false);
                    SetText(fi, "תיאור", (hl.H.Man ? "פתח ירידת אדם " : "פתח ברצפה כפולה ") + hl.H.Text);
                    Comment(fi, (hl.H.Man ? "פתח אדם " : "חור ברצפה ") + hl.H.Text);
                    rep.Holes++; rep.Created.Add(fi.Id);
                }
                if (drawRoom != null) rep.Lines = DrawRoom(doc, view, p, drawRoom, rep.Created);
                if (view != null && (view is ViewPlan)) try { Annotate(doc, view, p, items, holes, rep.Created); } catch { }
                if (t.Commit() != TransactionStatus.Committed) throw new InvalidOperationException("רוויט לא אישר את השינוי.");
            }
            return rep;
        }

        static void Comment(Element e, string v) { var cm = e.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS); if (cm != null && !cm.IsReadOnly) cm.Set(v); }

        /// <summary>מציב מופע כך שמרכז הגב שלו בנקודה back והחזית (‎-Y מקומי) פונה לכיוון face.</summary>
        static FamilyInstance Put(Document doc, Level level, FamilySymbol sym, XYZ back, XYZ face, double elevCm, bool own, bool plusY)
        {
            var pt = new XYZ(back.X, back.Y, 0);   // מופע מבוסס מפלס: גובה הנקודה נספר מעל המפלס
            var fi = doc.Create.NewFamilyInstance(pt, sym, level, StructuralType.NonStructural);
            if (!own)
            {
                doc.Regenerate();
                var bb = fi.get_BoundingBox(null);
                if (bb != null)
                {
                    double cx = (bb.Min.X + bb.Max.X) / 2 - pt.X;
                    double by = (plusY ? bb.Min.Y : bb.Max.Y) - pt.Y;
                    ElementTransformUtils.MoveElement(doc, fi.Id, new XYZ(-cx, -by, 0));
                }
            }
            double ang = Math.Atan2(face.X, -face.Y) + (!own && plusY ? Math.PI : 0);
            if (Math.Abs(ang) > 1e-9) ElementTransformUtils.RotateElement(doc, fi.Id, Line.CreateBound(pt, pt + XYZ.BasisZ), ang);
            if (elevCm > 0)
            {
                var pe = fi.get_Parameter(BuiltInParameter.INSTANCE_ELEVATION_PARAM) ?? fi.get_Parameter(BuiltInParameter.INSTANCE_FREE_HOST_OFFSET_PARAM);
                if (pe != null && !pe.IsReadOnly) pe.Set(elevCm * Cm);
            }
            return fi;
        }

        static void SetText(Element e, string name, string v)
        {
            try { var pr = e.LookupParameter(name); if (pr != null && !pr.IsReadOnly && pr.StorageType == StorageType.String) pr.Set(v); } catch { }
        }

        // ---- סימון בתוכנית: שם כל ארון, קווי חורים (מקווקו, נראים גם מתחת לארון), מידות רוחב ומרווחים לאורך כל קיר ומידת השטח הפנוי מול כל ארון
        static void Annotate(Document doc, View view, Inputs p, List<Placed> items, List<PlacedHole> holes, List<ElementId> created)
        {
            GraphicsStyle dashed = null;
            try
            {
                var lines = doc.Settings.Categories.get_Item(BuiltInCategory.OST_Lines);
                foreach (Category sc in lines.SubCategories)
                    if (sc.Name.IndexOf("Hidden", StringComparison.OrdinalIgnoreCase) >= 0 || sc.Name.Contains("נסתר")) { dashed = sc.GetGraphicsStyle(GraphicsStyleType.Projection); break; }
            }
            catch { }
            DetailCurve Ln(V2 a, V2 b, bool dash)
            {
                if ((b - a).Len < 0.5) return null;
                try
                {
                    var dc = doc.Create.NewDetailCurve(view, Line.CreateBound(X(a), X(b)));
                    if (dash && dashed != null) try { dc.LineStyle = dashed; } catch { }
                    created.Add(dc.Id); return dc;
                }
                catch { return null; }
            }
            ElementId tt = doc.GetDefaultElementTypeId(ElementTypeGroup.TextNoteType);
            void Txt(V2 at, string s)
            {
                try { created.Add(TextNote.Create(doc, view.Id, X(at), s, new TextNoteOptions(tt) { HorizontalAlignment = HorizontalTextAlignment.Center, VerticalAlignment = VerticalTextAlignment.Middle }).Id); } catch { }
            }
            void Dim(V2 a, V2 b, ReferenceArray ra)
            {
                if (ra.Size < 2) return;
                try { var d = doc.Create.NewDimension(view, Line.CreateBound(X(a), X(b)), ra); if (d != null) created.Add(d.Id); } catch { }
            }

            // לכל ארון: צירים, פינות, קווי צד (להפניית מידות), שם ומידת שטח פנוי
            var runs = new Dictionary<string, List<(double s, Reference r)>>();
            var runGeo = new Dictionary<string, (V2 o, V2 t, V2 f, double off)>();
            foreach (var c in items)
            {
                var f = c.Face.Norm; var t = f.Left; double W = p.Eq[c.It.K].W, D = c.Dep;
                V2 bl = c.Back - t * (W / 2), br = c.Back + t * (W / 2);
                string name = c.It.Name + (c.It.No > 0 ? " " + c.It.No : "") + (string.IsNullOrEmpty(c.It.Apts) ? "" : "\r" + c.It.Apts);
                if (c.It.Top) { Txt(c.Back + f * (D / 2) + t * (W / 2 + 35), name + "\r(מעל)"); continue; }
                var hn = holes.Where(h => !h.H.Man).OrderBy(h => (h.Origin - c.Back).Len).FirstOrDefault();
                if (hn != null && (hn.Origin - c.Back).Len < W / 2 + 5) name += "\rחור " + Math.Round(hn.H.SizeAlong) + "×" + Math.Round(hn.H.SizeDepth);
                Txt(c.Back + f * (D / 2), name);
                var s1 = Ln(bl, bl + f * D, false); var s2 = Ln(br, br + f * D, false);
                // שטח פנוי מול הארון: קו חזית ← סוף אזור הדלת הפתוחה + המרווח
                var lv = Layout.Leaves(p, c.It.K); double zEnd = D + (lv.Length > 0 ? lv.Max() : 0) + p.MinClear;
                if (c.Zone != null) foreach (var q in c.Zone.P) zEnd = Math.Max(zEnd, (q - c.Back).Dot(f));
                var fr = Ln(bl + f * D, br + f * D, false); var ze = Ln(bl + f * zEnd, br + f * zEnd, true);
                if (fr != null && ze != null)
                {
                    var ra = new ReferenceArray(); ra.Append(fr.GeometryCurve.Reference); ra.Append(ze.GeometryCurve.Reference);
                    var x = br + t * 12; Dim(x + f * D, x + f * zEnd, ra);
                }
                // רצף לאורך הקיר
                string key = c.Edge + "|" + Math.Round(f.X, 3) + "|" + Math.Round(f.Y, 3);
                if (!runGeo.ContainsKey(key)) { runGeo[key] = (c.Back, t, f, 0); runs[key] = new List<(double, Reference)>(); }
                var g = runGeo[key]; if (zEnd > g.off) runGeo[key] = (g.o, g.t, g.f, zEnd);
                if (s1 != null) runs[key].Add(((bl - g.o).Dot(g.t), s1.GeometryCurve.Reference));
                if (s2 != null) runs[key].Add(((br - g.o).Dot(g.t), s2.GeometryCurve.Reference));
            }
            foreach (var kv in runs)
            {
                var g = runGeo[kv.Key]; var list = kv.Value.OrderBy(v => v.s).ToList(); if (list.Count < 2) continue;
                var ra = new ReferenceArray(); foreach (var v in list) ra.Append(v.r);
                var y = g.o + g.f * (g.off + 15);   // קו המידה – מעבר לאזור הדלתות הפתוחות
                Dim(y + g.t * (list.First().s - 10), y + g.t * (list.Last().s + 10), ra);
            }

            // חורים ופתח אדם: מתאר מקווקו עם איקס וכיתוב
            foreach (var h in holes)
            {
                var into = h.Face.Norm.Neg; var t = into.Left; double a = h.H.SizeAlong / 2, d = h.H.SizeDepth;
                V2 p1 = h.Origin - t * a, p2 = h.Origin + t * a, p3 = p2 + into * d, p4 = p1 + into * d;
                Ln(p1, p2, true); Ln(p2, p3, true); Ln(p3, p4, true); Ln(p4, p1, true);
                Ln(p1, p3, true); Ln(p2, p4, true);
                if (h.H.Man) Txt(h.Origin + into * (d / 2), "פתח אדם\r" + Math.Round(h.H.SizeAlong) + "×" + Math.Round(h.H.SizeDepth));
            }
        }

        // חדר מוצע: קווי פרט של קירות החדר הפנימיים, פתח הדלת וכיתוב
        static int DrawRoom(Document doc, View view, Inputs p, RoomFrame f, List<ElementId> created)
        {
            int n = 0; double L = f.LengthCm, Wd = f.WidthCm, dc = f.DoorCenterCm, hd = p.RoomDoor / 2;
            void Ln(double x1, double y1, double x2, double y2)
            {
                var a = f.At(x1, y1); var b = f.At(x2, y2);
                a = new XYZ(a.X, a.Y, 0); b = new XYZ(b.X, b.Y, 0);
                if (a.DistanceTo(b) < 0.01) return;
                created.Add(doc.Create.NewDetailCurve(view, Line.CreateBound(a, b)).Id); n++;
            }
            Ln(0, 0, L, 0); Ln(L, 0, L, Wd); Ln(L, Wd, 0, Wd);
            Ln(0, 0, 0, dc - hd); Ln(0, dc + hd, 0, Wd);
            Ln(0, dc - hd, -20, dc - hd); Ln(0, dc + hd, -20, dc + hd);
            try
            {
                var tt = doc.GetDefaultElementTypeId(ElementTypeGroup.TextNoteType);
                var pos = f.At(L / 2, Wd / 2); pos = new XYZ(pos.X, pos.Y, 0);
                var opt = new TextNoteOptions(tt) { HorizontalAlignment = HorizontalTextAlignment.Center };
                created.Add(TextNote.Create(doc, view.Id, pos, $"חדר מונים מוצע\r{Math.Round(L)}×{Math.Round(Wd)} ס\"מ", opt).Id);
            }
            catch { }
            return n;
        }
    }
}
