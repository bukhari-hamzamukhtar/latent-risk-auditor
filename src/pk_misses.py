"""
src/pk_misses.py  -  what the fold models still miss on Pakistani video, and what an ensemble adds.

    python -E -P src/pk_misses.py [--tag pk]

Reads the cross-fitted detections eval_folds.py cached (results/pk_folds/<tag>_dets_1024.json) and the
thresholds it chose. Prints the missed vehicles by size and class, the found rate when every box is
allowed (the ceiling a threshold can reach), and two ensembles with the zero-shot detectors: a box from
the YOLO-World merge or SAM3 is added only where the fine-tuned model found nothing (IoU below 0.3).
"""

import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import eval_pk as E  # noqa: E402
import label_tool as L  # noqa: E402
from pk_mixed_data import half  # noqa: E402

ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "results", "pk_folds")


def add_where_empty(first, second, thr, gap=0.3):
    out = {}
    for n, d in first.items():
        keep = list(d)
        boxes = np.array([x[2:6] for x in d], float).reshape(-1, 4)
        for x in second.get(n, []):
            if x[1] < thr:
                continue
            if not len(boxes) or E.dp.ed.iou(np.array(x[2:6], float), boxes).max() < gap:
                keep.append(x)
        out[n] = keep
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="pk")
    ap.add_argument("--suffix", default="1024")
    a = ap.parse_args()
    frames = E.truth()
    props = L.load_props()
    halves = {n: half(props[n]["video"]) for n in frames}
    fd = json.load(open(os.path.join(OUT, "%s_dets_%s.json" % (a.tag, a.suffix)), encoding="utf-8"))
    res = json.load(open(os.path.join(OUT, "%s_%s.json" % (a.tag, a.suffix)), encoding="utf-8"))
    thr = res["thresholds"]
    cross = {n: [d for d in v if d[1] >= thr[halves[n]]] for n, v in fd.items()}
    s = E.score(cross, frames)
    print("fine-tuned, cross-fitted: found %.1f named %.1f real %.1f F1 %.3f" % (s["found_pct"], s["named_pct"], s["precision_pct"], s["f1"]))
    s0 = E.score(fd, frames)
    print("every box >= 0.05 (ceiling of any threshold): found %.1f named %.1f real %.1f" % (s0["found_pct"], s0["named_pct"], s0["precision_pct"]))

    # misses by size and class
    sizes, missed = [], []
    for n, gt in frames.items():
        dd = cross.get(n, [])
        boxes = np.array([d[2:6] for d in dd], float).reshape(-1, 4)
        for lab, box in gt:
            c = E.TO_COMMON.get(lab)
            if not c:
                continue
            side = min(box[2] - box[0], box[3] - box[1])
            hit = len(boxes) and E.dp.ed.iou(np.array(box, float), boxes).max() >= 0.5
            near = len(boxes) and E.dp.ed.iou(np.array(box, float), boxes).max() >= 0.3
            sizes.append(side)
            missed.append((c, side, bool(hit), bool(near), n))
    print("\nvehicles by smaller side, found share (any name)")
    for lo, hi in ((0, 16), (16, 24), (24, 40), (40, 80), (80, 1e9)):
        g = [m for m in missed if lo <= m[1] < hi]
        if g:
            print("  %4.0f-%-6s px: %4d vehicles, found %5.1f%%, a box within IoU 0.3-0.5 for %d of the misses" % (
                lo, "" if hi > 1e8 else "%.0f" % hi, len(g), 100 * np.mean([m[2] for m in g]), sum(1 for m in g if not m[2] and m[3])))
    print("\nmisses by class")
    for c in E.GROUP:
        g = [m for m in missed if m[0] == c]
        if g:
            print("  %-14s %4d labelled, %3d missed (%.0f%%)" % (c, len(g), sum(1 for m in g if not m[2]), 100 * np.mean([not m[2] for m in g])))
    worst = {}
    for m in missed:
        if not m[2]:
            worst[m[4]] = worst.get(m[4], 0) + 1
    print("\nframes with the most misses:", sorted(worst.items(), key=lambda x: -x[1])[:8])

    base = json.load(open(os.path.join(OUT, "baselines_dets.json"), encoding="utf-8"))
    yw = [k for k in base if k.startswith("YOLO-World")][0]
    print()
    cur = "current (UVH-26 + COCO)"
    for name, other, t in ((yw, base[yw], 0.25), (cur, base.get(cur, {}), 0.25),
                           ("SAM3", base.get("SAM3, score >= 0.5 (zero-shot)", {}), 0.5),
                           ("SAM3 >= 0.7", base.get("SAM3, score >= 0.5 (zero-shot)", {}), 0.7)):
        if not other:
            continue
        ens = add_where_empty(cross, other, t)
        s = E.score(ens, frames)
        print("fine-tuned + %-26s found %.1f named %.1f real %.1f F1 %.3f" % (name, s["found_pct"], s["named_pct"], s["precision_pct"], s["f1"]))


if __name__ == "__main__":
    main()
