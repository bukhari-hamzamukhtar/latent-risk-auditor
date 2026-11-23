"""
action_sheet.py  -  one page per site, in plain words, for the people who can change the road.

For each site it picks the three biggest problems (near misses grouped by how the two road users
met and who they were), says where and when they happen, how sure the audit is, what to check on
site, and which proven measures engineers usually look at for that kind of conflict (names from
the U.S. Federal Highway Administration's Proven Safety Countermeasures list). Where police
crash records for the place are loaded (crash_overlay.py), they are shown beside the near misses.

It suggests what to LOOK AT. It does not decide what to build: a near miss shows where and how
road users nearly collide, an engineer on site decides why and what fits the place.

    python -E -P src/action_sheet.py    # after webapp/build.py -> results/actions.json, results/action_<site>.html
"""
import collections, html, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
ROOT = os.path.dirname(HERE)
WEB = os.path.join(ROOT, "results", "webapp")
OUT = os.path.join(ROOT, "results")

WORD = {"car": "cars", "bus": "buses", "truck": "trucks", "motorcycle": "motorcycles", "bicycle": "cyclists",
        "three_wheeler": "three-wheelers", "pedestrian": "people on foot", "other": "other vehicles"}
ONE = {"car": "car", "bus": "bus", "truck": "truck", "motorcycle": "motorcycle", "bicycle": "cyclist",
       "three_wheeler": "three-wheeler", "pedestrian": "person on foot", "other": "vehicle"}
HOW = {"angle": "crossing or turning across each other", "rear end": "nearly running into each other from behind",
       "head on": "meeting head on, often on a turn across oncoming traffic", "sideswipe": "scraping side by side"}
VRU = ("pedestrian", "bicycle")

# What to check on site and the measures engineers usually look at, by kind of conflict. Measure
# names are from FHWA's Proven Safety Countermeasures; the notes in brackets are ours.
CHECK = {
    "pedestrian": ("Where do people cross, and can drivers see them in time? Look at sight lines, parked vehicles, "
                   "crossing markings and how long people wait before they give up and cross anyway.",
                   ["Leading Pedestrian Interval (at signals: people start crossing a few seconds before cars move)",
                    "Crosswalk Visibility Enhancements", "Medians and Pedestrian Crossing Islands",
                    "Pedestrian Hybrid Beacons or Rectangular Rapid Flashing Beacons (crossings without signals)",
                    "Walkways (if people walk in the road)", "Lighting"]),
    "bicycle": ("How do turning vehicles and cyclists meet? Look at where cyclists ride, whether turning drivers can see "
                "them, and whether cyclists have their own space through the junction.",
                ["Bicycle Lanes (separated where space allows)", "Road Diets (Roadway Reconfigurations)",
                 "Crosswalk Visibility Enhancements (where cyclists cross)", "Lighting"]),
    "angle": ("Who has right of way here, and can each side see the other in time? Look at sight lines, signal "
              "phases for turning traffic, and gaps that tempt drivers to squeeze through.",
              ["Roundabouts", "Reduced Left-Turn Conflict Intersections",
               "Yellow Change Intervals (at signals)",
               "Systemic Application of Multiple Low-Cost Countermeasures at Stop-Controlled Intersections"]),
    "rear end": ("Why do vehicles stop suddenly here? Look at speeds, queues backing up, vehicles stopping to turn or "
                 "to pick up passengers in a moving lane, and signal timing.",
                 ["Appropriate Speed Limits for All Road Users", "Yellow Change Intervals (at signals)",
                  "Corridor Access Management (fewer driveways and stops in the moving lane)",
                  "Backplates with Retroreflective Borders (signals easier to see)"]),
    "head on": ("Why do vehicles end up facing each other? Look at turns across oncoming traffic, overtaking, U-turns "
                "and vehicles drifting over the centre of the road.",
                ["Medians and Pedestrian Crossing Islands (also separate the two directions)", "Roundabouts",
                 "Reduced Left-Turn Conflict Intersections", "Corridor Access Management"]),
    "sideswipe": ("Where do vehicles squeeze side by side? Look at lane markings, lane widths, merging points, and "
                  "two-wheelers weaving through.",
                  ["Road Diets (Roadway Reconfigurations)", "Corridor Access Management",
                   "Clearer lane markings and channelisation (a standard measure, not on the FHWA list)"]),
}
SURE = {"FLUID": "The audit's timings match the conflicts FLUID's own team labelled at this city (time to collision "
                 "within 0.5 s for 93% of their 855 labels).",
        "inD": "The audit's timings match the conflicts labelled by FLUID's team on this dataset (within 0.2 s for 98% of 165).",
        "Songdo": "Positions match the conflicts labelled on this dataset to 3 cm (median), where the source clock is sound.",
        "pNEUMA": "Drone tracks; no outside labels exist for this place to check against.",
        "DhaTraX": "Pole CCTV tracks; about half of the close encounters cannot be measured and are set aside. "
                   "No outside labels exist for this place.",
        "India": "Drone tracks; no outside labels exist for this place to check against.",
        "OWN": "Your own camera. Its position error has not been measured yet: mark check points on the ground first."}


