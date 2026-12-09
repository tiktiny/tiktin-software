// טעינת התוסף באוטוקד: לשונית "טיקטין" בסרגל עם כפתור "חדר מונים" (הפקודה TKMETERROOM)
using System;
using System.IO;
using System.Reflection;
using System.Windows.Media.Imaging;
using Autodesk.AutoCAD.ApplicationServices;
using Autodesk.AutoCAD.Runtime;
using Autodesk.Windows;
using AcApp = Autodesk.AutoCAD.ApplicationServices.Application;

[assembly: ExtensionApplication(typeof(Tiktin.MeterRoom.App))]
[assembly: CommandClass(typeof(Tiktin.MeterRoom.Command))]

namespace Tiktin.MeterRoom
{
    public class App : IExtensionApplication
    {
        public const string TabId = "TIKTIN_TAB", TabTitle = "טיקטין", PanelTitle = "חדר מונים";

        public void Initialize()
        {
            try
            {
                if (ComponentManager.Ribbon != null) AddRibbon();
                else ComponentManager.ItemInitialized += OnItemInitialized;
                AcApp.SystemVariableChanged += (s, e) => { if (e.Name == "WSCURRENT") try { AddRibbon(); } catch { } };
                try { AcApp.DocumentManager.MdiActiveDocument?.Editor.WriteMessage("\nטיקטין – חדר מונים " + Version + " נטען. הפקודה: TKMETERROOM\n"); } catch { }
            }
            catch { /* אסור שתקלה בסרגל תפריע לאוטוקד */ }
        }

        void OnItemInitialized(object sender, RibbonItemEventArgs e)
        {
            if (ComponentManager.Ribbon == null) return;
            ComponentManager.ItemInitialized -= OnItemInitialized;
            try { AddRibbon(); } catch { }
        }

        public void Terminate() { }

        static void AddRibbon()
        {
            var rib = ComponentManager.Ribbon; if (rib == null) return;
            RibbonTab tab = null;
            foreach (var t in rib.Tabs) if (t.Id == TabId) tab = t;
            if (tab == null) { tab = new RibbonTab { Title = TabTitle, Id = TabId }; rib.Tabs.Add(tab); }
            foreach (var p in tab.Panels) if (p.Source?.Title == PanelTitle) return;
            var src = new RibbonPanelSource { Title = PanelTitle };
            var btn = new RibbonButton
            {
                Text = "העמדת ארונות\nחדר מונים", ShowText = true, ShowImage = true, Size = RibbonItemSize.Large, Orientation = System.Windows.Controls.Orientation.Vertical,
                LargeImage = Img("icon32.png"), Image = Img("icon16.png"),
                ToolTip = "העמדת ארונות מונים, פילרים, ארונות מדידה ומפסקים ראשיים בחדר המונים – לפי אפליקציה 1.1 של המשרד. הפקודה: TKMETERROOM",
                CommandParameter = "TKMETERROOM ", CommandHandler = new RunCommand(),
            };
            src.Items.Add(btn);
            tab.Panels.Add(new RibbonPanel { Source = src });
        }

        class RunCommand : System.Windows.Input.ICommand
        {
#pragma warning disable 67
            public event EventHandler CanExecuteChanged;
#pragma warning restore 67
            public bool CanExecute(object parameter) => true;
            public void Execute(object parameter)
            {
                try { AcApp.DocumentManager.MdiActiveDocument?.SendStringToExecute("\x03\x03_TKMETERROOM ", true, false, true); } catch { }
            }
        }

        public static BitmapImage Img(string name) => Brand.Img(name);
        public static string Version => Brand.Version;
    }
}
