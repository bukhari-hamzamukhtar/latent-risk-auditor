"""
make_report.py  -  the Latent Risk Report (BO-5): one page per site, for a traffic engineer.

    python -E -P src/make_report.py                      # every dataset and site with margins
    python -E -P src/make_report.py --dataset FLUID --top 40 --cases 5

Writes results/report_<dataset>_<site>.html with the drawings in results/cases/. The page
gives the headline numbers, the most critical near misses drawn from above, the ranked list
with the change that would have caused each collision, and the assumptions behind every
number. Pairs too close to call, pairs whose boxes overlap in the recording and pairs where
a track runs backwards are counted but kept out of the ranking (see analyze_margins.py).
"""

import argparse
import html
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import analyze_margins as am   # noqa: E402
import margin                  # noqa: E402
import plot_case               # noqa: E402

ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "results")
MAROON = "#7a1f2b"

CSS = """
body{font-family:Arial,Helvetica,sans-serif;margin:0;background:#fcfcfb;color:#1b1b1b}
.wrap{max-width:1040px;margin:0 auto;padding:28px 20px 60px}
h1{color:%s;font-size:26px;margin:0 0 4px}
h2{color:%s;font-size:18px;margin:34px 0 10px}
.sub{color:#52514e;margin:0 0 22px}
.lead{font-size:19px;line-height:1.45;margin:0 0 20px}
.lead b{color:%s}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px}
.tile{background:#fff;border:1px solid #e4e3df;border-radius:8px;padding:14px}
.tile b{display:block;font-size:26px;color:%s}
.tile span{color:#52514e;font-size:13px}
.note{background:#f6f1ee;border-radius:8px;padding:14px 16px;font-size:14px;line-height:1.5}
.case{background:#fff;border:1px solid #e4e3df;border-radius:8px;padding:12px;margin:14px 0}
.case img{width:100%%;height:auto;display:block}
.case img.map{width:auto;max-width:100%%;max-height:760px;margin:0 auto}
.case p{margin:8px 2px 2px;font-size:14px;line-height:1.45}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%%;min-width:640px;font-size:13px;background:#fff}
th,td{border-bottom:1px solid #ecebe7;padding:6px 7px;text-align:left;vertical-align:top}
th{background:%s;color:#fff;font-weight:600}
td.n{text-align:right;font-variant-numeric:tabular-nums}
.tag{display:inline-block;padding:1px 7px;border-radius:9px;font-size:12px}
.ttc{background:#dde9f8;color:#173f73}
.pet{background:#fde3d6;color:#7a2d0b}
.neither{background:#d5f2e7;color:#0b5a3e}
""" % (MAROON, MAROON, MAROON, MAROON, MAROON)


TAG_LONG = {"TTC": "<span class='tag ttc'>TTC flags this</span>",
            "PET": "<span class='tag pet'>only PET flags this</span>",
            "neither": "<span class='tag neither'>neither TTC nor PET flags this</span>",
            "unknown": "<span class='tag pet'>TTC does not flag this; PET not computed</span>"}
TAG_SHORT = {"TTC": "<span class='tag ttc'>TTC</span>", "PET": "<span class='tag pet'>PET only</span>",
             "neither": "<span class='tag neither'>neither</span>", "unknown": "<span class='tag pet'>not TTC</span>"}


def change_text(r):
    """The smallest change that causes contact, in words."""
    parts = []
    if np.isfinite(r["shift_s"]):
        who, way = r["shift_who"].split(" ")
        parts.append((r["shift_s"], "#%s arriving %.2f s %s" % (who, r["shift_s"], way)))
    if np.isfinite(r["brake_s"]):
        parts.append((r["brake_s"], "#%s braking %.2f s later" % (r["brake_who"], r["brake_s"])))
    best = min(parts) if parts else None
    txt = best[1] if best else ""
    if np.isfinite(r["speed_kmh"]):
        who, way = r["speed_who"].split(" ")
        sp = ("#%s %.1f km/h %s" % (who, r["speed_kmh"], way) if r["speed_kmh"] >= 0.05
              else "#%s under 0.1 km/h %s" % (who, way))
        txt = sp if not txt else txt + "; or " + sp
    return txt


