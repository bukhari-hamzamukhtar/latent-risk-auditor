"""
src/eval_finetune.py  -  score the detectors fine-tuned on Dhaka-AI (gpu/finetune_dhaka.py) exactly as
the zero-shot ones were scored, so the numbers sit in one table.

    python -E -P src/eval_finetune.py

For each run in results/finetune/<kernel>/: the confidence threshold is the one with the best F1 on
the 600 validation photos (which also picked the training epoch), and that threshold is applied once
to the 600 held-out photos, which no choice ever saw. Rows for the current detector and the best
zero-shot merge come from results/open_vocab/precision.json and heldout.json, so every row is
measured the same way. Writes results/finetune/scores.json.
"""

import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import detector_heldout as dh  # noqa: E402
import detector_precision as dp  # noqa: E402
import eval_detector as ed  # noqa: E402

FT = os.path.join(ed.ROOT, "results", "finetune")
# the fine-tuned model's 10 classes -> the audit's common classes
TO_COMMON = {"car": "car", "bus": "bus", "truck": "truck", "motorcycle": "motorcycle", "bicycle": "bicycle",
             "cng": "three_wheeler", "auto_rickshaw": "three_wheeler", "rickshaw": "three_wheeler",
             "human_hauler": "other", "cart": "other"}
GRID = [0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50, 0.60, 0.70]


def load(path, thr):
    d = {}
    for line in open(path, encoding="utf-8"):
        r = json.loads(line)
        d[r["img"]] = [[TO_COMMON[n], s, x1, y1, x2, y2] for n, s, x1, y1, x2, y2 in r["dets"] if s >= thr]
    return d


def main():
    from PIL import Image
    sets = {"val": sorted(glob.glob(os.path.join(ed.DATA, "images", "val", "*"))), "held": dh.photos()}
    gts = {w: {os.path.basename(p): ed.labels(p, *Image.open(p).size) for p in ps} for w, ps in sets.items()}
    out = []
    for run in sorted(glob.glob(os.path.join(FT, "**", "*_summary.json"), recursive=True)):
        summ = json.load(open(run, encoding="utf-8"))
        tag, folder = summ["tag"], os.path.dirname(run)
        pv = os.path.join(folder, "%s_val.jsonl" % tag)
        sweep = [(t, dp.score(load(pv, t), sets["val"], gts["val"])) for t in GRID]
        thr, sv = max(sweep, key=lambda ts: ts[1]["f1"])
        sh = dp.score(load(os.path.join(folder, "%s_held.jsonl" % tag), thr), sets["held"], gts["held"])
        label = "fine-tuned YOLO11%s (from %s), conf >= %.2f" % (tag, "UVH-26" if summ["base"] == "uvh" else "COCO", thr)
        out.append({"detector": label, "threshold": thr, "summary": summ, "val": sv, "held": sh,
                    "val_sweep": [{"thr": t, "found_pct": s["found_pct"], "precision_pct": s["precision_pct"], "f1": s["f1"]} for t, s in sweep]})
    ref = {}
    for w, f in (("val", "precision.json"), ("held", "heldout.json")):
        for r in json.load(open(os.path.join(dp.RES, f), encoding="utf-8")):
            ref.setdefault(r["detector"], {})[w] = r
    rows = [("current (UVH-26 + COCO)", ref["current (UVH-26 + COCO)"]),
            ("zero-shot merge, YOLO-World large", {"val": ref["same, three- and two-wheeler names from the current detector (t=0.25)"]["val"],
                                                   "held": ref["the rule, with YOLO-World large"]["held"]})]
    rows += [(r["detector"], r) for r in out]
    print("%-52s %-26s %-26s" % ("", "validation (chooses)", "held-out (scored once)"))
    print("%-52s %6s %6s %6s   %6s %6s %6s" % ("detector", "found", "named", "real", "found", "named", "real"))
    for label, r in rows:
        v, h = r["val"], r["held"]
        print("%-52s %5.1f%% %5.1f%% %5.1f%%   %5.1f%% %5.1f%% %5.1f%%" % (
            label[:52], v["found_pct"], v["named_pct"], v["precision_pct"], h["found_pct"], h["named_pct"], h["precision_pct"]))
    print()
    print("held-out, found / named right by road user")
    print("%-52s" % "" + "".join("%15s" % g[:14] for g, _ in ed.GROUPS))
    for label, r in rows:
        print("%-52s" % label[:52] + "".join("%15s" % ("%.0f/%.0f" % (g["found_pct"], g["named_pct"])) for g in r["held"]["groups"].values()))
    json.dump(out, open(os.path.join(FT, "scores.json"), "w", encoding="utf-8"), indent=1)
    print("->", os.path.join(FT, "scores.json"))


if __name__ == "__main__":
    main()
