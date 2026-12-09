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
