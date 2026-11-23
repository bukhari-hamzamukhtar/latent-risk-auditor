"""
make_numbers.py  -  every number the paper quotes, computed from the results, as LaTeX macros.

    python -E -P paper/make_numbers.py        # -> paper/numbers.tex

The paper never types a result by hand: it uses \\N{...} macros written here, so rerunning the
pipeline and this script updates the paper.
"""
import csv, json, os, re, sys
import numpy as np
from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "src"))
import analyze_margins as am  # noqa: E402

M = {}


def put(key, val):
    M[key] = val


def f(v):
    return "{:,}".format(int(v))


def pc(a, b):
    return "%d\\%%" % round(100.0 * a / b) if b else "--"


rows = am.load(None)
NAMES = {"FLUID": "Fluid", "pNEUMA": "Athens", "DhaTraX": "Dhaka", "inD": "Aachen"}
RHO, TTCN, NEI = {}, {}, {}  # per dataset, for ranges and maxima that must span all of them
for ds, key in NAMES.items():
    r = [x for x in rows if x["dataset"] == ds]
    res = [x for x in r if x["resolvable"]]
    near = [x for x in res if x["near"]]
    sb = {k: sum(am.seen_by(x) == k for x in near) for k in ("TTC", "PET", "neither")}
    braked = sum(am.seen_by(x) == "neither" and x["brake_s"] <= am.NEAR["brake_s"] for x in near)
    cr = [x for x in res if x["type"] in ("angle", "head on") and np.isfinite(x["pet"]) and x["pet"] > 0 and np.isfinite(x["shift_s"])]
    rho = stats.spearmanr([x["pet"] for x in cr], [x["shift_s"] for x in cr])[0] if len(cr) > 20 else float("nan")
    ratio = np.median([x["shift_s"] / x["pet"] for x in cr]) if cr else float("nan")
    fl = [x for x in res if x["min_ttc"] <= am.TTC_LINE]
    tf = np.array([x["timing"] for x in fl])
    found = 0
    for name in {x["file"] for x in r}:
        meta = os.path.join(ROOT, "results", "margins", name + ".meta.json")
        found += json.load(open(meta, encoding="utf-8"))["candidates"] if os.path.exists(meta) else sum(x["file"] == name for x in r)
    two = sum(("motorcycle" in (x["a_cls"], x["b_cls"])) or ("bicycle" in (x["a_cls"], x["b_cls"])) for x in near)
    three = sum("three_wheeler" in (x["a_cls"], x["b_cls"]) for x in near)
    put(key + "Rec", len({x["file"] for x in r}))
    put(key + "Found", f(found)); put(key + "Replayed", f(len(r)))
    put(key + "Overlap", f(sum(x["touching"] for x in r) + am.left_out({x["file"] for x in r})))
    put(key + "Reverse", f(sum(x["reverses"] for x in r))); put(key + "Fragment", f(sum(x["fragment"] for x in r)))
    put(key + "Close", f(sum(x["close_call"] for x in r))); put(key + "Resolvable", f(len(res)))
    put(key + "ResolvablePct", pc(len(res), len(r)))
    put(key + "Near", f(len(near)))
    put(key + "TTC", pc(sb["TTC"], len(near))); put(key + "PETonly", pc(sb["PET"], len(near)))
    put(key + "Neither", pc(sb["neither"], len(near))); put(key + "NeitherN", f(sb["neither"])); put(key + "Braked", f(braked))
    put(key + "Rho", "%.2f" % rho); put(key + "RhoN", f(len(cr))); put(key + "Ratio", "%.2f" % ratio)
    RHO[key] = rho
    NEI[key] = 100.0 * sb["neither"] / max(1, len(near))
    if len(fl):
        TTCN[key] = 100.0 * np.mean(tf <= 0.5)
    put(key + "TTCpairs", f(len(fl)))
    put(key + "TTCuntouch", "%d\\%%" % round(100 * np.mean(~np.isfinite(tf))) if len(fl) else "--")
    put(key + "TTCnear", "%d\\%%" % round(100 * np.mean(tf <= 0.5)) if len(fl) else "--")
    put(key + "Two", pc(two, len(near))); put(key + "Three", pc(three, len(near)))
    put(key + "SpeedOnly", f(sum(x["speed_only"] for x in r)))

