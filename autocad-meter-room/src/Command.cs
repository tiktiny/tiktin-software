// הפקודה TKMETERROOM: חלון הבחירה (עם בחירת החדר בשרטוט מתוך החלון), ואחר כך שרטוט.
// תקלה לא מקפיצה חלון: הפעולה מתבטלת ומדווחת בשורת הפקודה.
using System;
using System.Collections.Generic;
using System.Linq;
using Autodesk.AutoCAD.ApplicationServices;
using Autodesk.AutoCAD.DatabaseServices;
using Autodesk.AutoCAD.EditorInput;
using Autodesk.AutoCAD.Runtime;
using Tiktin.MeterRoom.Acad;
using Tiktin.MeterRoom.Engine;
using Tiktin.MeterRoom.Geom;
using Tiktin.MeterRoom.Ui;
using AcApp = Autodesk.AutoCAD.ApplicationServices.Application;

namespace Tiktin.MeterRoom
{
    public class Command
    {
        [CommandMethod("TIKTIN", "TKMETERROOM", CommandFlags.Modal | CommandFlags.NoPaperSpace)]
        public void MeterRoom()
        {
            var doc = AcApp.DocumentManager.MdiActiveDocument;
            if (doc == null) return;
            var ed = doc.Editor;
            try { Run(doc); }
            catch (System.Exception ex) { ed.WriteMessage("\nחדר מונים: הפעולה לא בוצעה – שום דבר לא השתנה בשרטוט. הסיבה: " + ex.Message + "\n"); }
        }

        /// <summary>יחידות השרטוט לפי INSUNITS (לא מוגדר – null).</summary>
        static string DrawingUnits(Database db)
        {
            switch (db.Insunits)
            {
                case UnitsValue.Millimeters: return "mm";
                case UnitsValue.Centimeters: return "cm";
                case UnitsValue.Meters: return "m";
                case UnitsValue.Inches: return "in";
                default: return null;
            }
        }

        public static void Run(Document doc)
        {
            var ed = doc.Editor; var db = doc.Database;
            var win = new MainWindow(DrawingUnits(db),
                () => { using (ed.StartUserInteraction(MainWindow.Current)) return Picker.PickPolyline(doc); },
                () => { using (ed.StartUserInteraction(MainWindow.Current)) return Picker.PickInside(doc); });
            var ok = AcApp.ShowModalWindow(AcApp.MainWindow.Handle, win, false);
            if (ok != true || win.Result == null) { ed.WriteMessage("\nחדר מונים: בוטל.\n"); return; }

            var p = win.Result; double k = win.UnitsPerCm; RoomFrame frame = null;
            RoomGeom geom;
            if (win.ExistingRoom)
            {
                geom = win.SelectedGeom;
                if (geom == null || geom.Error != null) { ed.WriteMessage("\nחדר מונים: " + (geom?.Error ?? "לא נבחר חדר.") + "\n"); return; }
            }
            else
            {
                if (!Picker.PickCornerAndDirection(doc, out var a, out var b)) { ed.WriteMessage("\nחדר מונים: בוטל.\n"); return; }
                if ((b - a).Len < 1e-6 * Math.Max(1, a.Len) || (b - a).Len / k < 5) { ed.WriteMessage("\nחדר מונים: הנקודות קרובות מדי – יש לבחור שתי נקודות במרחק זו מזו.\n"); return; }
                geom = RoomFromOutline.Proposed(p, a, b, k, out double lenCm);
                frame = new RoomFrame { O = geom.O, U = geom.U, V = geom.V, WidthCm = p.Width, LengthCm = lenCm, DoorCenterCm = p.Width / 2 };
            }

            var plan = Planner.Make(p, geom);
            var rep = Drawer.Draw(doc, p, plan, k, win.UnitKey, win.Annotate, frame);

            var lines = new List<string>
            {
                $"שורטטו {rep.Cabinets} פריטי ציוד" + (rep.Holes > 0 ? $" ו-{rep.Holes} חורים ופתחים ברצפה" : "") + (frame != null ? ", והחדר המוצע" : "") + ".",
            };
            lines.AddRange(plan.Warn.Select(w => "שימו לב: " + w));
            lines.Add("שכבות: " + string.Join(", ", Drawer.AllLayers) + ".");
            lines.Add("אפשר לבטל הכול בפקודה U אחת.");
            ed.WriteMessage("\nחדר מונים – ההעמדה הסתיימה:\n  " + string.Join("\n  ", lines) + "\n");
            try { ed.Regen(); } catch { }
        }
    }
}
