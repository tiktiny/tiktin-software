// יצירת משפחות חדשות לציוד חדר המונים (ציוד חשמלי) ולחורים ברצפה (מודל כללי).
// כל מידה מקבלת משפחה משלה, בשם שכולל את המידות – כך אין צורך באילוצים פרמטריים, והמשפחה זהה בכל גרסאות רוויט.
// גיאומטריה מקומית: גב הארון על y=0, החזית לכיוון ‎-Y, מרכז ברוחב x=0, תחתית z=0.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Autodesk.Revit.ApplicationServices;
using Autodesk.Revit.DB;

namespace Tiktin.MeterRoom.RevitSide
{
    public static class FamilyMaker
    {
        public const string Prefix = "TIKTIN חדר מונים";
        public static readonly string[] InstanceParams = { "מספר ארון", "דירות", "תיאור", "גודל חיבור" };
        const double Cm = 1 / 30.48;

        class LoadOpts : IFamilyLoadOptions
        {
            public bool OnFamilyFound(bool familyInUse, out bool overwriteParameterValues) { overwriteParameterValues = false; return true; }
            public bool OnSharedFamilyFound(Family sharedFamily, bool familyInUse, out FamilySource source, out bool overwriteParameterValues)
            { source = FamilySource.Family; overwriteParameterValues = false; return true; }
        }