put("RhoMin", "%.2f" % min(RHO.values())); put("RhoMax", "%.2f" % max(RHO.values()))
put("NeitherMaxOthers", "%d\\%%" % round(max(v for k, v in NEI.items() if k != "Aachen")))
put("TTCnearMin", "%d\\%%" % round(min(TTCN.values()))); put("TTCnearMax", "%d\\%%" % round(max(TTCN.values())))

# the scene audit (scene_audit.py): hours, near misses per hour, what-ifs, which change drives the risk
EWC, SH = {}, {}
for ds, key in NAMES.items():
    ss = [json.load(open(p, encoding="utf-8")) for p in sorted(__import__("glob").glob(os.path.join(ROOT, "results", "scene", "summary_%s_*.json" % ds)))]
    ss = [s for s in ss if "near_misses" in s]
    if not ss:
        continue
    hrs = sum(s["hours"] for s in ss)
    put(key + "Hours", "%.1f" % hrs); put(key + "Minutes", "%d" % round(60 * hrs))
    put(key + "NearPerHour", "%d" % round(sum(s["near_misses"] for s in ss) / hrs))
    put(key + "Whatifs", f(sum(s["crash_whatifs"] for s in ss)))
    put(key + "EncWithCrash", pc(sum(s["encounters_with_a_crash_world"] for s in ss), sum(s["encounters"] for s in ss)))
    tot = sum(s["risk_score"] for s in ss)
    for fam, short in (("arriving earlier or later", "Timing"), ("faster or slower", "Speed"), ("braking later", "Braking"),
                       ("drifting sideways", "Steering")):
        put(key + "Share" + short, pc(sum(s["by_change"].get(fam, {}).get("risk_score", 0.0) for s in ss), tot))
    top = max(ss, key=lambda s: s["risk_score_per_hour"] or 0)
    put(key + "TopSite", top["site"])
    EWC[key] = 100.0 * sum(s["encounters_with_a_crash_world"] for s in ss) / max(1, sum(s["encounters"] for s in ss))
    for fam, short in (("arriving earlier or later", "Timing"), ("faster or slower", "Speed"), ("braking later", "Braking"),
                       ("drifting sideways", "Steering")):
        SH.setdefault(short, []).append(100.0 * sum(s["by_change"].get(fam, {}).get("risk_score", 0.0) for s in ss) / tot)

if EWC:
    put("EncWithCrashMin", "%d\\%%" % round(min(EWC.values()))); put("EncWithCrashMax", "%d\\%%" % round(max(EWC.values())))
    for short, v in SH.items():
        put("Share%sMin" % short, "%d\\%%" % round(min(v))); put("Share%sMax" % short, "%d\\%%" % round(max(v)))

# pooled over every dataset: the share flagged by neither, and how many of those braked in time
allnear = [x for x in rows if x["resolvable"] and x["near"]]
nei = [x for x in allnear if am.seen_by(x) == "neither"]
put("AllNeither", pc(len(nei), len(allnear)))
put("AllBrakedShare", pc(sum(x["brake_s"] <= am.NEAR["brake_s"] for x in nei), len(nei)))
sf = os.path.join(ROOT, "results", "scene", "summary_FLUID_FI.json")
if os.path.exists(sf):
    put("FluidMapCell", "%g" % json.load(open(sf, encoding="utf-8"))["sweep"]["cell_m"])

