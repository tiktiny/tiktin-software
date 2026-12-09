using System;
using System.IO;
using System.Reflection;
using System.Windows.Media.Imaging;
using Autodesk.Revit.UI;

namespace Tiktin.MeterRoom
{
    public class App : IExternalApplication
    {
        public const string Tab = "טיקטין";

        public Result OnStartup(UIControlledApplication app)
        {
            try
            {
                try { app.CreateRibbonTab(Tab); } catch { }   // הלשונית כבר קיימת מתוסף אחר של טיקטין
                RibbonPanel panel = null;
                foreach (var p in app.GetRibbonPanels(Tab)) if (p.Name == "חדר מונים") panel = p;
                if (panel == null) panel = app.CreateRibbonPanel(Tab, "חדר מונים");
                var data = new PushButtonData("TiktinMeterRoom", "העמדת ארונות\nחדר מונים",
                    Assembly.GetExecutingAssembly().Location, typeof(Command).FullName)
                {
                    ToolTip = "העמדת ארונות מונים, פילרים, ארונות מדידה ומפסקים ראשיים בחדר המונים – לפי אפליקציה 1.1 של המשרד.",
                    LongDescription = "בחירת כמויות כמו באפליקציה 1.1, הצעת פילרים לפי כללי המשרד, סידור בשתי הדפנות עם מרחקי בטיחות ומילוט, וחורים ברצפה מתחת לארונות. בחדר קיים במודל או בקישור, או בחדר מוצע שהתוסף משרטט.",
                    LargeImage = Img("icon32.png"),
                    Image = Img("icon16.png"),
                };
                panel.AddItem(data);
            }
            catch { /* אסור שתקלה בסרגל תפיל את רוויט */ }
            return Result.Succeeded;
        }

        public Result OnShutdown(UIControlledApplication app) => Result.Succeeded;

        public static BitmapImage Img(string name)
        {
            try
            {
                var s = Assembly.GetExecutingAssembly().GetManifestResourceStream("Tiktin.MeterRoom." + name);
                if (s == null) return null;
                var ms = new MemoryStream(); s.CopyTo(ms); ms.Position = 0;
                var b = new BitmapImage(); b.BeginInit(); b.CacheOption = BitmapCacheOption.OnLoad; b.StreamSource = ms; b.EndInit(); b.Freeze();
                return b;
            }
            catch { return null; }
        }

        public static string Version
        {
            get
            {
                var a = Assembly.GetExecutingAssembly();
                var v = a.GetName().Version;
                string date = "";
                foreach (var m in a.GetCustomAttributes(typeof(AssemblyMetadataAttribute), false))
                    if (m is AssemblyMetadataAttribute am && am.Key == "BuildDate") date = am.Value;
                return $"{v.Major}.{v.Minor}.{v.Build}" + (string.IsNullOrEmpty(date) ? "" : " · " + date);
            }
        }
    }
}
