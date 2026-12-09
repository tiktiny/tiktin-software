// בדיקת חישוב התוסף מול תוצאות אפליקציה 1.1 (נלקחו מהאפליקציה החיה 9.12.2026, חדר חדש ברוחב 320)
using System;
using System.Collections.Generic;
using System.Linq;
using Tiktin.MeterRoom.Engine;

static class Program
{
    static int fails;
    static void Eq(string what, object want, object got)
    {
        if (!Equals(want?.ToString(), got?.ToString())) { fails++; Console.WriteLine($"FAIL {what}: want [{want}] got [{got}]"); }
    }

    static Result Run(BuildingHeight h, int units, string pub, string bas = null, string[] comm = null, string pv = null)
    {
        var p = new Inputs { Height = h, Units = units, PubSize = pub };
        if (bas != null) { p.HasBase = true; p.BaseSize = bas; }
        if (comm != null) { p.HasComm = true; p.CommSizes = comm.ToList(); }
        if (pv != null) { p.HasPv = true; p.PvSize = pv; }
        var s = Layout.Suggest(p); p.F1000 = s.F1000; p.F2 = s.F2; p.F0 = s.F0;
        return Layout.Build(p, 320);
    }

    // שורה: "שם|דירות|רוחב|התחלה|סיום"
    static void Rows(string name, IEnumerable<Item> items, string[] want)
    {
        var got = items.Select(i => $"{i.Name}{(i.No > 0 ? " מס׳ " + i.No : "")}|{i.Apts}|{i.W}|{i.Start}|{i.End}").ToArray();
        Eq(name + " count", want.Length, got.Length);
        for (int i = 0; i < Math.Min(want.Length, got.Length); i++) Eq($"{name}[{i}]", want[i], got[i]);
    }

    static int Main()
    {
        var r = Run(BuildingHeight.Lt29, 30, "3X63");
        Eq("1 L", 290, r.L);
        Rows("1A", r.WA.Items, new[] { "ארון 12 מונים מס׳ 1|1–12|115|15|130" });
        Rows("1B", r.WB.Items, new[] { "ארון 12 מונים מס׳ 2|13–24|115|160|275", "ארון 12 מונים מס׳ 3|25–30 + ציבורי|115|30|145" });

        r = Run(BuildingHeight.H29to42, 50, "3X200");
        Eq("2 L", 520, r.L);
        Rows("2A", r.WA.Items, new[] { "פילר 1000||144|15|159", "ארון 12 מונים מס׳ 1|1–12|115|174|289", "ארון 12 מונים מס׳ 2|13–24|115|304|419" });
        Rows("2B", r.WB.Items, new[] { "ארון 12 מונים מס׳ 3|25–36|115|390|505", "ארון 12 מונים מס׳ 4|37–48|115|260|375", "ארון 6 מונים מס׳ 5|49–50|62|183|245",
            "ארון מדידה – ציבורי בניין||68|100|168", "מפסק ראשי – ציבורי בניין||60|30|90" });

        r = Run(BuildingHeight.H42to128, 100, "3X400", "3X400", new[] { "3X25", "3X160" }, "3X100");
        Eq("3 L", 1160, r.L);
        Rows("3A", r.WA.Items, new[] { "פילר 1000||144|15|159", "פילר 1000||144|174|318", "פילר 1000||144|333|477",
            "ארון 12 מונים מס׳ 1|1–12|115|492|607", "ארון 12 מונים מס׳ 2|13–24|115|622|737", "ארון 12 מונים מס׳ 3|25–36|115|752|867",
            "ארון 12 מונים מס׳ 4|37–48|115|882|997", "ארון 12 מונים מס׳ 5|49–60|115|1012|1127" });
        Rows("3B", r.WB.Items, new[] { "ארון 12 מונים מס׳ 6|61–72|115|1030|1145", "ארון 12 מונים מס׳ 7|73–84|115|900|1015", "ארון 12 מונים מס׳ 8|85–96|115|770|885",
            "ארון 6 מונים מס׳ 9|97–100|62|693|755", "ארון מדידה – ציבורי בניין||68|610|678", "מפסק ראשי – ציבורי בניין||60|540|600",
            "ארון מדידה – מרתף||68|457|525", "מפסק ראשי – מרתף||60|387|447", "ארון מדידה – מסחר 2||68|304|372", "מפסק ראשי – מסחר 2||60|234|294",
            "ארון 6 מונים – מסחר + PV מס׳ 10|מסחר + PV 1–2|62|157|219" });

        r = Run(BuildingHeight.Lt29, 40, "3X125");
        Eq("4 L", 450, r.L);
        Rows("4A", r.WA.Items, new[] { "פילר 1000||144|15|159", "ארון 12 מונים מס׳ 1|1–12|115|174|289", "ארון 12 מונים מס׳ 2|13–24|115|304|419" });
        Rows("4B", r.WB.Items, new[] { "ארון 12 מונים מס׳ 3|25–36|115|320|435", "ארון 6 מונים מס׳ 4|37–40|62|243|305", "ארון מדידה – ציבורי בניין||68|160|228", "מפסק ראשי – ציבורי בניין||60|90|150" });

        // חורים: לכל פריט חור, ועוד פתח אדם אחד (החדר קטן מ-20 מ"ר)
        Eq("4 holes", 7 + 1, r.Holes.Count);
        Eq("4 man", 1, r.Holes.Count(h => h.Man));

        Console.WriteLine(fails == 0 ? "OK – כל הבדיקות עברו" : $"{fails} כשלים");
        return fails == 0 ? 0 : 1;
    }
}
