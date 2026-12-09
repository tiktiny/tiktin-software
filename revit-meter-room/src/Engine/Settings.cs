// שמירת ההגדרות האחרונות במחשב (קובץ טקסט פשוט – עובד בכל גרסאות רוויט)
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;

namespace Tiktin.MeterRoom.Engine
{
    public static class Settings
    {
        static string FilePath => Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "Tiktin", "MeterRoom", "settings.txt");
        static readonly CultureInfo Inv = CultureInfo.InvariantCulture;

        public static void Save(Inputs p, IDictionary<string, string> extra)
        {
            try
            {
                var d = new Dictionary<string, string>
                {
                    ["height"] = p.Height.ToString(), ["pub"] = p.PubSize ?? "", ["pubFromBase"] = B(p.PubFromBase),
                    ["f1000w"] = p.F1000Width.ToString(Inv), ["base"] = B(p.HasBase), ["baseSize"] = p.BaseSize,
                    ["comm"] = B(p.HasComm), ["commSizes"] = string.Join(",", p.CommSizes), ["pv"] = B(p.HasPv), ["pvSize"] = p.PvSize,
                    ["gap"] = N(p.Gap), ["sgLe"] = N(p.SgLe), ["minClear"] = N(p.MinClear), ["roomDoor"] = N(p.RoomDoor), ["escape"] = N(p.Escape),
                    ["reserve"] = N(p.Reserve), ["width"] = N(p.Width), ["wallOff"] = N(p.WallOff), ["mbTop"] = B(p.MbTop), ["mbNoDoor"] = B(p.MbNoDoor),
                    ["holes"] = B(p.Holes), ["avoid"] = B(p.AvoidExisting), ["manHole"] = B(p.ManHole), ["holeOff"] = N(p.HoleOff), ["manSize"] = N(p.ManSize),
                };
                foreach (var e in p.Eq.Values) d["eq." + e.Key] = string.Join(";", new[] { e.W, e.D, e.H, e.Door1, e.Door2 }.Select(N));
                foreach (var h in p.HoleSize) d["hole." + h.Key] = N(h.Value[0]) + ";" + N(h.Value[1]);
                if (extra != null) foreach (var x in extra) d["x." + x.Key] = x.Value;
                Directory.CreateDirectory(Path.GetDirectoryName(FilePath));
                File.WriteAllLines(FilePath, d.Select(kv => kv.Key + "=" + (kv.Value ?? "").Replace("\n", " ")), new UTF8Encoding(false));
            }
            catch { }
        }

        public static Inputs Load(out Dictionary<string, string> extra)
        {
            var p = new Inputs(); extra = new Dictionary<string, string>();
            try
            {
                if (!File.Exists(FilePath)) return p;
                var d = File.ReadAllLines(FilePath, Encoding.UTF8).Where(l => l.Contains("=")).ToDictionary(l => l.Substring(0, l.IndexOf('=')), l => l.Substring(l.IndexOf('=') + 1));
                string S(string k, string def) => d.TryGetValue(k, out var v) ? v : def;
                double D(string k, double def) => d.TryGetValue(k, out var v) && double.TryParse(v, NumberStyles.Float, Inv, out var x) ? x : def;
                bool Bo(string k, bool def) => d.TryGetValue(k, out var v) ? v == "1" : def;
                if (Enum.TryParse(S("height", p.Height.ToString()), out BuildingHeight bh)) p.Height = bh;
                p.PubSize = S("pub", p.PubSize); p.PubFromBase = Bo("pubFromBase", false);
                p.F1000Width = (int)D("f1000w", 144); p.HasBase = Bo("base", false); p.BaseSize = S("baseSize", p.BaseSize);
                p.HasComm = Bo("comm", false); var cs = S("commSizes", "3X25").Split(',').Where(x => x.Length > 0).ToList(); if (cs.Count > 0) p.CommSizes = cs;
                p.HasPv = Bo("pv", false); p.PvSize = S("pvSize", p.PvSize);
                p.Gap = D("gap", p.Gap); p.SgLe = D("sgLe", p.SgLe); p.MinClear = D("minClear", p.MinClear); p.RoomDoor = D("roomDoor", p.RoomDoor);
                p.Escape = D("escape", p.Escape); p.Reserve = D("reserve", p.Reserve); p.Width = D("width", p.Width); p.WallOff = D("wallOff", p.WallOff);
                p.MbTop = Bo("mbTop", false); p.MbNoDoor = Bo("mbNoDoor", false);
                p.Holes = Bo("holes", true); p.AvoidExisting = Bo("avoid", true); p.ManHole = Bo("manHole", true); p.HoleOff = D("holeOff", p.HoleOff); p.ManSize = D("manSize", p.ManSize);
                foreach (var e in p.Eq.Values)
                    if (d.TryGetValue("eq." + e.Key, out var v))
                    {
                        var a = v.Split(';').Select(x => double.TryParse(x, NumberStyles.Float, Inv, out var y) ? y : -1).ToArray();
                        if (a.Length == 5 && a.All(x => x >= 0)) { e.W = a[0]; e.D = a[1]; e.H = a[2]; e.Door1 = a[3]; e.Door2 = a[4]; }
                    }
                foreach (var k in p.HoleSize.Keys.ToList())
                    if (d.TryGetValue("hole." + k, out var v))
                    {
                        var a = v.Split(';').Select(x => double.TryParse(x, NumberStyles.Float, Inv, out var y) ? y : -1).ToArray();
                        if (a.Length == 2 && a.All(x => x >= 0)) p.HoleSize[k] = a;
                    }
                foreach (var kv in d) if (kv.Key.StartsWith("x.")) extra[kv.Key.Substring(2)] = kv.Value;
            }
            catch { p = new Inputs(); }
            return p;
        }

        static string B(bool b) => b ? "1" : "0";
        static string N(double v) => v.ToString(Inv);
    }
}
