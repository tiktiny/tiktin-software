// בדיקה עצמית במודל חי. keep=false – מעמיד, בודק ומבטל הכול. keep=true – יוצר תוכנית "TIKTIN – בדיקת חדר מונים" ומשאיר את ההעמדה לצפייה.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using Autodesk.Revit.DB;
using Tiktin.MeterRoom.Engine;
using Tiktin.MeterRoom.RevitSide;

namespace Tiktin.MeterRoom
{
    public static class SelfTest
    {
        /// <summary>צילום החלון (בלי להציג אותו) לבדיקת התאמה למסך.</summary>
        public static string Snapshot(Document doc, string roomNumber, int units, string path, int w, int h)
        {
            var rr = RoomSource.Collect(doc).FirstOrDefault(r => r.Room.Number == roomNumber);
            var rooms = new List<object>(); if (rr != null) rooms.Add(rr);
            var win = new Ui.MainWindow(rooms, new List<Ui.FamilyItem>(), o => RoomSource.Geom((RoomRef)o, null, doc), null);
            win.TestSet("units", units.ToString(), rr != null ? 0 : -1);
            int cw = w - 16, ch = h - 39;
            var c = (System.Windows.FrameworkElement)win.Content;
            c.Measure(new System.Windows.Size(cw, ch)); c.Arrange(new System.Windows.Rect(0, 0, cw, ch)); c.UpdateLayout();
            var rtb = new System.Windows.Media.Imaging.RenderTargetBitmap(cw, ch, 96, 96, System.Windows.Media.PixelFormats.Pbgra32);
            var bg = new System.Windows.Media.DrawingVisual(); using (var dc = bg.RenderOpen()) dc.DrawRectangle(System.Windows.Media.Brushes.White, null, new System.Windows.Rect(0, 0, cw, ch));
            rtb.Render(bg); rtb.Render(c);
            var enc = new System.Windows.Media.Imaging.PngBitmapEncoder(); enc.Frames.Add(System.Windows.Media.Imaging.BitmapFrame.Create(rtb));
            using (var fs = System.IO.File.Create(path)) enc.Save(fs);
            win.Close();
            return path;
        }

