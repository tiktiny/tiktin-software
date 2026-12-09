// שרטוט תוצאת החישוב באוטוקד: בלוק לכל סוג ארון (גוף + דלתות פתוחות), חורים ברצפה, פתחי אדם,
// כיתובים, מידות ושטח פנוי מול כל ארון – כל אחד בשכבה משלו. הכול בפעולה אחת (ביטול אחד מחזיר הכול).
using System;
using System.Collections.Generic;
using System.Linq;
using Autodesk.AutoCAD.ApplicationServices;
using Autodesk.AutoCAD.Colors;
using Autodesk.AutoCAD.DatabaseServices;
using Autodesk.AutoCAD.Geometry;
using Tiktin.MeterRoom.Engine;
using Layout = Tiktin.MeterRoom.Engine.Layout;

namespace Tiktin.MeterRoom.Acad
{
    /// <summary>חדר מוצע לשרטוט – בס"מ, במערכת העולם.</summary>
    public class RoomFrame
    {
        public V2 O, U, V; public double WidthCm, LengthCm, DoorCenterCm;
        public V2 At(double x, double y) => O + U * x + V * y;
    }

    public class DrawReport { public int Cabinets, Holes, Lines, Texts, Dims; }

    public static class Drawer
    {
        public const string LCab = "טיקטין-מונים-ארונות", LDoor = "טיקטין-מונים-דלתות", LHole = "טיקטין-מונים-חורים", LMan = "טיקטין-מונים-פתח אדם",
            LText = "טיקטין-מונים-כיתוב", LDim = "טיקטין-מונים-מידות", LZone = "טיקטין-מונים-שטח פנוי", LRoom = "טיקטין-מונים-חדר";
        public static readonly string[] AllLayers = { LCab, LDoor, LHole, LMan, LText, LDim, LZone, LRoom };
        const string StyleName = "טיקטין", DimStyleName = "טיקטין חדר מונים";

