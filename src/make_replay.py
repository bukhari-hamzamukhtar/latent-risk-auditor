"""
make_replay.py  -  the interactive replay (BO-5): the real scene and the changed scene, side by
side, played back in a web page.

    python -E -P src/make_replay.py              # every site, the top 30 near misses each
    python -E -P src/make_replay.py --top 50

Writes results/replay_<dataset>_<site>.html, one self-contained page per site (no internet
needed). For each near miss the page shows, from 4 s before the riskiest moment to 3 s after:
left, what happened, with every road user nearby; right, the same scene with the one change
that makes it a collision. The two panels share the clock; play, pause, scrub, slow down.
Only tracks are used: no video frames, faces or number plates exist anywhere in the page.
"""
import argparse, glob, html, json, os, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import analyze_margins as am, margin, plot_case, run_margins, tracks  # noqa: E402
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "results")
HZ = 10.0
NEAR_R = 30.0          # metres around the pair: other road users shown for context


def scene(rec, r):
    """Everything the page needs for one near miss, rounded to centimetres."""
    e = plot_case.evidence(r["file"], int(r["a_id"]), int(r["b_id"]), float(r["t_star"]))
    a_id, b_id = e["pair"]
    ts = e["t_star"]
    f_star = int(round(ts / rec.dt))
    lo, hi = ts - margin.BEFORE - run_margins.PAD, ts + margin.AFTER + run_margins.PAD
    ma, mb = run_margins.motion(rec, a_id, lo, hi, f_star), run_margins.motion(rec, b_id, lo, hi, f_star)
    found = [c for c in e["changes"] if c["margin"] is not None and c["family"] in ("shift", "brake")]
    if not found or ma is None or mb is None:
        return None
    ch = min(found, key=lambda c: c["margin"])
    me = ma if ch["who"] == "A" else mb
    T = np.arange(ts - margin.BEFORE, ts + margin.AFTER + 1e-9, 1.0 / HZ)
    if ch["family"] == "shift":
        cx, cy, cyaw, cp = me.shifted(T, [ch["sign"] * ch["margin"]])
    else:
        cx, cy, cyaw, cp = me.braked_later(T, [ch["margin"]], ch["t_brake"])
    agents = []
    cls = dict(zip(e["pair"], e["classes"]))
    for m, aid, role in ((ma, a_id, "A"), (mb, b_id, "B")):
        x, y, yaw, p = m.at(T)
        agents.append({"id": int(aid), "cls": cls[aid], "role": role, "L": round(m.L, 2), "W": round(m.W, 2),
                       "x": np.round(np.where(p, x, np.nan), 2).tolist(), "y": np.round(np.where(p, y, np.nan), 2).tolist(),
                       "h": np.round(yaw, 3).tolist()})
    changed = {"x": np.round(np.where(cp[0], cx[0], np.nan), 2).tolist(), "y": np.round(np.where(cp[0], cy[0], np.nan), 2).tolist(),
               "h": np.round(cyaw[0], 3).tolist(), "role": ch["who"]}
    # context: everyone else on screen near the pair at the riskiest moment
    xa, ya, _, _ = ma.at(np.array([ts])); xb, yb, _, _ = mb.at(np.array([ts]))
    cx0, cy0 = float(xa[0] + xb[0]) / 2, float(ya[0] + yb[0]) / 2
    F = np.round(T / rec.dt)
    here = rec.present(f_star)
    L, W = rec.agents["length"], rec.agents["width"]
    pair_rows = {run_margins.segment(rec, a_id, f_star), run_margins.segment(rec, b_id, f_star)}
    for k in here:
        k = int(k)
        if k in pair_rows:
            continue
        tr = rec.track(k)
        i = np.searchsorted(tr["frame"], f_star)
        if i >= len(tr["frame"]) or np.hypot(tr["x"][i] - cx0, tr["y"][i] - cy0) > NEAR_R:
            continue
        p = (F >= tr["frame"][0]) & (F <= tr["frame"][-1])
        x = np.interp(F, tr["frame"], tr["x"]); y = np.interp(F, tr["frame"], tr["y"])
        h = np.interp(F, tr["frame"], np.unwrap(tr["yaw"].astype(float)))
        agents.append({"id": int(rec.agents["agent_id"][k]), "cls": str(rec.agents["cls"][k]), "role": "",
                       "L": round(float(L[k]) if np.isfinite(L[k]) else 4.5, 2), "W": round(float(W[k]) if np.isfinite(W[k]) else 1.8, 2),
                       "x": np.round(np.where(p, x, np.nan), 2).tolist(), "y": np.round(np.where(p, y, np.nan), 2).tolist(),
                       "h": np.round(h, 3).tolist()})
    who = a_id if ch["who"] == "A" else b_id
    what = ("%s #%d arriving %.2f s %s" % (cls[who], who, ch["margin"], "later" if ch["sign"] > 0 else "earlier")
            if ch["family"] == "shift" else "%s #%d braking %.2f s later" % (cls[who], who, ch["margin"]))
    return {"title": "%s, %.1f s: %s #%d and %s #%d" % (r["recording"], ts, cls[a_id], a_id, cls[b_id], b_id),
            "change": what, "assume": margin.ASSUME[ch["family"]], "t0": round(float(T[0] - ts), 2), "hz": HZ,
            "contact": round(float(ch["contact_t"] - ts), 2), "gap": round(float(r["rec_min_gap"]), 2),
            "ttc": None if not np.isfinite(r["min_ttc"]) else round(float(r["min_ttc"]), 2),
            "pet": None if not np.isfinite(r["pet"]) else round(float(r["pet"]), 2),
            "seen": am.seen_by(r), "centre": [round(cx0, 2), round(cy0, 2)], "agents": agents, "changed": changed}


PAGE = open(os.path.join(HERE, "replay_template.html"), encoding="utf-8").read() if os.path.exists(os.path.join(HERE, "replay_template.html")) else ""


def build(job):
    ds, site, rows, top = job
    near = sorted((r for r in rows if r["near"]), key=lambda r: (r["timing"], r["speed_kmh"]))[:top]
    cache, scenes = {}, []
    for r in near:
        if r["file"] not in cache:
            cache[r["file"]] = tracks.load(glob.glob(os.path.join(ROOT, "data", "tracks", "*", r["file"] + ".npz"))[0])
        try:
            s = scene(cache[r["file"]], r)
        except ValueError:
            s = None
        if s:
            scenes.append(s)
    page = (PAGE.replace("__TITLE__", html.escape("Replay: %s, site %s" % (ds, site)))
                .replace("__DATA__", json.dumps(scenes, separators=(",", ":")).replace("NaN", "null")))
    path = os.path.join(OUT, "replay_%s_%s.html" % (ds, site))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(page)
    return path, len(scenes)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=30)
    top = ap.parse_args().top
    rows = am.load(None)
    jobs = [(ds, s, [r for r in rows if r["dataset"] == ds and r["site"] == s], top)
            for ds, s in sorted({(r["dataset"], r["site"]) for r in rows})]
    with ProcessPoolExecutor(max_workers=tracks.workers()) as ex:
        for path, n in ex.map(build, jobs):
            print("%s  %d scenes" % (path, n), flush=True)


if __name__ == "__main__":
    main()
