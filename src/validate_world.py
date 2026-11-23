"""
validate_world.py  -  does the world model behave? The same three stretches every time.

For each place: contacts (two road users first seen apart that then overlap beyond the
recording's own overlap) in
  recording          the footage itself
  unchanged world    the change "0 km/h", everyone reacting (the base world of every what-if)
  slower, no react   the change applied, everyone else replayed as recorded
  slower, brake      everyone reacting, braking only (the model before steering)
  slower, steer      everyone reacting, braking or steering within the bicycle model's limits
plus the unchanged world's position error against the footage, and average speeds.

    python -E -P src/validate_world.py          # -> results/world_validation.json
"""
import json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import scenario, tracks, world  # noqa: E402

ROOT = os.path.dirname(HERE)
CASES = [("Xuancheng FI, mopeds", "FI_20250120_video", 300, "motorcycle"),
         ("Delhi DEL3, lane-less", "DEL3", 600, "motorcycle"),
         ("Aachen Heckstrasse, orderly", "loc3_30", 300, "car")]
MINUTES, KMH = 2.0, -5.0


def one(rec, t0, t1, who, change, react, steer, inset, fid=False):
    world.STEER = steer
    t = time.time()
    paths, frames, S = world.simulate(rec, t0, t1, who, change, react)
    hits = world.collisions(paths, frames, S, rec.dt, inset=inset)
    out = {"contacts": len(hits), "contact_pairs": sorted("%s-%s %.1fs" % (a, b, h[0]) for (a, b), h in hits.items()),
           "pace_kmh": scenario.pace(paths, S, rec.dt, who), "seconds": round(time.time() - t, 1), "road_users": len(paths)}
    moved = [p for p in paths if getattr(p, "D", None) is not None and abs(p.D).max() > 0.05]
    out["steered_road_users"] = len(moved)
    if moved:
        out["largest_offset_m"] = round(float(max(abs(p.D).max() for p in moved)), 2)
    if fid:
        out["fidelity"] = world.fidelity(rec, paths, frames, S)
    return out


def main():
    res = []
    for name, file, t0, who in CASES:
        rec = tracks.load(scenario.glob_track(file))
        t1 = t0 + 60 * MINUTES
        inset = world.accepted_overlap(rec, t0, t1)
        r = {"case": name, "file": file, "t0": t0, "t1": t1, "who": who, "accepted_overlap_m": round(inset, 3)}
        r["recording"] = one(rec, t0, t1, None, None, False, False, inset, fid=True)
        r["base_brake"] = one(rec, t0, t1, who, {"kmh": 0.0}, True, False, inset, fid=True)
        r["base_steer"] = one(rec, t0, t1, who, {"kmh": 0.0}, True, True, inset, fid=True)
        r["slower_no_reaction"] = one(rec, t0, t1, who, {"kmh": KMH}, False, False, inset)
        r["slower_brake"] = one(rec, t0, t1, who, {"kmh": KMH}, True, False, inset)
        r["slower_steer"] = one(rec, t0, t1, who, {"kmh": KMH}, True, True, inset)
        res.append(r)
        print("%-30s recording %d | unchanged brake %d steer %d | slower: no reaction %d, brake %d, steer %d (%d steered, up to %s m)"
              % (name, r["recording"]["contacts"], r["base_brake"]["contacts"], r["base_steer"]["contacts"],
                 r["slower_no_reaction"]["contacts"], r["slower_brake"]["contacts"], r["slower_steer"]["contacts"],
                 r["slower_steer"]["steered_road_users"], r["slower_steer"].get("largest_offset_m", 0)), flush=True)
        print("    unchanged world vs footage: brake %s | steer %s" % (json.dumps(r["base_brake"]["fidelity"]), json.dumps(r["base_steer"]["fidelity"])))
        print("    pace km/h (changed / others): brake %s | steer %s" % (r["slower_brake"]["pace_kmh"], r["slower_steer"]["pace_kmh"]), flush=True)
    world.STEER = True
    out = os.path.join(ROOT, "results", "world_validation.json")
    json.dump(res, open(out, "w", encoding="utf-8"), indent=1)
    print("->", out)


if __name__ == "__main__":
    main()