        public static DrawReport Draw(Document doc, Inputs p, Plan plan, double k, string unitKey, bool annotate, RoomFrame room)
        {
            var rep = new DrawReport();
            var db = doc.Database;
            using (doc.LockDocument())
            using (var tr = db.TransactionManager.StartTransaction())
            {
                var ms = (BlockTableRecord)tr.GetObject(SymbolUtilityServices.GetBlockModelSpaceId(db), OpenMode.ForWrite);
                ObjectId hidden = LoadLinetype(db, tr, "HIDDEN");
                Layer(db, tr, LCab, 7, ObjectId.Null); Layer(db, tr, LDoor, 3, ObjectId.Null); Layer(db, tr, LHole, 1, hidden); Layer(db, tr, LMan, 6, hidden);
                Layer(db, tr, LText, 2, ObjectId.Null); Layer(db, tr, LDim, 4, ObjectId.Null); Layer(db, tr, LZone, 8, hidden); Layer(db, tr, LRoom, 5, ObjectId.Null);
                var style = TextStyle(db, tr);
                var dimStyle = DimStyle(db, tr, style, k);

                Point3d P(V2 v) => new Point3d(v.X * k, v.Y * k, 0);
                T Add<T>(T e, string layer) where T : Entity { e.Layer = layer; ms.AppendEntity(e); tr.AddNewlyCreatedDBObject(e, true); return e; }
                void Ln(V2 a, V2 b, string layer) { if ((b - a).Len < 0.5) return; Add(new Line(P(a), P(b)), layer); rep.Lines++; }
                void Txt(V2 at, string s, double hCm = 7)
                {
                    var mt = new MText { Location = P(at), Contents = MEsc(s), TextHeight = hCm * k, Attachment = AttachmentPoint.MiddleCenter, TextStyleId = style };
                    Add(mt, LText); rep.Texts++;
                }
                void Dim(V2 a, V2 b, V2 line)
                {
                    if ((b - a).Len < 0.5) return;
                    Add(new AlignedDimension(P(a), P(b), P(line), "", dimStyle), LDim); rep.Dims++;
                }

                // ---- ארונות
                foreach (var c in plan.Items)
                {
                    var it = c.It; var e = p.Eq[it.K];
                    string lbl = it.K == "me" ? (it.Amps > 315 ? "ארון מדידה מעל 315A" : "ארון מדידה עד 315A") : e.Name;
                    var leaves = Layout.Leaves(p, it.K);
                    var btr = Block(db, tr, lbl, e.W, it.K == "mb" ? c.Dep : e.D, leaves, k, unitKey);
                    var f = c.Face.Norm;
                    var br = new BlockReference(P(c.Back), btr) { Rotation = Math.Atan2(f.Y, f.X) - Math.PI / 2 };
                    Add(br, LCab);
                    var vals = new Dictionary<string, string>
                    {
                        ["NO"] = it.No > 0 ? it.No.ToString() : "", ["APTS"] = it.Apts ?? "", ["DESC"] = it.Name ?? "", ["SIZE"] = it.Amps > 0 ? "3X" + it.Amps : "",
                    };
                    var def = (BlockTableRecord)tr.GetObject(btr, OpenMode.ForRead);
                    foreach (ObjectId id in def)
                        if (tr.GetObject(id, OpenMode.ForRead) is AttributeDefinition ad && !ad.Constant)
                        {
                            var ar = new AttributeReference(); ar.SetAttributeFromBlock(ad, br.BlockTransform);
                            ar.TextString = vals.TryGetValue(ad.Tag, out var v) ? v : "";
                            br.AttributeCollection.AppendAttribute(ar); tr.AddNewlyCreatedDBObject(ar, true);
                        }
                    rep.Cabinets++;
                }

                // ---- חורים ופתחי אדם: מלבן מקווקו עם איקס וכיתוב
                foreach (var h in plan.Holes)
                {
                    var into = h.Face.Norm.Neg; var t = into.Left; double a = h.H.SizeAlong / 2, d = h.H.SizeDepth;
                    V2 p1 = h.Origin - t * a, p2 = h.Origin + t * a, p3 = p2 + into * d, p4 = p1 + into * d;
                    string lay = h.H.Man ? LMan : LHole;
                    var pl = new Polyline(); int n = 0; foreach (var q in new[] { p1, p2, p3, p4 }) pl.AddVertexAt(n++, new Point2d(q.X * k, q.Y * k), 0, 0, 0);
                    pl.Closed = true; Add(pl, lay);
                    Ln(p1, p3, lay); Ln(p2, p4, lay);
                    if (annotate) Txt(h.Origin + into * (d + 10), (h.H.Man ? "פתח אדם " : "חור ") + h.H.Text, 6);
                    rep.Holes++;
                }

                if (annotate) Annotate(p, plan.Items, Ln, Txt, Dim);
                if (room != null) DrawRoom(p, room, Ln, Txt);
                tr.Commit();
            }
            return rep;
        }

        // ---- כיתוב לכל ארון, שטח פנוי מולו (קו מקווקו + מידה), ושרשרת מידות לאורך כל קיר
        static void Annotate(Inputs p, List<Placed> items, Action<V2, V2, string> Ln, Action<V2, string, double> Txt, Action<V2, V2, V2> Dim)
        {
            var runs = new Dictionary<string, List<V2>>();
            var runGeo = new Dictionary<string, (V2 o, V2 t, V2 f, double off)>();
            foreach (var c in items)
            {
                var f = c.Face.Norm; var t = f.Left; double W = p.Eq[c.It.K].W, D = c.Dep;
                V2 bl = c.Back - t * (W / 2), br = c.Back + t * (W / 2);
                string name = c.It.Name + (c.It.No > 0 ? " " + c.It.No : "") + (string.IsNullOrEmpty(c.It.Apts) ? "" : "\n" + c.It.Apts);
                if (c.It.Top) { Txt(c.Back + f * (D / 2) + t * (W / 2 + 35), name + "\n(מעל)", 6); continue; }
                Txt(c.Back + f * (D / 2), name, Math.Min(7, Math.Max(4, D / 5)));
                var leaves = Layout.Leaves(p, c.It.K);
                double zEnd = D + (leaves.Length == 0 ? 0 : leaves.Max()) + p.MinClear;
                if (c.Zone != null) foreach (var q in c.Zone.P) zEnd = Math.Max(zEnd, (q - c.Back).Dot(f));
                Ln(bl + f * zEnd, br + f * zEnd, LZone);
                var x = br + t * 12; Dim(x + f * D, x + f * zEnd, x + f * D + t * 0.01);
                string key = c.Edge + "|" + Math.Round(f.X, 3) + "|" + Math.Round(f.Y, 3);
                if (!runGeo.ContainsKey(key)) { runGeo[key] = (c.Back, t, f, 0); runs[key] = new List<V2>(); }
                var g = runGeo[key]; if (D > g.off) runGeo[key] = (g.o, g.t, g.f, D);
                runs[key].Add(bl); runs[key].Add(br);
            }
            foreach (var kv in runs)
            {
                var g = runGeo[kv.Key];
                var pts = kv.Value.OrderBy(v => (v - g.o).Dot(g.t)).ToList();
                var uniq = new List<V2>(); foreach (var q in pts) if (uniq.Count == 0 || Math.Abs((q - uniq[uniq.Count - 1]).Dot(g.t)) > 0.5) uniq.Add(q);
                var y = g.o + g.f * (g.off + 25);   // קו המידה – 25 ס"מ לפני חזית הארונות
                for (int i = 0; i + 1 < uniq.Count; i++)
                {
                    var a = uniq[i]; var b = uniq[i + 1];
                    // נקודת קו המידה: בגובה y לאורך הכיוון f
                    var line = a + g.f * ((y - a).Dot(g.f));
                    Dim(a, b, line);
                }
            }
        }