def scene_section(ds, site):
    """Where and when this site came closest to crashes, from scene_audit.py's sweep of what-ifs."""
    import json
    p = os.path.join(OUT, "scene", "summary_%s_%s.json" % (ds, site))
    if not os.path.exists(p):
        return []
    s = json.load(open(p, encoding="utf-8"))
    if "near_misses" not in s:                    # a summary from an older version of scene_audit.py
        return []
    sw = s["sweep"]
    o = ["<h2>Where and when it nearly happened</h2>",
         "<p class='sub'>Every close encounter was replayed under up to %d what-ifs: the pair's timing shifted by 0.1 "
         "to 1 s either way (%d), each road user going 1 to 10 km/h faster or slower (%d)%s, and each road user that "
         "braked braking 0.1 to 1 s later (up to %d). Each what-if that ends in contact counts, weighted by how ordinary "
         "the change is (small changes weigh more). The <b>risk score</b> adds those weights up. It ranks places and "
         "moments against each other; it is not a number of crashes.</p>"
         % (len(sw["timing_s"]) + 2 * len(sw["speed_kmh"]) + 2 * len(sw.get("steer_m", [])) + 2 * len(sw["braking_s"]),
            len(sw["timing_s"]), 2 * len(sw["speed_kmh"]),
            (", drifting 0.1 to 1 m to either side as far as its turning limit allows (%d)" % (2 * len(sw["steer_m"])))
            if sw.get("steer_m") else "", 2 * len(sw["braking_s"])),
         "<div class='tiles'>"]
    for big, small in (("{:,}".format(s["encounters_with_a_crash_world"]), "encounters where at least one what-if collides"),
                       ("{:,}".format(s["crash_whatifs"]), "what-ifs that end in a crash"),
                       ("{:,}".format(round(s["risk_score_per_hour"] or 0)), "risk score per hour")):
        o.append("<div class='tile'><b>%s</b><span>%s</span></div>" % (big, small))
    o.append("</div>")
    figs = s.get("figures", {})
    if figs.get("where"):
        o.append("<div class='case'><img class='map' src='%s' alt='map of where what-ifs end in crashes'><p>Where: each %g m square "
                 "is coloured by the risk score of the crashes the what-ifs produce there, over all the traffic of the "
                 "recording drawn in grey.</p></div>" % (html.escape(figs["where"]), sw["cell_m"]))
    o.append("<div class='scroll'><table><tr><th>#</th><th>hot spot (%g m square, metres)</th><th>recording</th>"
             "<th>crash what-ifs</th><th>risk score</th></tr>" % sw["cell_m"])
    for i, c in enumerate(s["top_cells"][:10], 1):
        o.append("<tr><td class='n'>%d</td><td>x %.1f to %.1f, y %.1f to %.1f</td><td>%s</td><td class='n'>%d</td>"
                 "<td class='n'>%.1f</td></tr>" % (i, c["x0"], c["x0"] + sw["cell_m"], c["y0"], c["y0"] + sw["cell_m"],
                                                   html.escape(c["file"]), c["crash_worlds"], c["score"]))
    o.append("</table></div>")
    if figs.get("when"):
        o.append("<div class='case'><img src='%s' alt='risk over time'><p>When: the risk score in every 2-second "
                 "window of the recording.</p></div>" % html.escape(figs["when"]))
    o.append("<div class='scroll'><table><tr><th>#</th><th>moment</th><th>road users involved</th>"
             "<th>crash what-ifs</th><th>risk score</th></tr>")
    for i, m in enumerate(s["top_moments"][:10], 1):
        o.append("<tr><td class='n'>%d</td><td>%s, %d:%02d to %d:%02d</td><td>%s</td><td class='n'>%d</td><td class='n'>%.1f</td></tr>"
                 % (i, html.escape(m["recording"]), m["t0"] // 60, m["t0"] % 60, (m["t0"] + 2) // 60, (m["t0"] + 2) % 60,
                    html.escape(m["who"].replace("_", " ")), m["crash_worlds"], m["score"]))
    o.append("</table></div>")
    o.append("<h2>Which change produces the crashes, and between whom</h2><div class='scroll'><table>"
             "<tr><th>change</th><th>crash what-ifs</th><th>risk score</th></tr>")
    for k, v in s["by_change"].items():
        o.append("<tr><td>%s</td><td class='n'>%d</td><td class='n'>%.1f</td></tr>" % (html.escape(k), v["crash_whatifs"], v["risk_score"]))
    o.append("</table></div><div class='scroll'><table style='margin-top:10px'><tr><th>road users</th><th>risk score</th></tr>")
    for k, v in s["by_road_users"]:
        if v > 0:
            o.append("<tr><td>%s</td><td class='n'>%.1f</td></tr>" % (html.escape(k), v))
    o.append("</table></div>")
    return o


