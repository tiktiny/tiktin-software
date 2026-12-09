// חלון הבחירה – כמו הכרטיסים של אפליקציה 1.1, עם מידות, מרווחים, חורים, משפחות ומיקום
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using Tiktin.MeterRoom.Engine;

namespace Tiktin.MeterRoom.Ui
{
    public class FamilyItem
    {
        public object Symbol; public string Text;
        public override string ToString() => Text;
    }

    public class MainWindow : Window
    {
        static readonly Brush Red = new SolidColorBrush(Color.FromRgb(0xc8, 0x20, 0x2f));
        static readonly Brush Ink = new SolidColorBrush(Color.FromRgb(0x17, 0x36, 0x4c));
        static readonly Brush Muted = new SolidColorBrush(Color.FromRgb(0x5b, 0x6b, 0x76));
        static readonly Brush Steel = new SolidColorBrush(Color.FromRgb(0xe9, 0xee, 0xf1));
        static readonly Brush Line = new SolidColorBrush(Color.FromRgb(0xd5, 0xde, 0xe3));
        static readonly Brush Warn = new SolidColorBrush(Color.FromRgb(0xb4, 0x53, 0x09));
        static readonly Brush Good = new SolidColorBrush(Color.FromRgb(0x2f, 0x85, 0x5a));

        public Inputs Result { get; private set; }
        public bool ExistingRoom => rbRoomExisting.IsChecked == true;
        public object SelectedRoom => cbRoom.SelectedItem;
        public bool UseExistingFamilies => rbFamExisting.IsChecked == true;
        public bool FacePlusY => chkPlusY.IsChecked == true;
        public Dictionary<string, object> FamilyMap = new Dictionary<string, object>();

        readonly Func<object, RoomGeom> roomInfo;
        readonly Func<object, double[]> measure;
        Inputs P;
        bool loading;
        readonly Dictionary<string, TextBox> num = new Dictionary<string, TextBox>();
        internal void TestSet(string key, string val, int roomIndex) { num[key].Text = val; if (roomIndex >= 0) { rbRoomExisting.IsChecked = true; cbRoom.SelectedIndex = roomIndex; } Recalc(); }
        RadioButton rbLt29, rb2942, rb42, rbF144, rbF160, rbBaseNo, rbBaseYes, rbCommNo, rbCommYes, rbPvNo, rbPvYes, rbRoomExisting, rbRoomNew, rbFamNew, rbFamExisting;
        ComboBox cbPub, cbBase, cbPv, cbRoom;
        CheckBox chkAvoid, chkPubFromBase, chkMbTop, chkMbNoDoor, chkHoles, chkMan, chkPlusY;
        TextBlock tbPubHint, tbSuggest, tbResult, tbRoomInfo; StackPanel spFix;
        StackPanel spComm, spBase, spPv, spCommBox, spFam;
        readonly Dictionary<string, ComboBox> famCombo = new Dictionary<string, ComboBox>();
        ScaleTransform zoom = new ScaleTransform(1, 1);


