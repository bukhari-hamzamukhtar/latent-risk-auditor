"""
scenario.py  -  what if part of the traffic behaved differently? Two worlds, one difference.

    python -E -P src/scenario.py FI_20250120_video --t0 300 --minutes 5 --who motorcycle --kmh -5
    python -E -P src/scenario.py DEL2 --t0 0 --minutes 5 --who all --cap-kmh 30

The scene is built twice by the world model (world.py), every road user reacting in both:
once with the change and once without it. The world without the change is built the same way
(the same road users get the same cleaned timetables, only not changed), so the one difference
between the two worlds is the change. Each world then goes through the audit's own steps (scan,
margin search, PET, data-quality flags), and the two are compared:

  * near misses in each world, and which are new and which are gone (matched by the pair of
    road users, who are the same people in both worlds)
  * by pair of classes and by kind (timing or braking)
  * contacts the world model could not avoid, counted as events in both worlds
  * what the change costs in time: the average speed of the changed road users and of the rest

Whether the change helps is read off the new and the gone near misses. With no effect they
would split about evenly, so the chance of a split at least this uneven is reported too (a
two-sided sign test). One window of one scene is one measurement; a longer window says more.

Writes results/scenario/<tag>.json. The worlds' tracks go to data/tracks/scenario and their
audit rows to results/scenario/conflicts and results/scenario/margins, apart from the real
audit, so no overall number ever includes a simulated world.
"""
import argparse, json, math, os, re, sys, time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import analyze_margins as am  # noqa: E402
import fill_pet  # noqa: E402
import flag_reversals  # noqa: E402
import run_margins  # noqa: E402
import scan_conflicts  # noqa: E402
import tracks  # noqa: E402
import world  # noqa: E402

ROOT = os.path.dirname(HERE)
SC = os.path.join(ROOT, "results", "scenario")
MAX_MINUTES = 15


def use_scenario_folders():
    """This process writes the scan and the margins of a simulated world into results/scenario,
    never into the audit's own folders (the workers only read tracks, so setting it here is enough)."""
    scan_conflicts.OUT = os.path.join(SC, "conflicts")
    run_margins.CONF = scan_conflicts.OUT
    run_margins.OUT = os.path.join(SC, "margins")


def label(who, change):
    whom = "every road user" if who == "all" else "every " + str(who).replace("_", " ")
    if change.get("kmh") is not None:
        k = float(change["kmh"])
        what = "%g km/h %s" % (abs(k), "slower" if k < 0 else "faster")
    elif change.get("factor") is not None:
        what = "at %d%% of its own speed" % round(100 * float(change["factor"]))
    elif change.get("cap_kmh") is not None:
        what = "never above %g km/h" % float(change["cap_kmh"])
    else:
        what = "unchanged"
    return "%s %s" % (whom, what)


def tag_for(file, t0, minutes, who, change):
    key = "_".join("%s%g" % (k.replace("_", ""), float(v)) for k, v in sorted(change.items()))
    return re.sub(r"[^A-Za-z0-9_.-]", "", "%s__%s_%s_t%d_%gm" % (file, who, key, int(round(t0)), minutes))


def sign_test(a, b):
    """Two-sided chance of a split at least as uneven as a against b, if each were a coin toss."""
    n = a + b
    if n == 0:
        return 1.0
    k = min(a, b)
    return min(1.0, 2.0 * sum(math.comb(n, i) for i in range(k + 1)) / 2.0 ** n)


def audit_world(path, ex, workers, say):
    """The audit's own steps on one simulated world -> its margin rows."""
    name = os.path.basename(path)[:-4]
    t = time.time()
    scan_conflicts.scan_split(path, ex, workers)
    run_margins.run_split(name, 0, ex, workers)
    marg = os.path.join(run_margins.OUT, name + ".csv")
    fill_pet.fill(marg)
    flag_reversals.fill(marg)
    rows = am.load(None, files=[name], folder=run_margins.OUT)
    say("  audited %s in %.0f s: %d encounters, %d near misses" % (name, time.time() - t, len(rows), sum(r["near"] for r in rows)))
    return rows