        public static string FindTemplate(Application app, bool electrical)
        {
            var names = electrical
                ? new[] { "Metric Electrical Equipment.rft", "M_Electrical Equipment.rft", "Electrical Equipment.rft" }
                : new[] { "Metric Generic Model.rft", "M_Generic Model.rft", "Generic Model.rft" };
            var dirs = new List<string>();
            try { if (!string.IsNullOrEmpty(app.FamilyTemplatePath)) dirs.Add(app.FamilyTemplatePath); } catch { }
            string pd = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData), "Autodesk", "RVT " + app.VersionNumber, "Family Templates");
            dirs.Add(Path.Combine(pd, "English")); dirs.Add(pd);
            foreach (var n in names)
                foreach (var d in dirs)
                {
                    if (!Directory.Exists(d)) continue;
                    var f = Path.Combine(d, n); if (File.Exists(f)) return f;
                    try
                    {
                        var hit = Directory.GetFiles(d, n, SearchOption.AllDirectories).FirstOrDefault(x => x.IndexOf("Annotation", StringComparison.OrdinalIgnoreCase) < 0);
                        if (hit != null) return hit;
                    }
                    catch { }
                }
            if (electrical) return FindTemplate(app, false);   // אין תבנית ציוד חשמלי – מודל כללי
            return null;
        }

        static string Fmt(double v) => Math.Round(v).ToString();

        /// <summary>מחזיר סוג משפחה מוכן (טוען או יוצר). leaves = דלתות [שמאל, ימין] במבט מול החזית.</summary>
        public static FamilySymbol Equipment(Document doc, string label, double w, double d, double h, double[] leaves)
        {
            string doors = leaves.Length == 0 ? "ללא דלת" : string.Join("+", leaves.Select(Fmt));
            string name = $"{Prefix} – {label} {Fmt(w)}x{Fmt(d)}x{Fmt(h)} דלת {doors}";
            return GetOrCreate(doc, name, true, fam =>
            {
                Box(fam, -w / 2, -d, w / 2, 0, 0, h);
                // קשתות פתיחה בתוכנית (90°)
                var sp = PlanSketch(fam);
                double y = -d;
                if (leaves.Length >= 1) Leaf(fam, sp, -w / 2, y, leaves[0], +1);
                if (leaves.Length >= 2) Leaf(fam, sp, w / 2, y, leaves[1], -1);
                AddParams(fam);
            });
        }

        /// <summary>חור ברצפה: מלבן עם איקס, עובי 1 ס"מ מתחת למפלס.</summary>
        public static FamilySymbol FloorHole(Document doc, double along, double depth, bool man)
        {
            string name = $"{Prefix} – {(man ? "פתח אדם" : "חור ברצפה")} {Fmt(along)}x{Fmt(depth)}";
            return GetOrCreate(doc, name, false, fam =>
            {
                Box(fam, -along / 2, 0, along / 2, depth, 0, 1);   // מעל המפלס – כדי שיוצג בתוכנית
                var sp = PlanSketch(fam);
                XYZ P(double x, double yy) => new XYZ(x * Cm, yy * Cm, 0);
                var a = P(-along / 2, 0); var b = P(along / 2, 0); var c = P(along / 2, depth); var e = P(-along / 2, depth);
                foreach (var ln in new[] { Line.CreateBound(a, c), Line.CreateBound(b, e) }) fam.FamilyCreate.NewSymbolicCurve(ln, sp);
                AddParams(fam);
            });
        }

        static FamilySymbol GetOrCreate(Document doc, string name, bool electrical, Action<Document> build)
        {
            var fam = new FilteredElementCollector(doc).OfClass(typeof(Family)).Cast<Family>().FirstOrDefault(f => f.Name == name);
            if (fam == null)
            {
                var app = doc.Application;
                string tpl = FindTemplate(app, electrical);
                if (tpl == null) throw new InvalidOperationException("לא נמצאה תבנית משפחה (Metric Electrical Equipment / Metric Generic Model) במחשב הזה.");
                var fd = app.NewFamilyDocument(tpl);
                try
                {
                    using (var t = new Transaction(fd, "בניית משפחה"))
                    {
                        t.Start();
                        build(fd);
                        t.Commit();
                    }
                    string dir = Path.Combine(Path.GetTempPath(), "TiktinMeterRoom"); Directory.CreateDirectory(dir);
                    string path = Path.Combine(dir, Safe(name) + ".rfa");
                    if (File.Exists(path)) File.Delete(path);
                    fd.SaveAs(path, new SaveAsOptions { OverwriteExistingFile = true });
                    fd.Close(false);
                    fd = null;
                    if (!doc.LoadFamily(path, new LoadOpts(), out fam) || fam == null)
                        fam = new FilteredElementCollector(doc).OfClass(typeof(Family)).Cast<Family>().FirstOrDefault(f => f.Name == name);
                    try { File.Delete(path); } catch { }
                }
                finally { if (fd != null) try { fd.Close(false); } catch { } }
            }
            if (fam == null) throw new InvalidOperationException("טעינת המשפחה נכשלה: " + name);
            var sym = fam.GetFamilySymbolIds().Select(id => doc.GetElement(id)).OfType<FamilySymbol>().First();
            if (!sym.IsActive) sym.Activate();
            return sym;
        }

        static string Safe(string s) { foreach (var c in Path.GetInvalidFileNameChars()) s = s.Replace(c, '_'); return s.Replace('"', '_'); }

        static void Box(Document fam, double x1, double y1, double x2, double y2, double z1, double z2)
        {
            var pl = Plane.CreateByNormalAndOrigin(XYZ.BasisZ, new XYZ(0, 0, z1 * Cm));
            var sp = SketchPlane.Create(fam, pl);
            var pts = new[] { new XYZ(x1 * Cm, y1 * Cm, z1 * Cm), new XYZ(x2 * Cm, y1 * Cm, z1 * Cm), new XYZ(x2 * Cm, y2 * Cm, z1 * Cm), new XYZ(x1 * Cm, y2 * Cm, z1 * Cm) };
            var ca = new CurveArray();
            for (int i = 0; i < 4; i++) ca.Append(Line.CreateBound(pts[i], pts[(i + 1) % 4]));
            var caa = new CurveArrArray(); caa.Append(ca);
            fam.FamilyCreate.NewExtrusion(true, caa, sp, (z2 - z1) * Cm);
        }

        static SketchPlane PlanSketch(Document fam) => SketchPlane.Create(fam, Plane.CreateByNormalAndOrigin(XYZ.BasisZ, XYZ.Zero));

        // כנף דלת פתוחה ב-90° החוצה (לכיוון ‎-Y) + קשת. dir = +1 כנף שמאלית (נפתחת מהציר ימינה), ‎-1 ימנית
        static void Leaf(Document fam, SketchPlane sp, double hx, double y, double len, int dir)
        {
            if (len <= 0) return;
            var hinge = new XYZ(hx * Cm, y * Cm, 0);
            var open = new XYZ(hx * Cm, (y - len) * Cm, 0);
            var closed = new XYZ((hx + dir * len) * Cm, y * Cm, 0);
            fam.FamilyCreate.NewSymbolicCurve(Line.CreateBound(hinge, open), sp);
            var mid = hinge + ((open - hinge).Normalize() + (closed - hinge).Normalize()).Normalize() * (len * Cm);
            fam.FamilyCreate.NewSymbolicCurve(Arc.Create(open, closed, mid), sp);
        }

        static void AddParams(Document fam)
        {
            var fm = fam.FamilyManager;
            foreach (var n in InstanceParams)
            {
                if (fm.get_Parameter(n) != null) continue;
                try { fm.AddParameter(n, GroupTypeId.Text, SpecTypeId.String.Text, true); } catch { }
            }
        }
    }
}
