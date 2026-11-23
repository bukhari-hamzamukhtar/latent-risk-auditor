"""
crash_overlay.py  -  near misses next to the crashes the police recorded at the same place.

Do the near misses the audit finds sit where real crashes happen, and are they the same kind?
For the four Aachen junctions of inD the answer can be measured: inD gives each recording's
exact map position (UTM origin), and Germany publishes every police-recorded injury crash with
its coordinates, hour, kind and the road users involved (Unfallatlas of the statistical offices,
Datenlizenz Deutschland Namensnennung 2.0; North Rhine-Westphalia from 2019).

For each junction:
  * the ground the camera saw: 1 m cells some 20 or more road users passed through
  * crashes on that ground, 2019 to 2025 (3 m of slack for how crashes are located)
  * for every crash cell, its rank among all cells of the junction by
       - near-miss density (the audit's near misses, smoothed over 4 m)
       - traffic (how many road users passed through, smoothed the same way)
    If near misses point at crash spots, crash cells rank high: a mean rank of 50% is chance.
    Traffic is the fair baseline: crashes and near misses both happen where traffic is.
  * the kinds side by side: rear end, crossing or turning, head on, sideswipe, and the share
    with a bicycle or a pedestrian, for near misses and for crashes.

    python -E -P src/crash_overlay.py        # -> results/crashes/inD_loc<n>.png, results/crashes/summary.json

The same functions take any crash list with positions in a site's metres (load_generic: a CSV
with x, y, year, hour, kind, road_users, severity), so a city's own records can be added.
"""
import collections, glob, io, json, os, sys, zipfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import tracks  # noqa: E402

ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "results", "crashes")
ATLAS = os.path.join(ROOT, "data", "crashes", "unfallatlas")
IND_META = os.path.join(ROOT, "data", "ind", "inD-dataset-v1.1", "data")
NAMES = {1: "Bendplatz", 2: "Frankenburg", 3: "Heckstrasse", 4: "Neukoellner Strasse"}
CELL, MIN_PASSES, SLACK_M, SIGMA_M = 1.0, 20, 3.0, 4.0
# Unfallatlas UART (kind of accident) -> the audit's near-miss types
UART = {1: "start/stop or parked", 2: "rear end", 3: "sideswipe", 4: "head on", 5: "angle",
        6: "pedestrian", 7: "obstacle", 8: "left the road", 9: "left the road", 0: "other"}
SEVERITY = {1: "killed", 2: "seriously injured", 3: "slightly injured"}


# ---------- crash records ----------
def load_unfallatlas(bbox=None):
    """Every Unfallatlas crash (all years present), optionally only inside bbox (x0, y0, x1, y1)
    in EPSG:25832 metres. Returns a list of dicts."""
    import pandas as pd
    out = []
    for z in sorted(glob.glob(os.path.join(ATLAS, "Unfallorte*_CSV.zip"))):
        with zipfile.ZipFile(z) as zf:
            name = [n for n in zf.namelist() if n.lower().endswith((".csv", ".txt"))][0]
            df = pd.read_csv(io.BytesIO(zf.read(name)), sep=";", decimal=",", dtype=str, encoding="utf-8-sig", encoding_errors="replace")
        df.columns = [c.strip().upper() for c in df.columns]
        x = pd.to_numeric(df["LINREFX"].str.replace(",", "."), errors="coerce")
        y = pd.to_numeric(df["LINREFY"].str.replace(",", "."), errors="coerce")
        keep = x.notna() & y.notna()
        if bbox:
            keep &= (x >= bbox[0]) & (x <= bbox[2]) & (y >= bbox[1]) & (y <= bbox[3])
        for i in np.nonzero(keep.to_numpy())[0]:
            r = df.iloc[i]
            flag = lambda k: str(r.get(k, "0")).strip() == "1"
            out.append({"x": float(x.iloc[i]), "y": float(y.iloc[i]), "year": int(r["UJAHR"]), "month": int(r["UMONAT"]),
                        "hour": int(r["USTUNDE"]), "weekday": int(r["UWOCHENTAG"]), "severity": int(r["UKATEGORIE"]),
                        "kind": UART.get(int(r["UART"]), "other"), "type_code": int(r["UTYP1"]),
                        "bicycle": flag("ISTRAD"), "pedestrian": flag("ISTFUSS"), "car": flag("ISTPKW"),
                        "motorcycle": flag("ISTKRAD"), "goods": flag("ISTGKFZ"), "light": int(r.get("ULICHTVERH", 0) or 0)})
    return out