def where(path, rows):
    """Midpoint of the two road users at the critical moment of each row, for the map."""
    rec = tracks.load(path)
    by_id = {}
    for k, aid in enumerate(rec.agents["agent_id"]):
        by_id.setdefault(int(aid), []).append(k)
    out = []
    for r in rows:
        pts = []
        for aid in (int(r["a_id"]), int(r["b_id"])):
            for k in by_id.get(aid, []):
                tr = rec.track(k)
                tt = tr["frame"] * rec.dt
                if tt[0] - 1e-6 <= float(r["t_star"]) <= tt[-1] + 1e-6:
                    pts.append((float(np.interp(float(r["t_star"]), tt, tr["x"])), float(np.interp(float(r["t_star"]), tt, tr["y"]))))
                    break
        out.append([round(float(np.mean([p[0] for p in pts])), 2), round(float(np.mean([p[1] for p in pts])), 2)] if len(pts) == 2 else None)
    return out


def pace(paths, S, dt, who):
    """Average speed (km/h) of the changed road users and of the rest, over the window."""
    out = {}
    for group in ("changed", "others"):
        dist = tim = 0.0
        for p, srow in zip(paths, S):
            mine = who == "all" or p.cls == who
            if (group == "changed") != mine:
                continue
            ok = np.isfinite(srow)
            if ok.sum() < 2:
                continue
            seg = srow[ok]
            dist += float(seg[-1] - seg[0])
            tim += (ok.sum() - 1) * dt
        out[group] = round(3.6 * dist / tim, 2) if tim > 0 else None
    return out


def summarise(rows, pts, hits, who):
    near = [(r, p) for r, p in zip(rows, pts) if r["near"]]
    def kind(r):
        t, b = r["shift_s"] <= am.NEAR["shift_s"], r["brake_s"] <= am.NEAR["brake_s"]
        return "both" if t and b else "timing" if t else "braking"
    by_pair, by_kind, involving = {}, {"timing": 0, "braking": 0, "both": 0}, 0
    items = []
    for r, p in near:
        pair = " + ".join(sorted((r["a_cls"], r["b_cls"])))
        by_pair[pair] = by_pair.get(pair, 0) + 1
        by_kind[kind(r)] += 1
        inv = who == "all" or who in (r["a_cls"], r["b_cls"])
        involving += inv
        items.append({"a": int(r["a_id"]), "b": int(r["b_id"]), "a_cls": r["a_cls"], "b_cls": r["b_cls"], "t": float(r["t_star"]),
                      "shift_s": None if not np.isfinite(r["shift_s"]) else round(r["shift_s"], 2),
                      "brake_s": None if not np.isfinite(r["brake_s"]) else round(r["brake_s"], 2),
                      "kind": kind(r), "involves_changed": bool(inv), "xy": p})
    contacts = {}
    for _, (_, ca, cb) in hits.items():
        pair = " + ".join(sorted((ca, cb)))
        contacts[pair] = contacts.get(pair, 0) + 1
    return {"near_misses": len(near), "involving_changed": int(involving), "by_pair": dict(sorted(by_pair.items(), key=lambda kv: -kv[1])),
            "by_kind": by_kind, "encounters": len(rows), "contacts": len(hits),
            "contacts_by_pair": dict(sorted(contacts.items(), key=lambda kv: -kv[1])), "items": items}