        public MainWindow(IEnumerable<object> rooms, IEnumerable<FamilyItem> families, Func<object, RoomGeom> roomInfo, Func<object, double[]> measure)
        {
            this.roomInfo = roomInfo; this.measure = measure;
            P = Settings.Load(out var extra);
            Title = "העמדת ארונות חדר מונים – טיקטין";
            FlowDirection = FlowDirection.RightToLeft;
            FontFamily = new FontFamily("Segoe UI"); FontSize = 13; Foreground = Ink;
            Background = Steel;
            var wa = SystemParameters.WorkArea;
            Width = Math.Min(1280, wa.Width - 20); Height = Math.Min(800, wa.Height - 20);
            WindowStartupLocation = WindowStartupLocation.CenterScreen;
            ResizeMode = ResizeMode.CanResize;

            var dock = new DockPanel();
            dock.Children.Add(Header()); DockPanel.SetDock((UIElement)dock.Children[0], Dock.Top);
            var bar = Buttons(); DockPanel.SetDock(bar, Dock.Bottom); dock.Children.Add(bar);

            var grid = new Grid { Margin = new Thickness(10, 8, 10, 8) };
            for (int i = 0; i < 3; i++) grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            var c1 = Col(grid, 0); var c2 = Col(grid, 1); var c3 = Col(grid, 2);

            // ---- עמודה 1: נתוני הבניין, פילרים, מרתף/מסחר/PV
            var k1 = Card(c1, "1. נתוני הבניין");
            Lbl(k1, "גובה הבניין");
            var hp = Row(k1); rbLt29 = Rb(hp, "עד 29 מ׳", "h"); rb2942 = Rb(hp, "29–42 מ׳", "h"); rb42 = Rb(hp, "42–128 מ׳", "h");
            Lbl(k1, "כמות יחידות דיור"); Num(k1, "units", 0, "הזינו כמות");
            Lbl(k1, "גודל מונה ציבורי בניין"); cbPub = Combo(k1, Layout.Sizes);
            tbPubHint = Hint(k1, "");
            chkPubFromBase = Chk(k1, "חיבור ציבורי בניין יוזן מחיבור משותף במרתף");

            var k2 = Card(c1, "2. פילרים ראשיים");
            var fr = new Grid(); for (int i = 0; i < 3; i++) fr.ColumnDefinitions.Add(new ColumnDefinition());
            NumIn(fr, 0, "פילר 1000", "f1000"); NumIn(fr, 1, "פילר 2 רגיל", "f2"); NumIn(fr, 2, "פילר 0", "f0");
            k2.Children.Add(fr);
            Lbl(k2, "רוחב פילר 1000");
            var fw = Row(k2); rbF144 = Rb(fw, "144 ס״מ (דלתות 81+61)", "fw"); rbF160 = Rb(fw, "160 ס״מ (2×80)", "fw");
            tbSuggest = Hint(k2, ""); tbSuggest.Foreground = Ink; tbSuggest.Background = new SolidColorBrush(Color.FromRgb(0xee, 0xf4, 0xfb)); tbSuggest.Padding = new Thickness(6);
            var bs = Btn("חזרה להצעת המערכת", (s, e) => { ApplySuggestion(); Recalc(); }); bs.HorizontalAlignment = HorizontalAlignment.Left; k2.Children.Add(bs);

            var k3 = Card(c1, "3. מרתף, מסחר ו-PV");
            Lbl(k3, "חיבור מרתף + טעינת מכוניות");
            var br = Row(k3); rbBaseNo = Rb(br, "אין", "base"); rbBaseYes = Rb(br, "יש חיבור מרתף", "base");
            spBase = new StackPanel(); k3.Children.Add(spBase); cbBase = Combo(spBase, Layout.Sizes);
            Lbl(k3, "מסחר בבניין");
            var cr = Row(k3); rbCommNo = Rb(cr, "אין מסחר", "comm"); rbCommYes = Rb(cr, "יש מסחר", "comm");
            spCommBox = new StackPanel(); k3.Children.Add(spCommBox);
            Lbl(spCommBox, "כמות יחידות מסחר (חיבורים)"); Num(spCommBox, "commCount", 1, "");
            spComm = new StackPanel(); spCommBox.Children.Add(spComm);
            Lbl(k3, "חיבור PV (מערכת סולארית)");
            var pr = Row(k3); rbPvNo = Rb(pr, "אין", "pv"); rbPvYes = Rb(pr, "יש חיבור PV", "pv");
            spPv = new StackPanel(); k3.Children.Add(spPv); cbPv = Combo(spPv, Layout.Sizes);

            // ---- עמודה 2: מידות, מרווחים
            var k4 = Card(c2, "4. מידות הציוד [ס״מ]");
            var t = new Grid(); string[] hd = { "פריט", "רוחב", "עומק", "גובה", "דלת" };
            t.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1.6, GridUnitType.Star) });
            for (int i = 1; i < 5; i++) t.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(i == 4 ? 1.5 : 1, GridUnitType.Star) });
            t.RowDefinitions.Add(new RowDefinition());
            for (int i = 0; i < hd.Length; i++) Cell(t, 0, i, new TextBlock { Text = hd[i], FontWeight = FontWeights.SemiBold, Margin = new Thickness(2) });
            int row = 1;
            foreach (var k in Layout.Keys)
            {
                var e = P.Eq[k]; t.RowDefinitions.Add(new RowDefinition());
                Cell(t, row, 0, new TextBlock { Text = e.Name, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(2) });
                Cell(t, row, 1, NumBox("w_" + k, e.W));
                if (k == "mb") Cell(t, row, 2, new TextBlock { Text = "לפי גודל", Foreground = Muted, FontSize = 11.5, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(2) });
                else Cell(t, row, 2, NumBox("d_" + k, e.D));
                Cell(t, row, 3, NumBox("h_" + k, e.H));
                if (k == "f1000")
                {
                    var sp = new StackPanel { Orientation = Orientation.Horizontal };
                    var a = NumBox("r_" + k, e.Door1); a.Width = 40; var b = NumBox("r2_" + k, e.Door2); b.Width = 40;
                    sp.Children.Add(a); sp.Children.Add(new TextBlock { Text = "+", VerticalAlignment = VerticalAlignment.Center }); sp.Children.Add(b);
                    Cell(t, row, 4, sp);
                }
                else Cell(t, row, 4, NumBox("r_" + k, e.Door1));
                row++;
            }
            k4.Children.Add(t);
            Hint(k4, "עומק מפסק ראשי: עד 3X160 – 30, עד 3X500 – 40, מעל – 50. ארון מדידה: עד 315A גובה 115, מעל – 170. דלת ברוחב הארון = דלת אחת, אחרת 2 דלתות.");
            chkMbTop = Chk(k4, "מפסק ראשי מעל ארון המדידה (חיבור עד 3X315)");
            chkMbNoDoor = Chk(k4, "מפסק ראשי ללא דלת");

            var k5 = Card(c2, "5. מרווחים ובטיחות [ס״מ]");
            var g5 = new Grid(); g5.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(2.2, GridUnitType.Star) }); g5.ColumnDefinitions.Add(new ColumnDefinition());
            int r5 = 0;
            void N5(string label, string key, double v) { g5.RowDefinitions.Add(new RowDefinition()); Cell(g5, r5, 0, new TextBlock { Text = label, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(2, 3, 2, 3), TextWrapping = TextWrapping.Wrap }); Cell(g5, r5, 1, NumBox(key, v)); r5++; }
            N5("מרווח בין ארונות (גם בקצוות)", "gap", P.Gap);
            N5("מפסק ראשי ↔ ארון מדידה (עד 3X315)", "sgLe", P.SgLe);
            N5("מרחק מול דלת ארון פתוחה (מינ׳ 60)", "minClear", P.MinClear);
            N5("דלת החדר – רוחב נטו", "roomDoor", P.RoomDoor);
            N5("מילוט: דלת ארון ↔ משקוף רחוק", "escape", P.Escape);
            N5("מרחק ארון מהקיר (פילר 1000 ומפסק – צמודים)", "wallOff", P.WallOff);
            N5("רזרבה מינימלית באורך", "reserve", P.Reserve);
            N5("רוחב חדר מוצע", "width", P.Width);
            k5.Children.Add(g5);

            // ---- עמודה 3: חורים, משפחות, מיקום, תוצאה
            var k6 = Card(c3, "6. חורים ברצפה מתחת לארונות");
            chkHoles = Chk(k6, "להוסיף חורים ברצפה (רצפה כפולה)");
            var g6 = new Grid(); for (int i = 0; i < 4; i++) g6.ColumnDefinitions.Add(new ColumnDefinition { Width = i % 2 == 0 ? new GridLength(1, GridUnitType.Star) : GridLength.Auto });
            var hn = new[] { ("c12", "ארון 12"), ("c6", "ארון 6"), ("f0", "פילר 0"), ("f2", "פילר 2"), ("f1000", "פילר 1000"), ("mb", "מפסק ראשי"), ("me", "מדידה ≤315"), ("meBig", "מדידה >315") };
            for (int i = 0; i < hn.Length; i++)
            {
                if (i % 2 == 0) g6.RowDefinitions.Add(new RowDefinition());
                int rr = i / 2, cc = (i % 2) * 2; var hs = P.HoleSize[hn[i].Item1];
                Cell(g6, rr, cc, new TextBlock { Text = hn[i].Item2, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(2) });
                var sp = new StackPanel { Orientation = Orientation.Horizontal };
                var a = NumBox("ha_" + hn[i].Item1, hs[0]); a.Width = 40; a.MinWidth = 0; a.HorizontalAlignment = HorizontalAlignment.Left; var b = NumBox("hd_" + hn[i].Item1, hs[1]); b.Width = 40; b.MinWidth = 0; b.HorizontalAlignment = HorizontalAlignment.Left;
                sp.Children.Add(a); sp.Children.Add(new TextBlock { Text = "×", VerticalAlignment = VerticalAlignment.Center }); sp.Children.Add(b);
                Cell(g6, rr, cc + 1, sp);
            }
            k6.Children.Add(g6);
            var g6b = new Grid(); g6b.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(2.2, GridUnitType.Star) }); g6b.ColumnDefinitions.Add(new ColumnDefinition());
            g6b.RowDefinitions.Add(new RowDefinition()); g6b.RowDefinitions.Add(new RowDefinition());
            Cell(g6b, 0, 0, new TextBlock { Text = "מרחק החור מהקיר", VerticalAlignment = VerticalAlignment.Center }); Cell(g6b, 0, 1, NumBox("holeOff", P.HoleOff));
            chkMan = new CheckBox { Content = "פתח ירידת אדם (מעל 20 מ״ר – 2)", Margin = new Thickness(0, 4, 0, 4), VerticalAlignment = VerticalAlignment.Center };
            chkMan.Checked += (s, e) => Recalc(); chkMan.Unchecked += (s, e) => Recalc();
            Cell(g6b, 1, 0, chkMan); Cell(g6b, 1, 1, NumBox("manSize", P.ManSize));
            k6.Children.Add(g6b);
            Hint(k6, "חורים: 10 ס״מ מהקיר, במרכז הארון; מפסק ראשי – במרכז הלוח. פתח אדם בפינה הרחוקה מהדלת, 10 ס״מ משני הקירות.");

            var k7 = Card(c3, "7. משפחות");
            var fr7 = Row(k7); rbFamNew = Rb(fr7, "משפחות חדשות של התוסף", "fam"); rbFamExisting = Rb(fr7, "משפחות קיימות במודל", "fam");
            spFam = new StackPanel(); k7.Children.Add(spFam);
            var famList = new List<FamilyItem> { new FamilyItem { Text = "— משפחה חדשה של התוסף —" } }; famList.AddRange(families);
            var gf = new Grid(); gf.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) }); gf.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(2.4, GridUnitType.Star) });
            int rf = 0;
            foreach (var k in Layout.Keys)
            {
                gf.RowDefinitions.Add(new RowDefinition());
                Cell(gf, rf, 0, new TextBlock { Text = P.Eq[k].Name, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(2) });
                var cb = new ComboBox { ItemsSource = famList, SelectedIndex = 0, Margin = new Thickness(2), Background = Brushes.White, FlowDirection = FlowDirection.LeftToRight };
                string key = k;
                if (extra.TryGetValue("fam." + k, out var fn)) { var hit = famList.FirstOrDefault(f => f.Text == fn); if (hit != null) cb.SelectedItem = hit; }
                cb.SelectionChanged += (s, e) => OnFamilyPicked(key, cb.SelectedItem as FamilyItem);
                famCombo[k] = cb; Cell(gf, rf, 1, cb); rf++;
            }
            spFam.Children.Add(gf);
            chkPlusY = Chk(spFam, "חזית המשפחות הקיימות לכיוון ‎+Y (הפיכה ב-180°)");
            Hint(spFam, "בבחירת משפחה קיימת – המידות בכרטיס 4 מתעדכנות לפי המשפחה. אפשר לשלב: פריט שנשאר \"חדשה\" ייווצר על ידי התוסף.");

            var k8 = Card(c3, "8. מיקום ההעמדה");
            rbRoomExisting = new RadioButton { Content = "חדר קיים במודל או בקישור", GroupName = "room", Margin = new Thickness(0, 2, 0, 2) }; k8.Children.Add(rbRoomExisting);
            cbRoom = new ComboBox { ItemsSource = rooms.ToList(), Margin = new Thickness(18, 2, 0, 4), Background = Brushes.White };
            if (cbRoom.Items.Count > 0) cbRoom.SelectedIndex = 0;
            k8.Children.Add(cbRoom);
            tbRoomInfo = Hint(k8, "");
            chkAvoid = Chk(k8, "להתחשב בציוד קיים בחדר (לוחות, עמודים) – הארונות יעקפו אותו"); chkAvoid.Margin = new Thickness(18, 2, 0, 4);
            rbRoomNew = new RadioButton { Content = "חדר מוצע – לוחצים בתוכנית פינה וכיוון, והתוסף משרטט את החדר", GroupName = "room", Margin = new Thickness(0, 2, 0, 2) }; k8.Children.Add(rbRoomNew);
            rbRoomExisting.Checked += (s, e) => Recalc(); rbRoomNew.Checked += (s, e) => Recalc(); cbRoom.SelectionChanged += (s, e) => Recalc();

            var k9 = Card(c3, "תוצאה");
            tbResult = new TextBlock { TextWrapping = TextWrapping.Wrap }; k9.Children.Add(tbResult); spFix = new StackPanel(); k9.Children.Add(spFix);

            var host = new Border { Child = grid, LayoutTransform = zoom };
            dock.Children.Add(new ScrollViewer { Content = host, VerticalScrollBarVisibility = ScrollBarVisibility.Auto, HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled });
            Content = dock;

            // ---- ערכים התחלתיים
            loading = true;
            (P.Height == BuildingHeight.Lt29 ? rbLt29 : P.Height == BuildingHeight.H29to42 ? rb2942 : rb42).IsChecked = true;
            cbPub.SelectedItem = P.PubSize; chkPubFromBase.IsChecked = P.PubFromBase;
            (P.F1000Width == 160 ? rbF160 : rbF144).IsChecked = true;
            (P.HasBase ? rbBaseYes : rbBaseNo).IsChecked = true; cbBase.SelectedItem = P.BaseSize;
            (P.HasComm ? rbCommYes : rbCommNo).IsChecked = true; num["commCount"].Text = P.CommSizes.Count.ToString();
            (P.HasPv ? rbPvYes : rbPvNo).IsChecked = true; cbPv.SelectedItem = P.PvSize;
            chkMbTop.IsChecked = P.MbTop; chkMbNoDoor.IsChecked = P.MbNoDoor; chkHoles.IsChecked = P.Holes; chkMan.IsChecked = P.ManHole; chkAvoid.IsChecked = P.AvoidExisting;
            bool famEx = extra.TryGetValue("famMode", out var fm) && fm == "existing";
            (famEx ? rbFamExisting : rbFamNew).IsChecked = true; chkPlusY.IsChecked = extra.TryGetValue("plusY", out var py) && py == "1";
            bool roomNew = (extra.TryGetValue("roomMode", out var rm) && rm == "new") || cbRoom.Items.Count == 0;
            (roomNew ? rbRoomNew : rbRoomExisting).IsChecked = true;
            if (cbRoom.Items.Count == 0) { rbRoomExisting.IsEnabled = false; cbRoom.IsEnabled = false; }
            RenderCommList(P.CommSizes);
            loading = false;

            rbLt29.Checked += (s, e) => OnHeight(); rb2942.Checked += (s, e) => OnHeight(); rb42.Checked += (s, e) => OnHeight();
            num["units"].TextChanged += (s, e) => { if (!loading) { ApplySuggestion(); Recalc(); } };
            num["commCount"].TextChanged += (s, e) => { if (!loading) { RenderCommList(null); Recalc(); } };
            rbF144.Checked += (s, e) => OnF1000(); rbF160.Checked += (s, e) => OnF1000();
            Recalc();
            Loaded += (s, e) => FitToScreen();
        }

        // ------------------------------------------------------------ בניית רכיבים
        UIElement Header()
        {
            var b = new Border { Background = Brushes.White, BorderBrush = Red, BorderThickness = new Thickness(0, 0, 0, 3) };
            var g = new DockPanel { Margin = new Thickness(14, 6, 14, 6) };
            var logo = new Image { Source = App.Img("logo.png"), Height = 46, Margin = new Thickness(0, 0, 0, 0) };
            g.Children.Add(logo); DockPanel.SetDock(logo, Dock.Right);
            var tx = new StackPanel { Margin = new Thickness(14, 0, 14, 0), VerticalAlignment = VerticalAlignment.Center };
            tx.Children.Add(new TextBlock { Text = "העמדת ארונות חדר מונים", FontSize = 21, FontWeight = FontWeights.Bold });
            tx.Children.Add(new TextBlock { Text = "לפי אפליקציה 1.1 – תכנון חדר מונים של חברת החשמל · גרסה " + App.Version, Foreground = Muted, FontSize = 12.5 });
            g.Children.Add(tx); DockPanel.SetDock(tx, Dock.Right);
            var z = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Center };
            z.Children.Add(Btn("−", (s, e) => SetZoom(zoom.ScaleX - 0.1), 40));
            z.Children.Add(Btn("100%", (s, e) => SetZoom(1), 56));
            z.Children.Add(Btn("+", (s, e) => SetZoom(zoom.ScaleX + 0.1), 40));
            z.Children.Add(Btn("התאמה למסך", (s, e) => FitToScreen(), 0));
            g.Children.Add(z);
            b.Child = g; return b;
        }

        UIElement Buttons()
        {
            var b = new Border { Background = Brushes.White, BorderBrush = Line, BorderThickness = new Thickness(0, 1, 0, 0), Padding = new Thickness(12, 8, 12, 8) };
            var sp = new StackPanel { Orientation = Orientation.Horizontal };
            var ok = Btn("העמדה במודל", (s, e) => OnOk(), 170); ok.Background = Red; ok.Foreground = Brushes.White; ok.FontWeight = FontWeights.Bold;
            sp.Children.Add(ok);
            sp.Children.Add(Btn("שמירת הגדרות", (s, e) => { Read(); SaveAll(); tbResult.Inlines.InsertBefore(tbResult.Inlines.FirstInline, new System.Windows.Documents.Run("ההגדרות נשמרו במחשב.\n") { Foreground = Good }); }, 140));
            sp.Children.Add(Btn("איפוס", (s, e) => ResetAll(), 100));
            sp.Children.Add(Btn("ביטול", (s, e) => { DialogResult = false; }, 100));
            b.Child = sp; return b;
        }

        StackPanel Col(Grid g, int i) { var s = new StackPanel { Margin = new Thickness(5, 0, 5, 0) }; Grid.SetColumn(s, i); g.Children.Add(s); return s; }
        StackPanel Card(StackPanel col, string title)
        {
            var b = new Border { Background = Brushes.White, BorderBrush = Line, BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(8), Padding = new Thickness(10, 6, 10, 8), Margin = new Thickness(0, 0, 0, 8) };
            var s = new StackPanel(); s.Children.Add(new TextBlock { Text = title, FontSize = 15, FontWeight = FontWeights.Bold, Margin = new Thickness(0, 0, 0, 4) });
            b.Child = s; col.Children.Add(b); return s;
        }
        void Lbl(Panel p, string t) => p.Children.Add(new TextBlock { Text = t, FontWeight = FontWeights.SemiBold, Margin = new Thickness(0, 5, 0, 1) });
        TextBlock Hint(Panel p, string t) { var x = new TextBlock { Text = t, Foreground = Muted, FontSize = 11.5, TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 3, 0, 2) }; p.Children.Add(x); return x; }
        WrapPanel Row(Panel p) { var w = new WrapPanel(); p.Children.Add(w); return w; }
        RadioButton Rb(Panel p, string t, string g) { var r = new RadioButton { Content = t, GroupName = g, Margin = new Thickness(0, 2, 14, 2) }; r.Checked += (s, e) => Recalc(); p.Children.Add(r); return r; }
        CheckBox Chk(Panel p, string t) { var c = new CheckBox { Content = t, Margin = new Thickness(0, 4, 0, 2) }; c.Checked += (s, e) => Recalc(); c.Unchecked += (s, e) => Recalc(); p.Children.Add(c); return c; }
        ComboBox Combo(Panel p, IEnumerable<string> items)
        {
            var c = new ComboBox { ItemsSource = items.ToList(), Margin = new Thickness(0, 2, 0, 2), Background = Brushes.White, FlowDirection = FlowDirection.LeftToRight, HorizontalContentAlignment = HorizontalAlignment.Right };
            c.SelectionChanged += (s, e) => Recalc(); p.Children.Add(c); return c;
        }
        Button Btn(string t, RoutedEventHandler h, double w = 0)
        {
            var b = new Button { Content = t, Margin = new Thickness(4, 2, 4, 2), Padding = new Thickness(12, 5, 12, 5), MinHeight = 34, FontSize = 14, Background = Brushes.White, BorderBrush = Red, Foreground = Red };
            if (w > 0) b.MinWidth = w; b.Click += h; return b;
        }
        TextBox NumBox(string key, double v)
        {
            var tb = new TextBox { Text = v.ToString(CultureInfo.InvariantCulture), Margin = new Thickness(2), Padding = new Thickness(2, 2, 2, 2), Background = Brushes.White, FlowDirection = FlowDirection.LeftToRight, TextAlignment = TextAlignment.Center, MinWidth = 40 };
            tb.TextChanged += (s, e) => Recalc(); num[key] = tb; return tb;
        }
        void Num(Panel p, string key, double v, string ph) { var tb = NumBox(key, v); tb.HorizontalAlignment = HorizontalAlignment.Stretch; if (key == "units") tb.Text = ""; p.Children.Add(tb); }
        void NumIn(Grid g, int col, string label, string key)
        {
            var s = new StackPanel { Margin = new Thickness(2) }; s.Children.Add(new TextBlock { Text = label, FontWeight = FontWeights.SemiBold });
            var tb = NumBox(key, 0); s.Children.Add(tb); Grid.SetColumn(s, col); g.Children.Add(s);
        }
        static void Cell(Grid g, int r, int c, UIElement e) { Grid.SetRow(e, r); Grid.SetColumn(e, c); g.Children.Add(e); }

        void RenderCommList(List<string> init)
        {
            var cur = init ?? spComm.Children.OfType<StackPanel>().Select(x => (x.Children[1] as ComboBox)?.SelectedItem as string).ToList();
            int n = (int)Math.Max(1, Math.Min(60, D("commCount", 1)));
            spComm.Children.Clear();
            for (int i = 0; i < n; i++)
            {
                var s = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 1, 0, 1) };
                s.Children.Add(new TextBlock { Text = $"{i + 1}.", Width = 24, VerticalAlignment = VerticalAlignment.Center });
                var c = new ComboBox { ItemsSource = Layout.Sizes, Width = 100, Background = Brushes.White, FlowDirection = FlowDirection.LeftToRight };
                c.SelectedItem = i < cur.Count && cur[i] != null ? cur[i] : "3X25";
                c.SelectionChanged += (x, y) => Recalc();
                s.Children.Add(c); spComm.Children.Add(s);
            }
        }

        // ------------------------------------------------------------ קריאה וחישוב
        double D(string key, double def)
        {
            if (!num.TryGetValue(key, out var tb)) return def;
            var s = (tb.Text ?? "").Trim();
            if (double.TryParse(s, NumberStyles.Float, CultureInfo.InvariantCulture, out var v) || double.TryParse(s, NumberStyles.Float, CultureInfo.CurrentCulture, out v)) return v;
            return def;
        }

        void Read()
        {
            var p = P;
            p.Height = rbLt29.IsChecked == true ? BuildingHeight.Lt29 : rb2942.IsChecked == true ? BuildingHeight.H29to42 : BuildingHeight.H42to128;
            p.Units = (int)Math.Max(0, Math.Floor(D("units", 0)));
            p.PubSize = cbPub.SelectedItem as string ?? ""; p.PubFromBase = chkPubFromBase.IsChecked == true;
            p.F1000 = (int)Math.Max(0, D("f1000", 0)); p.F2 = (int)Math.Max(0, D("f2", 0)); p.F0 = (int)Math.Max(0, D("f0", 0));
            p.F1000Width = rbF160.IsChecked == true ? 160 : 144;
            p.HasBase = rbBaseYes.IsChecked == true; p.BaseSize = cbBase.SelectedItem as string ?? "3X400";
            p.HasComm = rbCommYes.IsChecked == true;
            p.CommSizes = spComm.Children.OfType<StackPanel>().Select(x => (x.Children[1] as ComboBox)?.SelectedItem as string ?? "3X25").ToList();
            p.HasPv = rbPvYes.IsChecked == true; p.PvSize = cbPv.SelectedItem as string ?? "3X100";
            foreach (var k in Layout.Keys)
            {
                var e = p.Eq[k];
                e.W = D("w_" + k, e.W); if (k != "mb") e.D = D("d_" + k, e.D); e.H = D("h_" + k, e.H);
                e.Door1 = D("r_" + k, e.Door1); if (k == "f1000") e.Door2 = D("r2_" + k, e.Door2);
            }
            p.MbTop = chkMbTop.IsChecked == true; p.MbNoDoor = chkMbNoDoor.IsChecked == true;
            p.Gap = D("gap", 15); p.SgLe = Math.Max(-30, D("sgLe", 10)); p.MinClear = Math.Max(60, D("minClear", 62)); p.RoomDoor = Math.Max(70, D("roomDoor", 80));
            p.Escape = D("escape", 65); p.WallOff = Math.Max(0, D("wallOff", 4)); p.Reserve = Math.Max(0, D("reserve", 10)); p.Width = D("width", 320);
            p.AvoidExisting = chkAvoid.IsChecked == true;
            p.Holes = chkHoles.IsChecked == true; p.ManHole = chkMan.IsChecked == true; p.HoleOff = D("holeOff", 10); p.ManSize = D("manSize", 80);
            foreach (var k in p.HoleSize.Keys.ToList()) p.HoleSize[k] = new[] { D("ha_" + k, p.HoleSize[k][0]), D("hd_" + k, p.HoleSize[k][1]) };
        }

        void OnHeight()
        {
            if (loading) return;
            loading = true; Read(); cbPub.SelectedItem = Layout.PubDefault[P.Height]; loading = false;
            ApplySuggestion(); Recalc();
        }

        void OnF1000()
        {
            if (loading) return;
            P.F1000Width = rbF160.IsChecked == true ? 160 : 144; Layout.ApplyF1000Width(P);
            loading = true; num["w_f1000"].Text = P.Eq["f1000"].W.ToString(); num["r_f1000"].Text = P.Eq["f1000"].Door1.ToString(); num["r2_f1000"].Text = P.Eq["f1000"].Door2.ToString(); loading = false;
            Recalc();
        }

        void ApplySuggestion()
        {
            Read(); var s = Layout.Suggest(P);
            loading = true; num["f1000"].Text = s.F1000.ToString(); num["f2"].Text = s.F2.ToString(); num["f0"].Text = s.F0.ToString(); loading = false;
        }

        void OnFamilyPicked(string key, FamilyItem fi)
        {
            FamilyMap[key] = fi?.Symbol;
            if (fi?.Symbol == null || measure == null) { Recalc(); return; }
            var m = measure(fi.Symbol);   // [רוחב, עומק, גובה] בס"מ
            if (m != null)
            {
                loading = true;
                num["w_" + key].Text = Math.Round(m[0], 1).ToString(CultureInfo.InvariantCulture);
                if (num.ContainsKey("d_" + key)) num["d_" + key].Text = Math.Round(m[1], 1).ToString(CultureInfo.InvariantCulture);
                num["h_" + key].Text = Math.Round(m[2], 1).ToString(CultureInfo.InvariantCulture);
                loading = false;
            }
            Recalc();
        }

        Plan last; RoomGeom lastGeom;
        readonly Dictionary<object, RoomGeom> geomCache = new Dictionary<object, RoomGeom>();
        public RoomGeom SelectedGeom => lastGeom;

        void PushToUi(Inputs q)
        {
            loading = true;
            chkMbTop.IsChecked = q.MbTop; chkMbNoDoor.IsChecked = q.MbNoDoor;
            num["minClear"].Text = q.MinClear.ToString(CultureInfo.InvariantCulture); num["sgLe"].Text = q.SgLe.ToString(CultureInfo.InvariantCulture);
            num["gap"].Text = q.Gap.ToString(CultureInfo.InvariantCulture);
            if (q.F1000Width != P.F1000Width) { (q.F1000Width == 160 ? rbF160 : rbF144).IsChecked = true; num["w_f1000"].Text = q.Eq["f1000"].W.ToString(); num["r_f1000"].Text = q.Eq["f1000"].Door1.ToString(); num["r2_f1000"].Text = q.Eq["f1000"].Door2.ToString(); }
            loading = false;
        }
        void Recalc()
        {
            if (loading || tbResult == null) return;
            Read();
            spBase.Visibility = P.HasBase ? Visibility.Visible : Visibility.Collapsed;
            spCommBox.Visibility = P.HasComm ? Visibility.Visible : Visibility.Collapsed;
            spPv.Visibility = P.HasPv ? Visibility.Visible : Visibility.Collapsed;
            cbPub.IsEnabled = !P.PubFromBase;
            spFam.Visibility = rbFamExisting.IsChecked == true ? Visibility.Visible : Visibility.Collapsed;
            cbRoom.IsEnabled = chkAvoid.IsEnabled = rbRoomExisting.IsChecked == true;
            var pl = Layout.PubPlacement(Layout.PubVal(P));
            tbPubHint.Text = pl.Txt;
            tbResult.Inlines.Clear(); tbRoomInfo.Text = "";
            if (P.Units <= 0) { tbSuggest.Text = ""; tbResult.Inlines.Add(new System.Windows.Documents.Run("הזינו כמות יחידות דיור כדי לחשב את החדר.") { Foreground = Muted }); last = null; spFix.Children.Clear(); return; }
            tbSuggest.Text = string.Join("\n", Layout.Suggest(P).Msg.Select(m => "• " + m));

            lastGeom = null;
            if (rbRoomExisting.IsChecked == true && cbRoom.SelectedItem != null && roomInfo != null)
            {
                if (!geomCache.TryGetValue(cbRoom.SelectedItem, out lastGeom)) { lastGeom = roomInfo(cbRoom.SelectedItem); geomCache[cbRoom.SelectedItem] = lastGeom; }
                var g = lastGeom;
                if (g.Error != null) { tbRoomInfo.Text = g.Error; tbRoomInfo.Foreground = Warn; }
                else
                {
                    tbRoomInfo.Text = (g.Rect ? $"חדר מלבני {Math.Round(g.L)}×{Math.Round(g.W)} ס״מ" : $"חדר לא מלבני ({Poly.Simplify(g.Outer).Count} קירות)") + " · " +
                        (g.DoorFound ? "דלת הכניסה נמצאה במודל" : "לא נמצאה דלת – תתבקשו ללחוץ ליד הכניסה") + (g.Obstacles.Count > 0 ? $" · ציוד קיים בחדר: {g.Obstacles.Count} פריטים – הארונות יעקפו אותו" : "");
                    tbRoomInfo.Foreground = Muted;
                }
            }
            var geom = lastGeom != null && lastGeom.Error == null ? lastGeom : null;
            var plan = Planner.Make(P, geom);
            last = plan;
            foreach (var m in plan.Msg) tbResult.Inlines.Add(new System.Windows.Documents.Run("• " + m + "\n"));
            foreach (var w in plan.Warn) tbResult.Inlines.Add(new System.Windows.Documents.Run("⚠ " + w + "\n") { Foreground = Warn, FontWeight = FontWeights.SemiBold });
            if (plan.Ok) tbResult.Inlines.Add(new System.Windows.Documents.Run("✔ כל הארונות נכנסים לפי הדרישות.\n") { Foreground = Good, FontWeight = FontWeights.SemiBold });
            if (plan.Rect && plan.R != null)
                foreach (var wl in new[] { ('A', plan.R.WA), ('B', plan.R.WB) })
                {
                    tbResult.Inlines.Add(new System.Windows.Documents.Run($"דופן {wl.Item1}" + (wl.Item1 == 'A' ? " (שמאל בכניסה): " : " (ימין בכניסה): ")) { FontWeight = FontWeights.SemiBold });
                    tbResult.Inlines.Add(new System.Windows.Documents.Run(wl.Item2.Items.Count == 0 ? "אין פריטים\n" : string.Join(" · ", wl.Item2.Items.Select(i => i.Name + (i.No > 0 ? " " + i.No : "") + (i.Top ? " (מעל)" : ""))) + "\n"));
                }
            else tbResult.Inlines.Add(new System.Windows.Documents.Run("לאורך הקירות: " + string.Join(" · ", plan.Items.Select(c => c.It.Name + (c.It.No > 0 ? " " + c.It.No : "") + (c.It.Top ? " (מעל)" : ""))) + "\n"));
            if (plan.Holes.Count > 0) tbResult.Inlines.Add(new System.Windows.Documents.Run($"חורים ברצפה: {plan.Holes.Count(h => !h.H.Man)} מתחת לציוד + {plan.Holes.Count(h => h.H.Man)} פתחי אדם.\n"));
            // הצעות לשינוי כשלא נכנס
            spFix.Children.Clear();
            if (!plan.Ok)
            {
                var fixes = Planner.Fixes(P, geom);
                if (fixes.Count > 0) spFix.Children.Add(new TextBlock { Text = "הצעות לשינוי – החדר יעבור אם:", FontWeight = FontWeights.Bold, Margin = new Thickness(0, 4, 0, 2) });
                foreach (var fx in fixes)
                {
                    var b = Btn("החלה: " + fx.Text, (s, e) => { var q = P.Clone(); fx.Apply(q); PushToUi(q); Recalc(); });
                    b.HorizontalContentAlignment = HorizontalAlignment.Right; ((Button)b).Content = new TextBlock { Text = "החלה: " + fx.Text, TextWrapping = TextWrapping.Wrap };
                    spFix.Children.Add(b);
                }
                var adv = Planner.SizeAdvice(P, geom);
                if (adv != null) spFix.Children.Add(new TextBlock { Text = (fixes.Count > 0 ? "או – " : "") + adv, TextWrapping = TextWrapping.Wrap, Foreground = Warn, Margin = new Thickness(0, 4, 0, 0) });
            }
        }

        void SetZoom(double z) { z = Math.Max(0.7, Math.Min(1.6, Math.Round(z * 100) / 100)); zoom.ScaleX = zoom.ScaleY = z; }
        void FitToScreen()
        {
            if (!(Content is DockPanel)) return;
            SetZoom(1); UpdateLayout();
            var sv = ((DockPanel)Content).Children.OfType<ScrollViewer>().FirstOrDefault(); if (sv == null) return;
            var host = (FrameworkElement)sv.Content;
            host.Measure(new Size(sv.ActualWidth, double.PositiveInfinity));
            double need = host.DesiredSize.Height, have = sv.ActualHeight;
            if (need > 0 && have > 0 && need > have) SetZoom(Math.Max(0.7, have / need));
        }

        void ResetAll()
        {
            var units = num["units"].Text;
            P = new Inputs();
            loading = true;
            foreach (var k in Layout.Keys)
            {
                var e = P.Eq[k]; num["w_" + k].Text = e.W.ToString(); if (num.ContainsKey("d_" + k)) num["d_" + k].Text = e.D.ToString(); num["h_" + k].Text = e.H.ToString(); num["r_" + k].Text = e.Door1.ToString();
                if (k == "f1000") num["r2_" + k].Text = e.Door2.ToString();
            }
            foreach (var h in P.HoleSize) { num["ha_" + h.Key].Text = h.Value[0].ToString(); num["hd_" + h.Key].Text = h.Value[1].ToString(); }
            num["gap"].Text = "15"; num["sgLe"].Text = "10"; num["minClear"].Text = "62"; num["roomDoor"].Text = "80"; num["escape"].Text = "65"; num["wallOff"].Text = "4"; num["reserve"].Text = "10"; num["width"].Text = "320";
            num["holeOff"].Text = "10"; num["manSize"].Text = "80"; num["commCount"].Text = "1";
            rbLt29.IsChecked = true; cbPub.SelectedItem = "3X63"; chkPubFromBase.IsChecked = false; rbF144.IsChecked = true;
            rbBaseNo.IsChecked = true; cbBase.SelectedItem = "3X400"; rbCommNo.IsChecked = true; rbPvNo.IsChecked = true; cbPv.SelectedItem = "3X100";
            chkMbTop.IsChecked = false; chkMbNoDoor.IsChecked = false; chkHoles.IsChecked = true; chkMan.IsChecked = true; chkAvoid.IsChecked = true;
            rbFamNew.IsChecked = true; chkPlusY.IsChecked = false; foreach (var c in famCombo.Values) c.SelectedIndex = 0;
            RenderCommList(new List<string> { "3X25" });
            num["units"].Text = units;
            loading = false;
            ApplySuggestion(); Recalc();
        }

        void SaveAll()
        {
            var extra = new Dictionary<string, string>
            {
                ["famMode"] = rbFamExisting.IsChecked == true ? "existing" : "new",
                ["plusY"] = chkPlusY.IsChecked == true ? "1" : "0",
                ["roomMode"] = rbRoomNew.IsChecked == true ? "new" : "existing",
            };
            foreach (var kv in famCombo) if (kv.Value.SelectedItem is FamilyItem fi && fi.Symbol != null) extra["fam." + kv.Key] = fi.Text;
            Settings.Save(P, extra);
        }

        void OnOk()
        {
            Read(); Recalc();
            if (P.Units <= 0) { MessageBox.Show(this, "יש להזין כמות יחידות דיור.", "חדר מונים", MessageBoxButton.OK, MessageBoxImage.Information, MessageBoxResult.OK, MessageBoxOptions.RtlReading | MessageBoxOptions.RightAlign); return; }
            if (rbRoomExisting.IsChecked == true)
            {
                if (cbRoom.SelectedItem == null) { MessageBox.Show(this, "יש לבחור חדר.", "חדר מונים", MessageBoxButton.OK, MessageBoxImage.Information, MessageBoxResult.OK, MessageBoxOptions.RtlReading | MessageBoxOptions.RightAlign); return; }
                if (lastGeom != null && lastGeom.Error != null) { MessageBox.Show(this, lastGeom.Error, "חדר מונים", MessageBoxButton.OK, MessageBoxImage.Information, MessageBoxResult.OK, MessageBoxOptions.RtlReading | MessageBoxOptions.RightAlign); return; }
            }
            if (last != null && !last.Ok)
            {
                var a = MessageBox.Show(this, "החדר לא עומד בכל הכללים:\n\n" + string.Join("\n", last.Warn) + "\n\nלהעמיד בכל זאת?", "חדר מונים", MessageBoxButton.YesNo, MessageBoxImage.Warning, MessageBoxResult.No, MessageBoxOptions.RtlReading | MessageBoxOptions.RightAlign);
                if (a != MessageBoxResult.Yes) return;
            }
            foreach (var kv in famCombo) FamilyMap[kv.Key] = (kv.Value.SelectedItem as FamilyItem)?.Symbol;
            SaveAll();
            Result = P;
            DialogResult = true;
        }
    }
}
