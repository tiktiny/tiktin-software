using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows.Interop;
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;
using Autodesk.Revit.UI.Selection;
using Tiktin.MeterRoom.Engine;
using Tiktin.MeterRoom.RevitSide;
using Tiktin.MeterRoom.Ui;

namespace Tiktin.MeterRoom
{
    [Transaction(TransactionMode.Manual)]
    public class Command : IExternalCommand
    {
        public Autodesk.Revit.UI.Result Execute(ExternalCommandData data, ref string message, ElementSet elements)
        {
            try { Run(data.Application); } catch (Exception ex) { Report("התוסף נעצר", "שום דבר לא השתנה במודל.\n\nהסיבה: " + ex.Message); }
            return Autodesk.Revit.UI.Result.Succeeded;
        }

        static void Report(string title, string text)
        {
            var td = new TaskDialog("חדר מונים – טיקטין") { MainInstruction = title, MainContent = text };
            td.Show();
        }

        static readonly ElementId[] Cats = { new ElementId(BuiltInCategory.OST_ElectricalEquipment), new ElementId(BuiltInCategory.OST_GenericModel), new ElementId(BuiltInCategory.OST_SpecialityEquipment), new ElementId(BuiltInCategory.OST_ElectricalFixtures) };

        /// <summary>נקודת כניסה (גם לבדיקה בלי הפעלה מחדש של רוויט).</summary>
        public static void Run(UIApplication uiapp)
        {
            var uidoc = uiapp.ActiveUIDocument;
            if (uidoc == null) { Report("אין מודל פתוח", "יש לפתוח מודל ותוכנית קומה."); return; }
            var doc = uidoc.Document;
            if (!(doc.ActiveView is ViewPlan vp) || vp.GenLevel == null)
            { Report("יש לפתוח תוכנית קומה", "ההעמדה נעשית במפלס של תוכנית הקומה הפעילה. פתחו את תוכנית הקומה של חדר המונים והפעילו שוב."); return; }
            var level = vp.GenLevel;

            List<RoomRef> rooms;
            try { rooms = RoomSource.Collect(doc); } catch { rooms = new List<RoomRef>(); }
            bool Meter(RoomRef r) => (r.Room.Name ?? "").Contains("מונים") || (r.Room.Name ?? "").ToUpperInvariant().Contains("METER");
            bool SameLevel(RoomRef r) => r.Room.Level != null && Math.Abs(r.T.OfPoint(new XYZ(0, 0, r.Room.Level.Elevation)).Z - level.Elevation) < 1.0;
            rooms = rooms.OrderByDescending(r => Meter(r) && SameLevel(r)).ThenByDescending(Meter).ThenByDescending(SameLevel).ThenBy(r => r.Display).ToList();

            var fams = new FilteredElementCollector(doc).OfClass(typeof(FamilySymbol)).Cast<FamilySymbol>()
                .Where(s => s.Category != null && s.Family != null && s.Family.FamilyPlacementType == FamilyPlacementType.OneLevelBased &&
                    Cats.Contains(s.Category.Id) && !s.Family.Name.StartsWith(FamilyMaker.Prefix))
                .OrderBy(s => s.Family.Name).ThenBy(s => s.Name)
                .Select(s => new FamilyItem { Symbol = s, Text = s.Family.Name + " : " + s.Name }).ToList();

            RoomGeom Info(object o)
            {
                try { return RoomSource.Geom((RoomRef)o, null, doc); }
                catch (Exception ex) { return new RoomGeom { Error = "קריאת החדר נכשלה: " + ex.Message }; }
            }
            double[] Measure(object o)
            {
                var sym = (FamilySymbol)o;
                try
                {
                    using (var t = new Transaction(doc, "מדידת משפחה"))
                    {
                        t.Start();
                        if (!sym.IsActive) sym.Activate();
                        var fi = doc.Create.NewFamilyInstance(XYZ.Zero, sym, level, Autodesk.Revit.DB.Structure.StructuralType.NonStructural);
                        doc.Regenerate();
                        var bb = fi.get_BoundingBox(null);
                        t.RollBack();
                        if (bb == null) return null;
                        return new[] { (bb.Max.X - bb.Min.X) * 30.48, (bb.Max.Y - bb.Min.Y) * 30.48, (bb.Max.Z - bb.Min.Z) * 30.48 };
                    }
                }
                catch { return null; }
            }

            var win = new MainWindow(rooms.Cast<object>(), fams, Info, Measure);
            try { new WindowInteropHelper(win).Owner = uiapp.MainWindowHandle; } catch { }
            if (win.ShowDialog() != true || win.Result == null) return;

            var p = win.Result;
            try
            {
                RoomGeom geom; RoomFrame draw = null;
                if (win.ExistingRoom)
                {
                    var rr = (RoomRef)win.SelectedRoom;
                    geom = win.SelectedGeom ?? Info(rr);
                    if (geom.Error != null) { Report("החדר לא נקרא", geom.Error); return; }
                    if (!geom.DoorFound)
                    {
                        try
                        {
                            var pt = uidoc.Selection.PickPoint("לחצו ליד דלת הכניסה לחדר המונים (Esc – בלי דלת)");
                            geom = RoomSource.Geom(rr, new V2(pt.X * 30.48, pt.Y * 30.48), doc);
                        }
                        catch (Autodesk.Revit.Exceptions.OperationCanceledException) { }
                    }
                }
                else
                {
                    var r0 = Layout.Build(p, p.Width);
                    XYZ a, b;
                    try
                    {
                        a = uidoc.Selection.PickPoint(ObjectSnapTypes.Endpoints | ObjectSnapTypes.Intersections, "חדר מוצע: לחצו על הפינה הפנימית של החדר בקיר הכניסה, בצד שמאל למי שנכנס");
                        b = uidoc.Selection.PickPoint(ObjectSnapTypes.Endpoints | ObjectSnapTypes.Nearest | ObjectSnapTypes.Perpendicular, "לחצו נקודה לאורך הקיר השמאלי – בכיוון אורך החדר (פנימה מהכניסה)");
                    }
                    catch (Autodesk.Revit.Exceptions.OperationCanceledException) { return; }
                    var u = new XYZ(b.X - a.X, b.Y - a.Y, 0);
                    if (u.GetLength() < 0.05) { Report("הנקודות קרובות מדי", "יש לבחור שתי נקודות במרחק זו מזו."); return; }
                    u = u.Normalize(); var v = new XYZ(u.Y, -u.X, 0);
                    geom = new RoomGeom { Rect = true, O = new V2(a.X * 30.48, a.Y * 30.48), U = new V2(u.X, u.Y), V = new V2(v.X, v.Y), W = p.Width, L = r0.L, DoorC = p.Width / 2, DoorFound = true };
                    draw = new RoomFrame { O = new XYZ(a.X, a.Y, 0), U = u, V = v, WidthCm = p.Width, LengthCm = r0.L, DoorCenterCm = p.Width / 2, DoorFound = true };
                }

                var plan = Planner.Make(p, geom);
                var fc = new FamilyChoice { UseExisting = win.UseExistingFamilies, ExistingFacePlusY = win.FacePlusY };
                foreach (var kv in win.FamilyMap) fc.Map[kv.Key] = kv.Value as FamilySymbol;
                var rep = Placer.Place(doc, level, doc.ActiveView, p, plan.Items, plan.Holes, fc, draw);

                var lines = new List<string>
                {
                    $"הוצבו {rep.Cabinets} פריטי ציוד" + (rep.Holes > 0 ? $" ו-{rep.Holes} חורים ברצפה" : "") + (rep.Lines > 0 ? ", ושורטט החדר המוצע" : "") + ".",
                };
                lines.AddRange(plan.Warn.Select(w => "⚠ " + w));
                lines.Add("אפשר לבטל הכול בלחיצה אחת על ביטול פעולה (Ctrl+Z).");
                if (doc.IsWorkshared) lines.Add("מודל משותף: השינויים יגיעו לאחרים רק אחרי סנכרון.");
                Report("ההעמדה הסתיימה", string.Join("\n", lines));
            }
            catch (Exception ex)
            {
                Report("ההעמדה לא בוצעה", "שום דבר לא השתנה במודל.\n\nהסיבה: " + ex.Message);
            }
        }
    }
}
