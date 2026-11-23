"""
make_review.py  -  a random sample of near misses for the team to review by hand (BO-6).

    python -E -P src/make_review.py                 # 20 per dataset, fixed seed
    python -E -P src/make_review.py --per 30

Writes
    results/review_sheet.csv     one row per sampled near miss, with empty columns to fill in:
                                 verdict (real / artefact / unsure) and notes
    results/review_replay.html   the same cases replayed, real beside changed, in the same order
    results/cases/review_*.png   the drawing of each case
The sample is random (seed 7), so it is not biased toward the most extreme cases the ranked
reports show first. Reviewers judge from the replay whether the encounter really was close
and whether the tracks look like real motion; the share of "real" is the precision to report.
"""
import argparse, csv, glob, html, json, os, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import analyze_margins as am, make_replay, make_report, plot_case, tracks  # noqa: E402
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "results")


def one(r):
    rec = tracks.load(glob.glob(os.path.join(ROOT, "data", "tracks", "*", r["file"] + ".npz"))[0])
    try:
        s = make_replay.scene(rec, r)
        img = plot_case.draw(r["file"], int(r["a_id"]), int(r["b_id"]), t_star=float(r["t_star"]))
    except ValueError:
        return None, None
    return s, os.path.relpath(img, OUT).replace("\\", "/")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--per", type=int, default=20)
    per = ap.parse_args().per
    rows = am.load(None)
    rng = np.random.default_rng(7)
    sample = []
    for ds in sorted({r["dataset"] for r in rows}):
        near = [r for r in rows if r["dataset"] == ds and r["near"]]
        idx = rng.choice(len(near), size=min(per, len(near)), replace=False)
        sample += [near[i] for i in sorted(idx)]
    with ProcessPoolExecutor(max_workers=tracks.workers()) as ex:
        got = list(ex.map(one, sample))
    scenes, out = [], []
    for r, (s, img) in zip(sample, got):
        if s is None:
            continue
        scenes.append(s)
        out.append({"case": len(scenes), "dataset": r["dataset"], "site": r["site"], "file": r["file"],
                    "time_s": r["t_star"], "road_users": "%s #%s and %s #%s" % (r["a_cls"], r["a_id"], r["b_cls"], r["b_id"]),
                    "change_that_collides": make_report.change_text(r), "closest_gap_m": am.fmt(r["rec_min_gap"]),
                    "min_ttc_s": am.fmt(r["min_ttc"]), "pet_s": am.fmt(r["pet"]), "flagged_by": am.seen_by(r),
                    "drawing": img, "verdict (real / artefact / unsure)": "", "notes": ""})
    # keep whatever reviewers already wrote, matched on the case itself, so rebuilding the
    # sheet after a pipeline change never wipes their verdicts
    path = os.path.join(OUT, "review_sheet.csv")
    keep = {}
    if os.path.exists(path):
        with open(path, newline="", encoding="utf-8") as fh:
            for old in csv.DictReader(fh):
                keep[(old["file"], old["time_s"], old["road_users"])] = old
    extra = [k for old in keep.values() for k in old if k not in out[0]]
    extra = list(dict.fromkeys(extra))
    for o in out:
        old = keep.get((o["file"], o["time_s"], o["road_users"]), {})
        for k in ("verdict (real / artefact / unsure)", "notes"):
            o[k] = old.get(k, "")
        for k in extra:
            o[k] = old.get(k, "")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0].keys()))
        w.writeheader(); w.writerows(out)
    page = (make_replay.PAGE.replace("__TITLE__", html.escape("Hand review: %d random near misses" % len(scenes)))
            .replace("__DATA__", json.dumps(scenes, separators=(",", ":")).replace("NaN", "null")))
    with open(os.path.join(OUT, "review_replay.html"), "w", encoding="utf-8") as fh:
        fh.write(page)
    print("%d cases -> results/review_sheet.csv and results/review_replay.html" % len(scenes))


if __name__ == "__main__":
    main()