# FLUID's own labels: how close the margin says they came
lab = am.labels()
lr = [x for x in rows if x["dataset"] == "FLUID" and am.key(x) in lab and x["resolvable"]]
t = np.array([x["timing"] for x in lr])
put("LabN", f(len(lr))); put("LabHalf", "%d\\%%" % round(100 * np.mean(t <= 0.5)))
put("LabOne", "%d\\%%" % round(100 * np.mean(t <= 1.0))); put("LabMedian", "%.2f" % np.median(t[np.isfinite(t)]))

# inD against the conflicts FLUID's authors labelled on it (compare_ind.py)
ci = os.path.join(ROOT, "results", "compare_ind.txt")
if os.path.exists(ci):
    t = open(ci, encoding="utf-8").read()
    g = lambda pat: re.search(pat, t, re.M)
    m = g(r"labelled inD conflicts: (\d+)")
    if m: put("AachenLabTotal", m.group(1))
    m = g(r"compared: (\d+) labels")
    if m: put("AachenLabN", m.group(1))
    m = g(r"(\d+) pairs: within 0\.2 s ([\d.]+)%, within 0\.5 s ([\d.]+)%, median gap ([\d.]+) s, Spearman ([\d.]+)")
    if m:
        put("AachenLabTTC", "%d\\%%" % round(float(m.group(2)))); put("AachenLabRho", "%.2f" % float(m.group(5)))
        put("AachenLabGap", "%.2f" % float(m.group(4)))
    m = g(r"same type: \d+ of \d+ \(([\d.]+)%\)")
    if m: put("AachenLabType", "%d\\%%" % round(float(m.group(1))))
    m = g(r"TTC only, overlaps allowed\s+ours\s+\d+\s+theirs\s+\d+\s+both\s+\d+\s+recall\s+([\d.]+)%")
    if m: put("AachenLabRecall", "%d\\%%" % round(float(m.group(1))))
    m = g(r"of the (\d+) that pass the data-quality gates, (\d+) \((\d+)%\) are near misses")
    if m: put("AachenLabGated", m.group(1)); put("AachenLabNear", m.group(3) + "\\%")
    m = g(r"\(ties count half\): ([\d.]+)")
    if m: put("AachenLabAUC", "%.2f" % float(m.group(1)))

# Aachen's near misses that neither TTC nor PET flags: who was moving how fast at the riskiest moment
import glob as _glob, run_margins as _rm, tracks as _tr
nei_ind = [x for x in rows if x["dataset"] == "inD" and x["near"] and am.seen_by(x) == "neither"]
if nei_ind:
    slow, fast, crawl, crawl_l2 = [], [], 0, 0
    for name in sorted({x["file"] for x in nei_ind}):
        rec = _tr.load(_glob.glob(os.path.join(ROOT, "data", "tracks", "*", name + ".npz"))[0])
        for x in (y for y in nei_ind if y["file"] == name):
            fr = int(round(float(x["t_star"]) / rec.dt))
            v = []
            for aid in (int(x["a_id"]), int(x["b_id"])):
                k = _rm.segment(rec, aid, fr)
                i = rec.at(k, min(max(fr, int(rec.agents["f0"][k])), int(rec.agents["f1"][k])))
                v.append(3.6 * float(np.hypot(rec.rows["vx"][i], rec.rows["vy"][i])))
            slow.append(min(v)); fast.append(max(v))
            if max(v) < 10:
                crawl += 1
                crawl_l2 += x["site"] == "loc2"
    put("AachenNeitherSlow", "%d" % round(np.median(slow))); put("AachenNeitherFast", "%d" % round(np.median(fast)))
    put("AachenNeitherCrawl", pc(crawl, len(nei_ind))); put("AachenNeitherCrawlFrank", pc(crawl_l2, crawl))