        // ---- חדר מוצע: קירות פנימיים, פתח הדלת וכיתוב
        static void DrawRoom(Inputs p, RoomFrame f, Action<V2, V2, string> Ln, Action<V2, string, double> Txt)
        {
            double L = f.LengthCm, Wd = f.WidthCm, dc = f.DoorCenterCm, hd = p.RoomDoor / 2;
            void L2(double x1, double y1, double x2, double y2) => Ln(f.At(x1, y1), f.At(x2, y2), LRoom);
            L2(0, 0, L, 0); L2(L, 0, L, Wd); L2(L, Wd, 0, Wd);
            L2(0, 0, 0, dc - hd); L2(0, dc + hd, 0, Wd);
            L2(0, dc - hd, -20, dc - hd); L2(0, dc + hd, -20, dc + hd);
            Txt(f.At(L / 2, Wd / 2), $"חדר מונים מוצע\n{Math.Round(L)}×{Math.Round(Wd)} ס\"מ", 10);
        }

        static string MEsc(string s) => (s ?? "").Replace("\\", "\\\\").Replace("{", "\\{").Replace("}", "\\}").Replace("\r\n", "\\P").Replace("\n", "\\P").Replace("\r", "\\P");

        static string Fmt(double v) => Math.Round(v).ToString();
        static string SafeName(string s)
        {
            foreach (var ch in "<>/\\\":;?*|,=`") s = s.Replace(ch, '_');
            return s;
        }

        /// <summary>בלוק לסוג ארון: גב על y=0, חזית לכיוון ‎+Y, מרכז ברוחב x=0. דלתות בשכבת הדלתות.</summary>
        static ObjectId Block(Database db, Transaction tr, string label, double w, double d, double[] leaves, double k, string unitKey)
        {
            string doors = leaves.Length == 0 ? "ללא דלת" : "דלת " + string.Join("+", leaves.Select(Fmt));
            string name = SafeName($"TIKTIN {label} {Fmt(w)}x{Fmt(d)} {doors} {unitKey}");
            var bt = (BlockTable)tr.GetObject(db.BlockTableId, OpenMode.ForRead);
            if (bt.Has(name)) return bt[name];
            bt.UpgradeOpen();
            var btr = new BlockTableRecord { Name = name, Origin = Point3d.Origin, Units = UnitsValue.Undefined };
            var id = bt.Add(btr); tr.AddNewlyCreatedDBObject(btr, true);
            void Put(Entity e, string layer) { e.Layer = layer; btr.AppendEntity(e); tr.AddNewlyCreatedDBObject(e, true); }

            var body = new Polyline();
            body.AddVertexAt(0, new Point2d(-w / 2 * k, 0), 0, 0, 0); body.AddVertexAt(1, new Point2d(w / 2 * k, 0), 0, 0, 0);
            body.AddVertexAt(2, new Point2d(w / 2 * k, d * k), 0, 0, 0); body.AddVertexAt(3, new Point2d(-w / 2 * k, d * k), 0, 0, 0);
            body.Closed = true; Put(body, LCab);
            // חזית – קו פנימי דק שמסמן את צד הדלת
            Put(new Line(new Point3d(-w / 2 * k, (d - 2) * k, 0), new Point3d(w / 2 * k, (d - 2) * k, 0)), LCab);
            // דלתות פתוחות ב-90°: כנף ראשונה בצד שמאל של העומד מול החזית (‎+X), שנייה בצד ימין
            if (leaves.Length >= 1) Leaf(Put, w / 2, d, leaves[0], false, k);
            if (leaves.Length >= 2) Leaf(Put, -w / 2, d, leaves[1], true, k);

            string[][] att = { new[] { "NO", "מספר ארון" }, new[] { "APTS", "דירות" }, new[] { "DESC", "תיאור" }, new[] { "SIZE", "גודל חיבור" } };
            double y = d / 2;
            foreach (var a in att)
            {
                var ad = new AttributeDefinition(new Point3d(0, y * k, 0), "", a[0], a[1], ObjectId.Null) { Invisible = true, Height = 3 * k, Preset = false };
                Put(ad, LCab); y -= 4;
            }
            return id;
        }