def load_generic(path):
    """A city's own crash list: CSV with x, y (the site's metres) and any of year, hour, kind,
    road_users ('car;bicycle'), severity. Kinds use the audit's names (rear end, angle, head on,
    sideswipe, pedestrian)."""
    import csv
    out = []
    for r in csv.DictReader(open(path, encoding="utf-8")):
        users = set(str(r.get("road_users", "")).lower().replace(",", ";").split(";"))
        out.append({"x": float(r["x"]), "y": float(r["y"]), "year": int(r.get("year") or 0), "hour": int(r.get("hour") or -1),
                    "severity": int(r.get("severity") or 3), "kind": r.get("kind", "other"),
                    "bicycle": "bicycle" in users, "pedestrian": "pedestrian" in users, "car": "car" in users,
                    "motorcycle": "motorcycle" in users, "goods": "truck" in users})
    return out


# ---------- the junction's ground, traffic and near misses ----------
def site_layers(files, report_csv):
    """Grids over the site (CELL metres): passes (road users through each cell), near misses."""
    import csv
    recs = {os.path.basename(f)[:-4]: tracks.load(f) for f in files}
    xs = np.concatenate([r.rows["x"] for r in recs.values()]); ys = np.concatenate([r.rows["y"] for r in recs.values()])
    x0, y0 = np.floor(np.percentile(xs, 0.1)) - 10, np.floor(np.percentile(ys, 0.1)) - 10
    x1, y1 = np.ceil(np.percentile(xs, 99.9)) + 10, np.ceil(np.percentile(ys, 99.9)) + 10
    nx, ny = int((x1 - x0) / CELL), int((y1 - y0) / CELL)
    passes = np.zeros((ny, nx))
    for r in recs.values():
        a = r.rows["agent"]
        ix = np.clip(((r.rows["x"] - x0) / CELL).astype(int), 0, nx - 1); iy = np.clip(((r.rows["y"] - y0) / CELL).astype(int), 0, ny - 1)
        key = np.unique(a.astype(np.int64) * nx * ny + iy * nx + ix)       # each road user counts once per cell
        cell = key % (nx * ny)
        np.add.at(passes, (cell // nx, cell % nx), 1)
    near = []
    for row in csv.DictReader(open(report_csv, encoding="utf-8")):
        r = recs.get(row["file"])
        if r is None:
            continue
        f = int(round(float(row["time_s"]) / r.dt))
        pts = []
        for aid in (int(row["a_id"]), int(row["b_id"])):
            k = np.nonzero(r.agents["agent_id"] == aid)[0]
            if len(k):
                j = r.at(int(k[0]), f)
                if j >= 0:
                    pts.append((float(r.rows["x"][j]), float(r.rows["y"][j])))
        if len(pts) == 2:
            near.append({"x": (pts[0][0] + pts[1][0]) / 2, "y": (pts[0][1] + pts[1][1]) / 2, "type": row["type"],
                         "a": row["a_cls"], "b": row["b_cls"], "timing_s": row["timing_s"]})
    return {"x0": x0, "y0": y0, "nx": nx, "ny": ny, "passes": passes, "near": near,
            "hours": sum(float(r.rows["frame"].max() - r.rows["frame"].min()) * r.dt for r in recs.values()) / 3600.0}


def smooth(grid, sigma_cells):
    from scipy.ndimage import gaussian_filter
    return gaussian_filter(grid.astype(float), sigma_cells, mode="constant")


def rank_of(values, ground, points_ix):
    """Percentile rank (0-100) of each point's value among all ground cells."""
    ref = np.sort(values[ground])
    return np.array([100.0 * np.searchsorted(ref, values[iy, ix], side="right") / len(ref) for iy, ix in points_ix])


def compare(layers, crashes):
    """Rank crash cells by near-miss density and by traffic; kinds side by side."""
    from scipy.ndimage import binary_dilation
    from scipy.stats import binomtest
    L = layers
    ground = L["passes"] >= MIN_PASSES
    near_grid = np.zeros_like(L["passes"])
    for p in L["near"]:
        ix, iy = int((p["x"] - L["x0"]) / CELL), int((p["y"] - L["y0"]) / CELL)
        if 0 <= ix < L["nx"] and 0 <= iy < L["ny"]:
            near_grid[iy, ix] += 1
    nm = smooth(near_grid, SIGMA_M / CELL); tr = smooth(L["passes"], SIGMA_M / CELL)
    reach = binary_dilation(ground, iterations=int(SLACK_M / CELL))
    inside, pts = [], []
    for c in crashes:
        ix, iy = int((c["x"] - L["x0"]) / CELL), int((c["y"] - L["y0"]) / CELL)
        if 0 <= ix < L["nx"] and 0 <= iy < L["ny"] and reach[iy, ix]:
            # a crash located just off the seen ground is moved onto its nearest ground cell
            if not ground[iy, ix]:
                gy, gx = np.nonzero(ground[max(0, iy - 4):iy + 5, max(0, ix - 4):ix + 5])
                d = (gy + max(0, iy - 4) - iy) ** 2 + (gx + max(0, ix - 4) - ix) ** 2
                iy, ix = gy[np.argmin(d)] + max(0, iy - 4), gx[np.argmin(d)] + max(0, ix - 4)
            inside.append(c); pts.append((iy, ix))
    res = {"crashes_on_ground": len(inside), "near_misses": len(L["near"]), "ground_m2": int(ground.sum() * CELL * CELL),
           "hours_recorded": round(L["hours"], 1)}
    if inside:
        r_nm, r_tr = rank_of(nm, ground, pts), rank_of(tr, ground, pts)
        res.update({"rank_by_near_misses": r_nm.round(1).tolist(), "rank_by_traffic": r_tr.round(1).tolist(),
                    "mean_rank_near_misses": round(float(r_nm.mean()), 1), "mean_rank_traffic": round(float(r_tr.mean()), 1),
                    "top_quarter_near_misses": int((r_nm >= 75).sum()), "top_quarter_traffic": int((r_tr >= 75).sum()),
                    "p_top_quarter_near_misses": round(binomtest(int((r_nm >= 75).sum()), len(r_nm), 0.25, "greater").pvalue, 4),
                    "p_top_quarter_traffic": round(binomtest(int((r_tr >= 75).sum()), len(r_tr), 0.25, "greater").pvalue, 4)})
    kinds = ("rear end", "angle", "head on", "sideswipe")
    nk = collections.Counter(p["type"] for p in L["near"]); ck = collections.Counter(c["kind"] for c in inside)
    n_n, n_c = max(len(L["near"]), 1), max(len(inside), 1)
    res["kinds"] = {k: {"near_misses_pct": round(100.0 * nk[k] / n_n, 1), "crashes_pct": round(100.0 * ck[k] / n_c, 1)} for k in kinds}
    res["kinds"]["pedestrian (crash kind)"] = {"near_misses_pct": None, "crashes_pct": round(100.0 * ck["pedestrian"] / n_c, 1)}
    for who in ("bicycle", "pedestrian"):
        res["with_" + who] = {"near_misses_pct": round(100.0 * sum(who in (p["a"], p["b"]) for p in L["near"]) / n_n, 1),
                              "crashes_pct": round(100.0 * sum(c[who] for c in inside) / n_c, 1)}
    res["severity"] = dict(collections.Counter(SEVERITY[c["severity"]] for c in inside))
    res["crash_hours"] = dict(sorted(collections.Counter(c["hour"] for c in inside).items()))
    res["crash_years"] = dict(sorted(collections.Counter(c["year"] for c in inside).items()))
    return res, inside, pts, nm, tr, ground


def draw(path, title, L, inside, nm, ground):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ext = (L["x0"], L["x0"] + L["nx"] * CELL, L["y0"], L["y0"] + L["ny"] * CELL)
    fig, ax = plt.subplots(figsize=(7.2, 6.4), dpi=130)
    ax.imshow(np.where(ground, 1.0, np.nan), origin="lower", extent=ext, cmap="Greys", vmin=0, vmax=4, interpolation="nearest")
    show = np.where(ground & (nm > 0.02 * nm.max()), nm, np.nan)
    im = ax.imshow(show, origin="lower", extent=ext, cmap="YlOrRd", alpha=0.85, interpolation="bilinear")
    colours = {"killed": "#000000", "seriously injured": "#5b2a86", "slightly injured": "#1f5fbf"}
    for sev, col in colours.items():
        pts = [(c["x"] - L["ox"], c["y"] - L["oy"]) for c in inside if SEVERITY[c["severity"]] == sev]
        if pts:
            ax.scatter(*zip(*pts), s=46, marker="X", c=col, edgecolors="white", linewidths=0.8, label="crash, %s (%d)" % (sev, len(pts)), zorder=5)
    ax.set_title(title, fontsize=10)
    ax.set_xlabel("metres"); ax.set_ylabel("metres"); ax.set_aspect("equal")
    ax.legend(loc="lower left", fontsize=7, framealpha=0.9)
    cb = fig.colorbar(im, ax=ax, shrink=0.7); cb.set_label("near misses (smoothed over 4 m)", fontsize=8)
    fig.tight_layout(); fig.savefig(path); plt.close(fig)


def main():
    import pandas as pd
    os.makedirs(OUT, exist_ok=True)
    meta = pd.concat([pd.read_csv(f) for f in glob.glob(os.path.join(IND_META, "*_recordingMeta.csv"))])
    origins = {int(l): (float(g["xUtmOrigin"].iloc[0]), float(g["yUtmOrigin"].iloc[0])) for l, g in meta.groupby("locationId")}
    xs, ys = [o[0] for o in origins.values()], [o[1] for o in origins.values()]
    crashes = load_unfallatlas((min(xs) - 600, min(ys) - 600, max(xs) + 600, max(ys) + 600))
    years = sorted(set(c["year"] for c in crashes))
    print("Unfallatlas crashes around the four junctions: %d (%s to %s)" % (len(crashes), years[0], years[-1]))
    summary, pooled_nm, pooled_tr = {}, [], []
    for loc, (ox, oy) in sorted(origins.items()):
        files = sorted(glob.glob(os.path.join(ROOT, "data", "tracks", "ind", "loc%d_*.npz" % loc)))
        L = site_layers(files, os.path.join(ROOT, "results", "latent_risk_report_inD_loc%d.csv" % loc))
        L["ox"], L["oy"] = ox, oy
        local = [dict(c, x=c["x"] - ox, y=c["y"] - oy) for c in crashes]
        res, inside, pts, nm, tr, ground = compare(L, local)
        res["junction"] = NAMES.get(loc, "loc%d" % loc)
        res["crash_years_available"] = "%d-%d" % (years[0], years[-1])
        summary["loc%d" % loc] = res
        pooled_nm += res.get("rank_by_near_misses", []); pooled_tr += res.get("rank_by_traffic", [])
        draw(os.path.join(OUT, "inD_loc%d.png" % loc), "Aachen, %s: %d near misses in %.1f h of video, %d injury crashes %s"
             % (res["junction"], res["near_misses"], res["hours_recorded"], res["crashes_on_ground"], res["crash_years_available"]),
             L, [dict(c, x=c["x"] + ox, y=c["y"] + oy) for c in inside], nm, ground)
        print("%-20s crashes on the seen ground %3d | mean rank by near misses %5s, by traffic %5s | top quarter %s vs %s"
              % (res["junction"], res["crashes_on_ground"], res.get("mean_rank_near_misses"), res.get("mean_rank_traffic"),
                 res.get("top_quarter_near_misses"), res.get("top_quarter_traffic")))
        print("    kinds (near misses / crashes %%): %s | with bicycle %s | with pedestrian %s"
              % ({k: (v["near_misses_pct"], v["crashes_pct"]) for k, v in res["kinds"].items()}, res["with_bicycle"], res["with_pedestrian"]))
    if pooled_nm:
        from scipy.stats import binomtest, wilcoxon
        a, b = np.array(pooled_nm), np.array(pooled_tr)
        summary["pooled"] = {"crashes": len(a), "mean_rank_near_misses": round(float(a.mean()), 1), "mean_rank_traffic": round(float(b.mean()), 1),
                             "top_quarter_near_misses": int((a >= 75).sum()), "top_quarter_traffic": int((b >= 75).sum()),
                             "p_top_quarter_near_misses": round(binomtest(int((a >= 75).sum()), len(a), 0.25, "greater").pvalue, 5),
                             "p_top_quarter_traffic": round(binomtest(int((b >= 75).sum()), len(b), 0.25, "greater").pvalue, 5),
                             "near_misses_vs_traffic_wilcoxon_p": round(float(wilcoxon(a, b).pvalue), 4) if len(a) > 5 and np.any(a != b) else None}
        print("ALL FOUR: %d crashes; mean rank by near misses %.1f%%, by traffic %.1f%% (chance 50%%); in the top quarter %d vs %d (chance %.0f)"
              % (len(a), a.mean(), b.mean(), (a >= 75).sum(), (b >= 75).sum(), 0.25 * len(a)))
        print("    p (top quarter above chance): near misses %s, traffic %s; near misses vs traffic, paired: p %s"
              % (summary["pooled"]["p_top_quarter_near_misses"], summary["pooled"]["p_top_quarter_traffic"], summary["pooled"]["near_misses_vs_traffic_wilcoxon_p"]))
    json.dump(summary, open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8"), indent=1)
    print("->", OUT)


if __name__ == "__main__":
    main()