def hours_of(files):
    """Hours of video in these track files, counting only frames actually recorded (Dhaka files have
    gaps). Cached in results/hours.json, keyed by file and modification time."""
    import glob, json
    cp = os.path.join(OUT, "hours.json")
    cache = json.load(open(cp, encoding="utf-8")) if os.path.exists(cp) else {}
    total, changed = 0.0, False
    for f in files:
        found = glob.glob(os.path.join(ROOT, "data", "tracks", "*", f + ".npz"))
        if not found:
            continue
        key = "%s@%d" % (f, int(os.path.getmtime(found[0])))
        if key not in cache:
            z = np.load(found[0], allow_pickle=False)
            fps = float(json.loads(str(z["meta"]))["fps"])
            cache[key] = len(np.unique(z["row_frame"])) / fps / 3600.0
            changed = True
        total += cache[key]
    if changed:
        with open(cp, "w", encoding="utf-8") as fh:
            json.dump(cache, fh, indent=0, sort_keys=True)
    return total


def label(r, who):
    cls = r["a_cls"] if who == "a" else r["b_cls"]
    return "%s #%s" % (cls.replace("_", " "), r["a_id"] if who == "a" else r["b_id"])


def page(rows, ds, site, top, n_cases):
    near = sorted((r for r in rows if r["near"]), key=lambda r: (r["timing"], r["speed_kmh"]))
    res = [r for r in rows if r["resolvable"]]
    if not near:
        return None
    neither = [r for r in near if am.seen_by(r) == "neither"]
    two = [r for r in near if "motorcycle" in (r["a_cls"], r["b_cls"]) or "bicycle" in (r["a_cls"], r["b_cls"])]
    recs = sorted({r["recording"] for r in rows})
    out = []
    out.append("<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>")
    out.append("<title>Latent Risk Report %s %s</title><style>%s</style></head><body><div class='wrap'>" % (html.escape(ds), html.escape(site), CSS))
    out.append("<h1>Latent Risk Report: %s, site %s</h1>" % (html.escape(ds), html.escape(site)))
    out.append("<p class='sub'>%d recording%s. Every near miss below is a moment where one road user arriving "
               "a fraction of a second earlier or later, or braking a little later, would have made two road users "
               "collide. <a href='replay_%s_%s.html'>Watch the top ones replayed</a>, the real scene beside the "
               "changed one.</p>" % (len(recs), "" if len(recs) == 1 else "s", html.escape(ds), html.escape(site)))
    hrs = hours_of({r["file"] for r in rows})
    if hrs:
        out.append("<p class='lead'>In %.1f hours of video this site came within half a second of a collision "
                   "<b>%s times</b>, about %s an hour.</p>" % (hrs, "{:,}".format(len(near)), "{:,}".format(round(len(near) / hrs))))
    out.append("<div class='tiles'>")
    for big, small in (("{:,}".format(len(near)), "near misses"),
                       ("%d%%" % round(100 * len(neither) / len(near)), "of them flagged by neither TTC nor PET"),
                       ("%d%%" % round(100 * len(two) / len(near)), "involve a motorcycle, moped or bicycle"),
                       ("{:,}".format(len(res)), "close encounters examined")):
        out.append("<div class='tile'><b>%s</b><span>%s</span></div>" % (big, small))
    out.append("</div>")
    out += scene_section(ds, site)

    out.append("<h2>The most critical near misses</h2>")
    shown = 0
    for r in near:
        if shown >= n_cases:
            break
        try:
            img = plot_case.draw(r["file"], int(r["a_id"]), int(r["b_id"]), t_star=float(r["t_star"]))
        except ValueError as e:                   # a case that cannot be drawn is skipped, not hidden;
            print("  could not draw %s %s-%s: %s" % (r["file"], r["a_id"], r["b_id"], e))   # anything else
            continue                              # is a bug and stops the run (it once failed 11,678 times quietly)
        shown += 1
        rel = os.path.relpath(img, OUT).replace("\\", "/")
        ttc = "TTC never fell to 4 s" if not np.isfinite(r["min_ttc"]) else "Minimum TTC %.2f s" % r["min_ttc"]
        if r["pet_known"]:
            ttc += ", PET %s" % ("%.2f s" % r["pet"] if np.isfinite(r["pet"]) else "none (they never covered the same ground)")
        tag = TAG_LONG[am.seen_by(r)]
        out.append("<div class='case'><img src='%s' alt='%s'><p><b>%d. %s and %s</b>, recording %s at %.1f s. "
                   "A collision if: %s. Closest they came: %.2f m. %s. %s</p></div>"
                   % (rel, html.escape("near miss %s %s" % (r["a_id"], r["b_id"])), shown, html.escape(label(r, "a")),
                      html.escape(label(r, "b")), html.escape(r["recording"]), float(r["t_star"]), html.escape(change_text(r)),
                      r["rec_min_gap"], ttc, tag))

    out.append("<h2>Ranked list (top %d of %d)</h2><div class='scroll'><table><tr><th>#</th><th>recording, time</th><th>road users</th>"
               "<th>smallest change that causes a collision</th><th>closest (m)</th><th>min TTC (s)</th><th>PET (s)</th><th>flagged by</th></tr>"
               % (min(top, len(near)), len(near)))
    for i, r in enumerate(near[:top], 1):
        out.append("<tr><td class='n'>%d</td><td>%s, %.1f s</td><td>%s<br>%s</td><td>%s</td><td class='n'>%s</td><td class='n'>%s</td><td class='n'>%s</td><td>%s</td></tr>"
                   % (i, html.escape(r["recording"]), float(r["t_star"]), html.escape(label(r, "a")), html.escape(label(r, "b")),
                      html.escape(change_text(r)), am.fmt(r["rec_min_gap"]), am.fmt(r["min_ttc"]), am.fmt(r["pet"]),
                      TAG_SHORT[am.seen_by(r)]))
    out.append("</table></div>")

    nt = sum(r["touching"] for r in rows)
    nr = sum(r["reverses"] for r in rows)
    nf = sum(r["fragment"] for r in rows)
    nc = sum(r["close_call"] for r in rows)
    nl = am.left_out({r["file"] for r in rows})
    sizes = ({"FLUID": "each road user's median detected size",
              "inD": "each road user's measured size (the class's nominal size where inD gives none)",
              "India": "each vehicle's size from the data provider where given (Delhi roads 2 and 3, Noida), "
                       "the class's nominal size otherwise (Delhi roads 4 and 5)",
              "Songdo": "each vehicle's measured size"}.get(ds)
             or "nominal sizes per class, because %s does not measure them" % ds)
    out.append("<h2>How to read this</h2><div class='note'>"
               "<p><b>Risk margin.</b> For each close encounter, one road user is replayed with one change while the "
               "other does exactly what it did, and the change is shrunk until the two footprints stop touching. "
               "A <b>timing</b> change: it %s. A <b>braking</b> change: it %s. A <b>speed</b> change: it %s.</p>"
               "<p><b>Near miss</b> here means arriving at most %.1f s earlier or later, or braking at most %.1f s later. "
               "The speed change that would also cause contact is shown for each case, but it does not make a near miss "
               "on its own: it is held for several seconds, so even a few km/h adds up to metres. On FLUID, a change of "
               "at most 5 km/h had by the moment of contact the same effect as arriving about 1 s early, twice the "
               "line used for timing.</p>"
               "<p><b>Flagged by</b> says which standard measure would have caught the same encounter. <b>TTC</b>: its "
               "time-to-collision fell to %.0f s or less, the line the FLUID dataset's own conflict labels use. <b>PET</b>: "
               "the post-encroachment time, how long after one road user left a spot the other reached it, was %.0f s or "
               "less. <b>Neither</b>: no standard measure would have listed it. On crossings the timing margin and PET "
               "agree closely, as they should. Most near misses that only PET flags are road users following or passing "
               "close alongside at almost the same speed, which TTC cannot see because nothing is closing.</p>"
               "<p><b>Set aside, not ranked:</b> %d pairs whose boxes overlap somewhere in the recording (mostly two boxes "
               "on one road user, boxes drawn a little too big, or in dense traffic positions that are a little off), "
               "%d pairs where one road user's track suddenly runs backwards (the tracked point jumped, so that motion "
               "is not real), %d pairs where one road user was tracked for under 2 s (a fragment of a lost track), and "
               "%d pairs that came within %.1f m, closer than the boxes can resolve.%s</p>"
               "<p><b>Assumptions.</b> The changed road user keeps its recorded path; the other does not react to the "
               "change; footprints are rectangles of %s; motion is Kalman-smoothed. "
               "No faces or number plates are used anywhere: the system works on tracks only, and it reports places "
               "and situations, never a verdict on a person.</p></div>"
               % (margin.ASSUME["shift"], margin.ASSUME["brake"], margin.ASSUME["speed"], am.NEAR["shift_s"],
                  am.NEAR["brake_s"], am.TTC_LINE, am.PET_LINE, nt, nr, nf, nc, am.resolve_line(ds),
                  (" A further %d pairs whose boxes overlap in the first scan were left out before the search." % nl) if nl else "",
                  sizes))
    out.append("<p class='sub' style='margin-top:26px'>Generated by the Latent Risk Auditor (GIKI SDP, PID 52) from "
               "%s. Recordings: %s.</p>" % (html.escape(ds), html.escape(", ".join(recs))))
    out.append("</div></body></html>")
    path = os.path.join(OUT, "report_%s_%s.html" % (ds, site))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out))
    return path