def plural(n, word):
    return "%d %s" % (n, word if n == 1 else word + ("es" if word.endswith("s") else "s"))


def pair_key(e):
    a, b = sorted((e["ac"], e["bc"]))
    return a, b


def title_of(kind, a, b):
    who = ("%s and %s" % (WORD[a], WORD[b])) if a != b else WORD[a]
    return "%s %s" % (who[0].upper() + who[1:], HOW.get(kind, kind))


def impact(e):
    """How hard the would-be collision would hit: the closing speed (km/h; the events carry speeds in
    km/h) for its kind, at least 3.6 km/h, doubled when a person on foot or a cyclist is involved (no
    protection). Used only to rank."""
    va, vb = abs(e.get("va") or 0.0), abs(e.get("vb") or 0.0)
    kind = e.get("type") or "angle"
    v = va + vb if kind == "head on" else (va * va + vb * vb) ** 0.5 if kind == "angle" else abs(va - vb)
    return max(v, 3.6) * (2.0 if (e["ac"] in VRU or e["bc"] in VRU) else 1.0)


def advice_for(kind, a, b):
    if "pedestrian" in (a, b):
        return CHECK["pedestrian"]
    if "bicycle" in (a, b):
        return CHECK["bicycle"]
    return CHECK.get(kind, CHECK["angle"])