        static void Leaf(Action<Entity, string> Put, double hx, double y, double len, bool opensToPlusX, double k)
        {
            if (len <= 0) return;
            var hinge = new Point3d(hx * k, y * k, 0);
            Put(new Line(hinge, new Point3d(hx * k, (y + len) * k, 0)), LDoor);
            // קשת מהמצב הסגור (לאורך החזית) עד הפתוח (ניצב לחזית)
            if (opensToPlusX) Put(new Arc(hinge, len * k, 0, Math.PI / 2), LDoor);
            else Put(new Arc(hinge, len * k, Math.PI / 2, Math.PI), LDoor);
        }

        static void Layer(Database db, Transaction tr, string name, short color, ObjectId linetype)
        {
            var lt = (LayerTable)tr.GetObject(db.LayerTableId, OpenMode.ForRead);
            if (lt.Has(name)) return;
            lt.UpgradeOpen();
            var r = new LayerTableRecord { Name = name, Color = Color.FromColorIndex(ColorMethod.ByAci, color) };
            if (!linetype.IsNull) r.LinetypeObjectId = linetype;
            lt.Add(r); tr.AddNewlyCreatedDBObject(r, true);
        }

        static ObjectId LoadLinetype(Database db, Transaction tr, string name)
        {
            try
            {
                var lt = (LinetypeTable)tr.GetObject(db.LinetypeTableId, OpenMode.ForRead);
                if (!lt.Has(name))
                {
                    try { db.LoadLineTypeFile(name, db.Measurement == MeasurementValue.English ? "acad.lin" : "acadiso.lin"); } catch { }
                    lt = (LinetypeTable)tr.GetObject(db.LinetypeTableId, OpenMode.ForRead);
                }
                return lt.Has(name) ? lt[name] : ObjectId.Null;
            }
            catch { return ObjectId.Null; }
        }

        static ObjectId TextStyle(Database db, Transaction tr)
        {
            var st = (TextStyleTable)tr.GetObject(db.TextStyleTableId, OpenMode.ForRead);
            if (st.Has(StyleName)) return st[StyleName];
            try
            {
                st.UpgradeOpen();
                var r = new TextStyleTableRecord { Name = StyleName, FileName = "arial.ttf" };
                r.Font = new Autodesk.AutoCAD.GraphicsInterface.FontDescriptor("Arial", false, false, 177, 0);   // 177 = HEBREW_CHARSET
                var id = st.Add(r); tr.AddNewlyCreatedDBObject(r, true); return id;
            }
            catch { return db.Textstyle; }
        }

        static ObjectId DimStyle(Database db, Transaction tr, ObjectId textStyle, double k)
        {
            var ds = (DimStyleTable)tr.GetObject(db.DimStyleTableId, OpenMode.ForRead);
            if (ds.Has(DimStyleName)) return ds[DimStyleName];
            try
            {
                ds.UpgradeOpen();
                var r = new DimStyleTableRecord
                {
                    Name = DimStyleName, Dimtxt = 6 * k, Dimasz = 2.5 * k, Dimtsz = 1.5 * k, Dimexo = 1.5 * k, Dimexe = 2 * k, Dimgap = 1 * k,
                    Dimdec = 0, Dimtad = 1, Dimtih = false, Dimtoh = false, Dimtxsty = textStyle, Dimscale = 1, Dimlfac = 1, Dimzin = 8,
                };
                var id = ds.Add(r); tr.AddNewlyCreatedDBObject(r, true); return id;
            }
            catch { return db.Dimstyle; }
        }
    }
}