# probabilistic conflicts
pr = os.path.join(ROOT, "results", "prob_summary.txt")
if os.path.exists(pr):
    for line in open(pr, encoding="utf-8"):
        m = re.match(r"(\w+)\s+expected conflicts\s+([\d.]+)", line)
        if m and m.group(1) in NAMES:
            put(NAMES[m.group(1)] + "Expected", f(round(float(m.group(2)))))

# how far down the road a pole camera can be trusted (camera_range.py)
cr = os.path.join(ROOT, "results", "camera_range.json")
if os.path.exists(cr):
    cj = json.load(open(cr, encoding="utf-8"))
    near_c = np.sum([x["counts"] for x in cj["rows"] if x["to_m"] is not None and x["to_m"] <= 40], 0)
    far_c = np.sum([x["counts"] for x in cj["rows"] if x["to_m"] is None or x["to_m"] > 40], 0)
    put("DhakaSetAsideNear", pc(near_c[1], near_c[0])); put("DhakaSetAsideFar", pc(far_c[1], far_c[0]))
    put("DhakaResolvableNear", pc(near_c[3], near_c[0])); put("DhakaResolvableFar", pc(far_c[3], far_c[0]))

# extreme value theory (evt_risk.py): the documented negative result
ev = os.path.join(ROOT, "results", "evt_risk.txt")
if os.path.exists(ev):
    fits = [m.groups() for m in re.finditer(r"^(\S+ \S+)\s+(\d+)\s+([\d.]+)\s+(-?[\d.]+)\s+([\d.]+)\s+([\d.]+) \.\.\s+([\d.]+)",
                                            open(ev, encoding="utf-8").read(), re.M)]
    if fits:
        put("EvtSites", len(fits)); put("EvtMax", f(round(max(float(g[4]) for g in fits))))
        put("EvtZeroCI", sum(float(g[5]) == 0.0 for g in fits))

# a follower that reacts through the fitted IDM (react.py): the documented negative result
rs = os.path.join(ROOT, "results", "react_summary.txt")
if os.path.exists(rs):
    txt = open(rs, encoding="utf-8").read()
    for ds, key in NAMES.items():
        m = re.search(r"^%s\s+(\d+)\s+(\d+)\s+(\d+)%%\s+(\d+)%%\s+(\d+)%%\s+(\d+)%%\s*\n"
                      r"\s+IDM asked for more than a tyre gives in a median (\d+)%% / (\d+)%% / (\d+)%%.*\n"
                      r"\s+a 1.5 s reaction avoided contact where a 0.5 s one did not in (\d+) of (\d+)" % ds, txt, re.M)
        if m:
            put(key + "ReactN", f(int(m.group(2)))); put(key + "ReactHalf", m.group(3) + "\\%")
            put(key + "ReactOneHalf", m.group(5) + "\\%"); put(key + "ReactCapped", m.group(8) + "\\%")
            put(key + "ReactWrong", "%d\\%%" % round(100.0 * int(m.group(10)) / int(m.group(11))))

# hand review
rv = os.path.join(ROOT, "results", "review_sheet.csv")
if os.path.exists(rv):
    rr = list(csv.DictReader(open(rv, encoding="utf-8")))
    pre = [x.get("claude_prereview (from the drawing)", "") for x in rr]
    put("ReviewN", len(rr)); put("ReviewReal", sum(p.startswith("real") for p in pre))

# IDM
idm = open(os.path.join(ROOT, "results", "idm_fit.txt"), encoding="utf-8").read()
for city, ckey in (("DhaTraX", "Dhaka"), ("FLUID", "Fluid"), ("pNEUMA", "Athens")):
    for cls in ("motorcycle", "car"):
        m = re.search(r"^\s+%s\s+%s\s+(\d+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+) m /\s+([\d.]+) m" % (city, cls), idm, re.M)
        if m:
            k = ckey + ("Moto" if cls == "motorcycle" else "Car")
            put(k + "T", m.group(3)); put(k + "Err", m.group(7)); put(k + "NoReact", m.group(8)); put(k + "N", f(int(m.group(1))))

