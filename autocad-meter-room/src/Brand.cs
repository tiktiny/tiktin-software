// לוגו, סמלים ומספר גרסה – בלי תלות באוטוקד (משמש גם בבדיקת החלון מחוץ לאוטוקד)
using System.IO;
using System.Reflection;
using System.Windows.Media.Imaging;

namespace Tiktin.MeterRoom
{
    public static class Brand
    {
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