def run(file, t0, minutes, who, change, ex=None, workers=None, say=print):
    """Both worlds, audited and compared. Returns the comparison (also written to results/scenario)."""
    if not who or not change:
        raise ValueError("a scenario needs who (a class or 'all') and a change")
    use_scenario_folders()
    minutes = float(min(minutes, MAX_MINUTES))
    started = time.time()
    src = glob_track(file)
    rec = tracks.load(src)
    span = rec.agents["f1"].max() * rec.dt
    t0 = float(max(0.0, min(t0, span - 30.0)))
    t1 = float(min(t0 + 60.0 * minutes, span))
    tag = tag_for(file, t0, minutes, who, change)
    os.makedirs(world.OUT, exist_ok=True); os.makedirs(SC, exist_ok=True)
    own = ex is None
    workers = workers or tracks.workers()
    if own:
        ex = ProcessPoolExecutor(max_workers=workers)
    try:
        out = {"file": file, "dataset": rec.meta.get("dataset"), "site": rec.meta.get("site"), "t0": t0, "t1": t1,
               "who": who, "change": change, "label": label(who, change), "tag": tag, "worlds": {}}
        rows_of, pts_of = {}, {}
        inset = world.accepted_overlap(rec, t0, t1)
        out["accepted_overlap_m"] = round(inset, 3)
        for side, ch in (("base", {"kmh": 0.0}), ("change", change)):
            say("building the world %s (%s)" % ("without the change" if side == "base" else "with the change", label(who, change)))
            t = time.time()
            paths, frames, S = world.simulate(rec, t0, t1, who, ch, True)
            hits = world.collisions(paths, frames, S, rec.dt, inset=inset)
            name = "%s_%s" % (tag, side)
            rows, agents, meta = world.to_recording(rec, paths, frames, S, {
                "recording": name, "source_recording": file, "world": side,
                "scenario": {"who": who, "change": ch, "react": True, "t0": t0, "t1": t1}})
            path = os.path.join(world.OUT, name + ".npz")
            tracks.save(path, rows, agents, meta)
            say("  simulated %d road users in %.0f s, %d contacts it could not avoid" % (len(paths), time.time() - t, len(hits)))
            mrows = audit_world(path, ex, workers, say)
            pts = where(path, mrows)
            rows_of[side], pts_of[side] = mrows, pts
            w = summarise(mrows, pts, hits, who)
            w["track_file"] = name
            w["road_users"] = len(paths)
            w["pace_kmh"] = pace(paths, S, rec.dt, who)
            out["worlds"][side] = w
        key = lambda it: (min(it["a"], it["b"]), max(it["a"], it["b"]))
        base = {key(it): it for it in out["worlds"]["base"]["items"]}
        chg = {key(it): it for it in out["worlds"]["change"]["items"]}
        for it in out["worlds"]["change"]["items"]:
            it["status"] = "kept" if key(it) in base else "new"
        for it in out["worlds"]["base"]["items"]:
            it["status"] = "kept" if key(it) in chg else "gone"
        n_new = sum(k not in base for k in chg)
        n_gone = sum(k not in chg for k in base)
        out["compare"] = {"new": n_new, "gone": n_gone, "kept": sum(k in base for k in chg),
                          "difference": out["worlds"]["change"]["near_misses"] - out["worlds"]["base"]["near_misses"],
                          "sign_test_p": round(sign_test(n_new, n_gone), 4),
                          "contacts_difference": out["worlds"]["change"]["contacts"] - out["worlds"]["base"]["contacts"]}
        out["seconds"] = round(time.time() - started, 1)
        with open(os.path.join(SC, tag + ".json"), "w", encoding="utf-8") as fh:
            json.dump(out, fh, indent=1)
        b, c = out["worlds"]["base"], out["worlds"]["change"]
        say("%s, %s %.0f to %.0f s: near misses %d without the change, %d with it (%d new, %d gone, chance of a split this uneven %.3f); "
            "contacts %d and %d; changed road users %s km/h on average, the rest %s km/h (were %s and %s)"
            % (label(who, change), file, t0, t1, b["near_misses"], c["near_misses"], n_new, n_gone, out["compare"]["sign_test_p"],
               b["contacts"], c["contacts"], c["pace_kmh"]["changed"], c["pace_kmh"]["others"], b["pace_kmh"]["changed"], b["pace_kmh"]["others"]))
        return out
    finally:
        if own:
            ex.shutdown()


def glob_track(file):
    import glob
    found = [p for p in glob.glob(os.path.join(ROOT, "data", "tracks", "*", file + ".npz")) if os.sep + "scenario" + os.sep not in p]
    if not found:
        raise SystemExit("no data/tracks/*/%s.npz" % file)
    return found[0]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("file"); ap.add_argument("--t0", type=float, default=0.0); ap.add_argument("--minutes", type=float, default=5)
    ap.add_argument("--who", required=True, help="a class (car, motorcycle, ...) or all")
    ap.add_argument("--kmh", type=float); ap.add_argument("--factor", type=float); ap.add_argument("--cap-kmh", type=float)
    a = ap.parse_args()
    change = {k: v for k, v in (("kmh", a.kmh), ("factor", a.factor), ("cap_kmh", a.cap_kmh)) if v is not None}
    if not change:
        raise SystemExit("give a change: --kmh, --factor or --cap-kmh")
    run(a.file, a.t0, a.minutes, a.who, change)


if __name__ == "__main__":
    main()