# police crash records at the four Aachen junctions (crash_overlay.py)
cp = os.path.join(ROOT, "results", "crashes", "summary.json")
if os.path.exists(cp):
    cs = json.load(open(cp, encoding="utf-8"))
    po = cs.get("pooled", {})
    if po:
        put("CrashN", po["crashes"]); put("CrashRankNear", "%.0f\\%%" % po["mean_rank_near_misses"])
        put("CrashRankTraffic", "%.0f\\%%" % po["mean_rank_traffic"]); put("CrashTopNear", po["top_quarter_near_misses"])
        put("CrashTopTraffic", po["top_quarter_traffic"]); put("CrashTopChance", round(po["crashes"] / 4.0))
        put("CrashPNear", "%.0e" % max(po["p_top_quarter_near_misses"], 1e-5)); put("CrashPTraffic", "%.3f" % po["p_top_quarter_traffic"])
        put("CrashPPaired", "%.2f" % po["near_misses_vs_traffic_wilcoxon_p"])
    hk = cs.get("loc3", {})
    if hk:
        put("HeckCrashBike", "%.0f\\%%" % hk["with_bicycle"]["crashes_pct"]); put("HeckNearBike", "%.0f\\%%" % hk["with_bicycle"]["near_misses_pct"])
        put("CrashYears", hk["crash_years_available"].replace("-", "--"))

# the world model with steering (validate_world.py)
wv = os.path.join(ROOT, "results", "world_validation.json")
if os.path.exists(wv):
    for c in json.load(open(wv, encoding="utf-8")):
        k = {"FI_20250120_video": "Xc", "DEL3": "Del", "loc3_30": "Aa"}.get(c["file"])
        if k and "slower_steer" in c:
            put(k + "NoReact", c["slower_no_reaction"]["contacts"]); put(k + "Brake", c["slower_brake"]["contacts"])
            put(k + "Steer", c["slower_steer"]["contacts"]); put(k + "Steered", c["slower_steer"]["steered_road_users"])

# the South Asian detector (eval_detector.py)
dp = os.path.join(ROOT, "results", "detector_eval.json")
if os.path.exists(dp):
    de = json.load(open(dp, encoding="utf-8"))
    g = {d["detector"].split()[0]: {x["group"]: x for x in d["groups"]} for d in de}
    tot = {d["detector"].split()[0]: (100.0 * sum(x["found"] for x in d["groups"]) / sum(x["n"] for x in d["groups"]),
                                      100.0 * sum(x["named_right"] for x in d["groups"]) / sum(x["n"] for x in d["groups"])) for d in de}
    put("DetCNGn", f(g["COCO"]["CNG (motor three-wheeler)"]["n"]))
    put("DetCNGuvh", "%.0f\\%%" % g["Combined"]["CNG (motor three-wheeler)"]["named_pct"])
    put("DetMotoCoco", "%.0f\\%%" % g["COCO"]["motorbike / scooter"]["named_pct"]); put("DetMotoComb", "%.0f\\%%" % g["Combined"]["motorbike / scooter"]["named_pct"])
    put("DetFoundCoco", "%.0f\\%%" % tot["COCO"][0]); put("DetFoundComb", "%.0f\\%%" % tot["Combined"][0])
    put("DetNamedCoco", "%.0f\\%%" % tot["COCO"][1]); put("DetNamedComb", "%.0f\\%%" % tot["Combined"][1])

with open(os.path.join(HERE, "numbers.tex"), "w", encoding="utf-8") as fh:
    fh.write("%% generated by make_numbers.py; do not edit by hand\n")
    for k, v in sorted(M.items()):
        fh.write("\\expandafter\\def\\csname N@%s\\endcsname{%s}\n" % (k, v))
    fh.write("\\newcommand{\\N}[1]{\\csname N@#1\\endcsname}\n")
print(len(M), "numbers -> paper/numbers.tex")