        public static string Run(Document doc, string roomNumber, int units, string pub, bool existingFamilies, bool keep, bool avoid = true)
        {
            var sb = new StringBuilder();
            var rr = RoomSource.Collect(doc).FirstOrDefault(r => r.Room.Number == roomNumber);
            if (rr == null) return "room not found";
            double roomZ = rr.T.OfPoint(new XYZ(0, 0, rr.Room.Level.Elevation)).Z;
            var level = new FilteredElementCollector(doc).OfClass(typeof(Level)).Cast<Level>().OrderBy(l => Math.Abs(l.Elevation - roomZ)).First();
            sb.AppendLine($"room {rr.Display} | host level {level.Name}");

            var g = RoomSource.Geom(rr, null, doc);
            if (g.Error != null) return sb + g.Error;
            sb.AppendLine($"rect={g.Rect} door={g.DoorFound} walls={Poly.Simplify(g.Outer).Count} holes={g.Holes.Count} obstacles={string.Join(" / ", g.Obstacles.Select(o => o.Name))}");

            var p = new Inputs { Units = units, PubSize = pub, AvoidExisting = avoid };
            var s = Layout.Suggest(p); p.F1000 = s.F1000; p.F2 = s.F2; p.F0 = s.F0;
            var plan = Planner.Make(p, g);
            sb.AppendLine($"ok={plan.Ok} items={plan.Items.Count} holes={plan.Holes.Count}");
            foreach (var m in plan.Msg) sb.AppendLine("  msg " + m);
            foreach (var w in plan.Warn) sb.AppendLine("  warn " + w);
            if (!plan.Ok) foreach (var f in Planner.Fixes(p, g)) sb.AppendLine("  fix " + f.Text);
            var adv = Planner.SizeAdvice(p, g); if (adv != null) sb.AppendLine("  advice " + adv);

            var fc = new FamilyChoice { UseExisting = existingFamilies };
            if (existingFamilies)
            {
                var sym = new FilteredElementCollector(doc).OfClass(typeof(FamilySymbol)).Cast<FamilySymbol>()
                    .FirstOrDefault(x => x.Category != null && x.Category.Id == new ElementId(BuiltInCategory.OST_ElectricalEquipment) && x.Family.FamilyPlacementType == FamilyPlacementType.OneLevelBased);
                fc.Map["c12"] = sym; sb.AppendLine("existing c12 = " + (sym == null ? "none" : sym.Family.Name + " : " + sym.Name));
            }

            using (var tg = new TransactionGroup(doc, "בדיקת תוסף חדר מונים"))
            {
                tg.Start();
                try
                {
                    View view = null;
                    if (keep)
                    {
                        using (var t = Placer.Begin(doc, "תוכנית בדיקה"))
                        {
                            var vft = new FilteredElementCollector(doc).OfClass(typeof(ViewFamilyType)).Cast<ViewFamilyType>().First(x => x.ViewFamily == ViewFamily.FloorPlan);
                            var vp = ViewPlan.Create(doc, vft.Id, level.Id);
                            string name = "TIKTIN – בדיקת חדר מונים " + roomNumber; int k = 1;
                            while (new FilteredElementCollector(doc).OfClass(typeof(View)).Cast<View>().Any(v => v.Name == name)) name = "TIKTIN – בדיקת חדר מונים " + roomNumber + " (" + (++k) + ")";
                            vp.Name = name;
                            if (vp.ViewTemplateId != ElementId.InvalidElementId) vp.ViewTemplateId = ElementId.InvalidElementId;
                            vp.Scale = 25;
                            double x1 = g.Outer.Min(q => q.X) - 150, x2 = g.Outer.Max(q => q.X) + 150, y1 = g.Outer.Min(q => q.Y) - 150, y2 = g.Outer.Max(q => q.Y) + 150;
                            vp.CropBoxActive = true; vp.CropBoxVisible = true;
                            var bb = new BoundingBoxXYZ { Min = new XYZ(x1 / 30.48, y1 / 30.48, -100), Max = new XYZ(x2 / 30.48, y2 / 30.48, 100) };
                            vp.CropBox = bb;
                            t.Commit(); view = vp;
                        }
                        sb.AppendLine("view " + view.Name + " id " + view.Id);
                    }
                    var before = new HashSet<ElementId>(new FilteredElementCollector(doc).OfClass(typeof(FamilyInstance)).ToElementIds());
                    var rep = Placer.Place(doc, level, view, p, plan.Items, plan.Holes, fc, null);
                    sb.AppendLine($"placed cabinets={rep.Cabinets} holes={rep.Holes}");
                    var made = new FilteredElementCollector(doc).OfClass(typeof(FamilyInstance)).Cast<FamilyInstance>().Where(x => !before.Contains(x.Id)).ToList();
                    foreach (var fi in made)
                    {
                        var bb = fi.get_BoundingBox(null); if (bb == null) continue;
                        var mid = (bb.Min + bb.Max) / 2;
                        sb.AppendLine($"  {fi.Symbol.Family.Name.Replace(FamilyMaker.Prefix + " – ", "")} | c=({mid.X * 30.48:0},{mid.Y * 30.48:0}) | {bb.Max.X * 30.48 - bb.Min.X * 30.48:0}x{bb.Max.Y * 30.48 - bb.Min.Y * 30.48:0} | z={(bb.Min.Z - level.Elevation) * 30.48:0} | {fi.LookupParameter("דירות")?.AsString()}");
                    }
                    if (keep) tg.Assimilate(); else tg.RollBack();
                }
                catch (Exception ex) { sb.AppendLine("ERROR " + ex.GetType().Name + ": " + ex.Message + "\n" + ex.StackTrace); if (tg.HasStarted()) tg.RollBack(); }
            }
            sb.AppendLine(keep ? "kept" : "rolled back");
            return sb.ToString();
        }
    }
}