def hour_of(e, rec_start):
    st = rec_start.get(e["file"])
    if not st:
        return None
    h0, m0 = int(st[11:13]), int(st[14:16])
    return int((h0 * 3600 + m0 * 60 + e["t"]) // 3600) % 24


def site_actions(site, events, crashes=None):
    rec_start = {r["file"]: r["start"] for r in site["recordings"] if r.get("start_has_time") and r.get("start")}
    hours = site["hours"] or 0.0
    near = [e for e in events if not (e["ac"] == "pedestrian" and e["bc"] == "pedestrian")]
    groups = collections.defaultdict(list)
    for e in near:
        groups[(e.get("type") or "angle",) + pair_key(e)].append(e)
    # ranked by how many and how hard: the sum of each near miss's impact (closing speed, people on
    # foot and cyclists doubled), so a few fast crossings can outrank many slow queue bumps
    ranked = sorted(groups.items(), key=lambda kv: -sum(impact(x) for x in kv[1]))
    problems = []
    for (kind, a, b), ev in ranked[:3]:
        cell = collections.Counter((int(e["x"] // 10), int(e["y"] // 10)) for e in ev).most_common(1)[0]
        inside = [e for e in ev if (int(e["x"] // 10), int(e["y"] // 10)) == cell[0]]
        hrs = collections.Counter(h for h in (hour_of(e, rec_start) for e in ev) if h is not None)
        check, options = advice_for(kind, a, b)
        problems.append({
            "title": title_of(kind, a, b), "kind": kind, "pair": [a, b], "n": len(ev),
            "share_pct": round(100.0 * len(ev) / max(len(near), 1), 1),
            "closing_kmh": round(sorted(impact(x) / (2.0 if (x["ac"] in VRU or x["bc"] in VRU) else 1.0) for x in ev)[len(ev) // 2], 0),
            "per_hour": round(len(ev) / hours, 1) if hours else None,
            "closest": sum(e["sev"] == 3 for e in ev),
            "missed_by_ttc_pet_pct": round(100.0 * sum(e.get("seen") == "neither" for e in ev) / len(ev), 0),
            "vru": a in VRU or b in VRU,
            "hot_spot": {"x": round(sum(e["x"] for e in inside) / len(inside), 1), "y": round(sum(e["y"] for e in inside) / len(inside), 1),
                         "share_pct": round(100.0 * len(inside) / len(ev), 0), "radius_m": 8.0},
            "peak_hour": (lambda h: {"hour": h[0], "n": h[1]})(hrs.most_common(1)[0]) if hrs else None,
            "check": check, "options": options})
    sure = [SURE.get(site["ds"], ""),
            "%d%% of the close encounters could be measured; the rest were set aside (tracks too short, reversing or "
            "boxes already overlapping)." % round(100.0 * site["examined"] / max(site["encounters"], 1)) if site.get("encounters") else "",
            "No person has checked these cases by eye yet (the team's hand review is pending)."]
    out = {"key": site["key"], "name": site["name"], "city": site["city"], "country": site["country"], "sensor": site["sensor"],
           "hours": round(hours, 2), "near": len(near),
           "sentence": "In %.1f hours of video, road users here came within half a second of colliding %s times, about %s an hour."
                       % (hours, "{:,}".format(len(near)), "{:,}".format(round(len(near) / hours)) if hours else "?"),
           "problems": problems, "how_sure": [s for s in sure if s],
           "not_this": ["These are near misses, not a forecast of crashes: how many crashes a place will have cannot be "
                        "read off them.",
                        "Counts depend on the half-second line; compare places measured the same way, not raw numbers "
                        "across cameras.",
                        "The measures listed are what engineers usually look at for that kind of conflict. Check the place "
                        "in person before choosing one."]}
    if crashes:
        out["crashes"] = crashes
    return out


def crash_block(site):
    """Police crash records for this place, if crash_overlay.py has matched any."""
    p = os.path.join(OUT, "crashes", "summary.json")
    if site["ds"] != "inD" or not os.path.exists(p):
        return None
    s = json.load(open(p, encoding="utf-8")).get(site["site"])
    if not s or not s.get("crashes_on_ground"):
        return None
    n = s["crashes_on_ground"]
    kinds = {k: v["crashes_pct"] for k, v in s["kinds"].items() if v["crashes_pct"]}
    return {"n": n, "years": s["crash_years_available"], "severity": s["severity"],
            "top_quarter": s["top_quarter_near_misses"], "top_quarter_traffic": s["top_quarter_traffic"],
            "mean_rank_near": s["mean_rank_near_misses"], "mean_rank_traffic": s["mean_rank_traffic"],
            "kinds_pct": kinds, "with_bicycle_pct": s["with_bicycle"]["crashes_pct"], "near_with_bicycle_pct": s["with_bicycle"]["near_misses_pct"],
            "with_pedestrian_pct": s["with_pedestrian"]["crashes_pct"], "near_with_pedestrian_pct": s["with_pedestrian"]["near_misses_pct"],
            "map": "crashes/inD_%s.png" % site["site"],
            "source": "Unfallatlas, statistical offices of the Federation and the Laender, Datenlizenz Deutschland Namensnennung 2.0",
            "sentence": "Police recorded %d injury crashes on this ground in %s. %d of them happened in the quarter of the "
                        "junction with the most near misses (by chance alone about %d would)." % (n, s["crash_years_available"],
                                                                                              s["top_quarter_near_misses"], round(n / 4))}


CSS = """body{font:15px/1.5 'Segoe UI',system-ui,sans-serif;color:#1d232b;margin:0;background:#f5f6f8}
.wrap{max-width:820px;margin:0 auto;padding:28px 22px;background:#fff}h1{font-size:23px;margin:0 0 4px}
.sub{color:#5b6573;margin:0 0 16px}.lead{font-size:17px;background:#fdf3f3;border-left:4px solid #7a1f2b;padding:10px 14px}
.p{border:1px solid #d9dde3;border-radius:8px;padding:12px 16px;margin:12px 0}.p h3{margin:0 0 6px;font-size:16px}
.n{color:#7a1f2b;font-weight:600}ul{margin:6px 0 0 18px;padding:0}li{margin:2px 0}.small{font-size:13px;color:#5b6573}
img{max-width:100%;border:1px solid #d9dde3;border-radius:6px}@media print{body{background:#fff}.wrap{padding:0}}"""


def page(a):
    o = ["<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>",
         "<title>Action sheet: %s</title><style>%s</style></head><body><div class='wrap'>" % (html.escape(a["name"]), CSS),
         "<h1>%s: what to look at first</h1>" % html.escape(a["name"]),
         "<p class='sub'>%s, %s. %s, %.1f hours of video. Latent Risk Auditor.</p>" % (
             html.escape(a["city"]), html.escape(a["country"]), html.escape(a["sensor"]), a["hours"]),
         "<p class='lead'>%s</p>" % html.escape(a["sentence"]), "<h2>The three biggest problems</h2>",
         "<p class='small'>Ranked by how many near misses and how hard the would-be collisions would hit (closing speed; "
         "people on foot and cyclists count double, they have no protection).</p>"]
    for i, p in enumerate(a["problems"], 1):
        when = (" Most of them around %02d:00." % p["peak_hour"]["hour"]) if p.get("peak_hour") else ""
        o.append("<div class='p'><h3>%d. %s</h3><p><span class='n'>%s</span> (%s%% of all near misses here%s); %d of them came "
                 "within a tenth of a second; typical closing speed %d km/h. %s%% were missed by both standard measures (TTC and PET).%s %s%% happen in one "
                 "spot (the ring on the app's map).</p><p><b>Check on site:</b> %s</p><p><b>Measures engineers usually look at:</b></p><ul>%s</ul></div>"
                 % (i, html.escape(p["title"]), plural(p["n"], "near miss"), p["share_pct"],
                    (", %s an hour" % p["per_hour"]) if p["per_hour"] is not None else "", p["closest"], p["closing_kmh"],
                    int(p["missed_by_ttc_pet_pct"]), when, int(p["hot_spot"]["share_pct"]), html.escape(p["check"]),
                    "".join("<li>%s</li>" % html.escape(x) for x in p["options"])))
    c = a.get("crashes")
    if c:
        o.append("<h2>Crashes the police recorded here</h2><p>%s Kinds: %s. With a cyclist: %s%% of crashes, %s%% of near "
                 "misses. With a person on foot: %s%% of crashes, %s%% of near misses.</p><img src='%s' alt='crashes and near misses'>"
                 "<p class='small'>Source: %s.</p>"
                 % (html.escape(c["sentence"]), html.escape(", ".join("%s %s%%" % (k, v) for k, v in c["kinds_pct"].items())),
                    c["with_bicycle_pct"], c["near_with_bicycle_pct"], c["with_pedestrian_pct"], c["near_with_pedestrian_pct"],
                    html.escape(c["map"]), html.escape(c["source"])))
    o.append("<h2>How sure is this</h2><ul>%s</ul>" % "".join("<li>%s</li>" % html.escape(s) for s in a["how_sure"]))
    o.append("<h2>What this is not</h2><ul>%s</ul>" % "".join("<li>%s</li>" % html.escape(s) for s in a["not_this"]))
    o.append("<p class='small'>Measure names: U.S. Federal Highway Administration, Proven Safety Countermeasures.</p></div></body></html>")
    return "\n".join(o)


def possible_crashes():
    """Cases crash_flags.py picked out for a person to check, by site key."""
    import csv
    p = os.path.join(OUT, "possible_crashes.csv")
    out = collections.defaultdict(list)
    # crash_reverse.py: what would have kept each pair apart, and the likely cause
    rv = os.path.join(OUT, "crash_reverse.json")
    why = {}
    if os.path.exists(rv):
        for c in json.load(open(rv, encoding="utf-8")):
            why[(c["file"], str(c["a_id"]), str(c["b_id"]))] = c
    if os.path.exists(p):
        rows = list(csv.DictReader(open(p, encoding="utf-8")))
        new = [r for r in rows if (r["file"], r["a_id"], r["b_id"]) not in why]
        if new:                                    # a case flagged since the last run: work it out now (a few seconds)
            try:
                import crash_reverse
                for r in new:
                    c = crash_reverse.one_case(r["file"], int(r["a_id"]), int(r["b_id"]), float(r["time_s"]),
                                               r["dataset"], r["site"], r["a_cls"], r["b_cls"])
                    if c:
                        why[(r["file"], r["a_id"], r["b_id"])] = c
                with open(rv, "w", encoding="utf-8") as fh:
                    json.dump(list(why.values()), fh, indent=1)
            except Exception as e:                 # the sheet must never fail because of this extra
                print("crash_reverse skipped:", e)
        for r in rows:
            pic = "possible_crashes/%s_%s_%s_%s.png" % (r["dataset"], r["file"], r["a_id"], r["b_id"])
            c = why.get((r["file"], r["a_id"], r["b_id"]))
            out["%s__%s" % (r["dataset"], r["site"])].append({
                "file": r["file"], "t": float(r["time_s"]), "a": r["a_id"], "b": r["b_id"], "ac": r["a_cls"], "bc": r["b_cls"],
                "closing_kmh": float(r["closing_kmh"]), "picture": pic if os.path.exists(os.path.join(OUT, pic)) else None,
                "prevent": c["cause"] if c else None,
                "ways_out": [s["text"] for s in c["single"][:4]] if c else []})
    return out


def main():
    sites = json.load(open(os.path.join(WEB, "sites.json"), encoding="utf-8"))["sites"]
    flagged = possible_crashes()
    out = {}
    for s in sites:
        ev = json.load(open(os.path.join(WEB, "events", s["key"] + ".json"), encoding="utf-8"))
        if not ev:
            continue
        a = site_actions(s, ev, crash_block(s))
        if flagged.get(s["key"]):
            a["possible_crashes"] = flagged[s["key"]]
        out[s["key"]] = a
        with open(os.path.join(OUT, "action_%s.html" % s["key"]), "w", encoding="utf-8") as fh:
            fh.write(page(a))
        print("%-16s %s | %s" % (s["key"], " / ".join("%s (%d)" % (p["title"], p["n"]) for p in a["problems"]),
                                 "crash records %d" % a["crashes"]["n"] if a.get("crashes") else "no crash records"))
    with open(os.path.join(OUT, "actions.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print("->", os.path.join(OUT, "actions.json"))


if __name__ == "__main__":
    main()