CITY = {"FLUID": "Xuancheng", "pNEUMA": "Athens", "DhaTraX": "Dhaka", "inD": "Aachen", "India": "Delhi", "Songdo": "Songdo", "OWN": "own footage"}
SENSOR = {"FLUID": "drone", "pNEUMA": "drone", "DhaTraX": "pole CCTV", "inD": "drone", "India": "drone", "Songdo": "drone", "OWN": "own camera"}


def index_page(rows):
    """results/index.html: every site ranked by near misses per hour, with links to its report and replay."""
    import json
    sites = []
    for ds in sorted({r["dataset"] for r in rows}):
        for site in sorted({r["site"] for r in rows if r["dataset"] == ds}):
            sr = [r for r in rows if r["dataset"] == ds and r["site"] == site]
            near = [r for r in sr if r["near"]]
            if not near:
                continue
            p = os.path.join(OUT, "scene", "summary_%s_%s.json" % (ds, site))
            s = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
            cand = repl = 0
            for f in {r["file"] for r in sr}:
                mp = os.path.join(OUT, "margins", f + ".meta.json")
                if os.path.exists(mp):
                    m = json.load(open(mp, encoding="utf-8"))
                    cand += m["candidates"]; repl += m["replayed"]
                else:
                    n = sum(r["file"] == f for r in sr); cand += n; repl += n
            hrs = hours_of({r["file"] for r in sr})
            sites.append({"ds": ds, "site": site, "hrs": hrs, "near": len(near), "recs": len({r["recording"] for r in sr}),
                          "neither": sum(am.seen_by(r) == "neither" for r in near),
                          "per_hour": len(near) / hrs if hrs else None, "risk": s.get("risk_score_per_hour"),
                          "cell": (s.get("top_cells") or [None])[0], "cell_m": s.get("sweep", {}).get("cell_m"),
                          "share": repl / cand if cand else 1.0})
    if not sites:
        return None
    sites.sort(key=lambda d: -(d["per_hour"] or 0))
    hrs_all = sum(d["hrs"] or 0 for d in sites)
    out = ["<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>",
           "<title>Latent Risk Audit, all sites</title><style>%s</style></head><body><div class='wrap'>" % CSS,
           "<h1>Latent Risk Audit: all sites</h1>",
           "<p class='lead'>%d sites, %.1f hours of video, <b>%s near misses</b>: moments where one road user arriving at "
           "most half a second earlier or later, or braking at most half a second later, would have caused a collision.</p>"
           % (len(sites), hrs_all, "{:,}".format(sum(d["near"] for d in sites))),
           "<div class='scroll'><table><tr><th>#</th><th>site</th><th>sensor</th><th>hours</th><th>near misses</th>"
           "<th>per hour</th><th>flagged by neither TTC nor PET</th><th>risk score per hour</th><th>riskiest square</th>"
           "<th>encounters replayed</th><th>pages</th></tr>"]
    for i, d in enumerate(sites, 1):
        c = d["cell"]
        sq = ("x %.0f to %.0f m, y %.0f to %.0f m<br><span class='sub'>%s</span>"
              % (c["x0"], c["x0"] + d["cell_m"], c["y0"], c["y0"] + d["cell_m"], html.escape(c["file"])) if c else "")
        links = ["<a href='report_%s_%s.html'>report</a>" % (d["ds"], d["site"])]
        if os.path.exists(os.path.join(OUT, "replay_%s_%s.html" % (d["ds"], d["site"]))):
            links.append("<a href='replay_%s_%s.html'>replay</a>" % (d["ds"], d["site"]))
        out.append("<tr><td class='n'>%d</td><td><b>%s %s</b><br><span class='sub'>%s, %d recording%s</span></td><td>%s</td>"
                   "<td class='n'>%s</td><td class='n'>%s</td><td class='n'>%s</td><td class='n'>%d%%</td><td class='n'>%s</td>"
                   "<td>%s</td><td class='n'>%d%%</td><td>%s</td></tr>"
                   % (i, html.escape(CITY.get(d["ds"], d["ds"])), html.escape(d["site"]), html.escape(d["ds"]), d["recs"],
                      "" if d["recs"] == 1 else "s", SENSOR.get(d["ds"], ""), "%.1f" % d["hrs"] if d["hrs"] else "",
                      "{:,}".format(d["near"]), "{:,}".format(round(d["per_hour"])) if d["per_hour"] else "",
                      round(100 * d["neither"] / d["near"]), "{:,}".format(round(d["risk"])) if d["risk"] else "",
                      sq, round(100 * d["share"]), " &middot; ".join(links)))
    out.append("</table></div>")
    out.append("<h2>How to read this</h2><div class='note'>"
               "<p><b>Per hour</b> ranks the sites. The <b>risk score</b> adds up every what-if that ends in a crash, "
               "weighted by how small the change was; it ranks places and moments, it is not a number of crashes. The "
               "<b>riskiest square</b> is the piece of ground where those crashes cluster most; each report draws the whole map.</p>"
               "<p><b>Encounters replayed.</b> On dense recordings only the 4,000 most critical encounters per recording are "
               "replayed, so where this is under 100% the counts are lower bounds.</p>"
               "<p><b>Drone and pole-camera sites are not directly comparable.</b> A pole camera resolves less (0.5 m against "
               "0.2 m) and gives no sizes, so more of its encounters are set aside as unmeasurable. Compare sites filmed the "
               "same way.</p></div>")
    out.append("</div></body></html>")
    path = os.path.join(OUT, "index.html")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out))
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default=None)
    ap.add_argument("--top", type=int, default=40)
    ap.add_argument("--cases", type=int, default=5)
    args = ap.parse_args()
    rows = am.load(args.dataset)
    if not rows:
        sys.exit("run src/run_margins.py first")
    for ds in sorted({r["dataset"] for r in rows}):
        for site in sorted({r["site"] for r in rows if r["dataset"] == ds}):
            p = page([r for r in rows if r["dataset"] == ds and r["site"] == site], ds, site, args.top, args.cases)
            if p:
                print(p)
    print(index_page(rows if args.dataset is None else am.load(None)))


if __name__ == "__main__":
    main()
