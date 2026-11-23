"""
src/detector_precision.py  -  the other half of the detector score: how many boxes are real.

    python -E -P src/detector_precision.py

eval_detector.py and eval_open_vocab.py count how many labelled road users a detector finds. That
count always rises as the confidence threshold falls, so on its own it cannot choose a threshold.
This also counts the boxes that match no labelled object, and tries the merge the first results
point to: the current detector's boxes, plus YOLO-World's boxes where the current one found nothing
(the same rule perception.fuse uses for COCO boxes, overlap below 0.3).

Dhaka-AI does not label every vehicle in a photo (distant and parked ones are often left out), so
some "false" boxes are real vehicles: precision here is a lower bound, the same for every detector.

The current detector's boxes are computed once on this CPU (about 0.9 s a photo) and kept in
results/open_vocab/combined.json. Writes results/open_vocab/precision.json.
"""

import glob
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import eval_detector as ed  # noqa: E402
from eval_open_vocab import PROMPTS  # noqa: E402

RES = os.path.join(ed.ROOT, "results", "open_vocab")
SCORED = set().union(*[m for _, m in ed.GROUPS])        # the labelled classes the recall is over
DROP_IOU = 0.3


def combined_boxes(imgs, cache="combined.json"):
    """The pipeline's current detector (UVH-26 + COCO) on every photo, computed once."""
    p = os.path.join(RES, cache)
    have = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
    todo = [x for x in imgs if os.path.basename(x) not in have]
    if todo:
        import cv2
        run = ed.fused_detector()
        for i, x in enumerate(todo):
            have[os.path.basename(x)] = [[c, round(float(s), 4), *[round(float(v), 1) for v in b]]
                                         for c, s, b in run(cv2.imread(x))]
            if i % 50 == 49 or i == len(todo) - 1:
                json.dump(have, open(p, "w", encoding="utf-8"))
                print("current detector: %d of %d photos" % (len(have), len(imgs)), flush=True)
    return have


def stored(tag, thr):
    d = json.load(open(os.path.join(RES, tag + ".json"), encoding="utf-8"))
    return {k: [[PROMPTS[n], s, x1, y1, x2, y2] for n, s, x1, y1, x2, y2 in v
                if s >= thr and PROMPTS.get(n) not in ("pedestrian", "other")] for k, v in d.items()}


def stored_size(size, thr, folder="yoloworld_sizes", n=600):
    """YOLO-World of one size, from gpu/yoloworld_sizes.py (one JSON line per photo); None if not run."""
    for sub in ("partial", "partial_cpu"):          # the GPU's copy, else the laptop's
        p = os.path.join(ed.ROOT, "results", folder, sub, "yw_%s.jsonl" % size)
        if not os.path.exists(p):
            continue
        d = {}
        for line in open(p, encoding="utf-8"):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            d[r["img"]] = [[PROMPTS[n], sc, x1, y1, x2, y2] for n, sc, x1, y1, x2, y2 in r["dets"]
                           if sc >= thr and PROMPTS.get(n) not in ("pedestrian", "other")]
        if len(d) >= n:
            return d
    return None


def merge(first, second):
    """Every box of `first`, and a box of `second` only where `first` found nothing."""
    out = {}
    for k in set(first) | set(second):
        a, b = first.get(k, []), second.get(k, [])
        if a and b:
            A = np.array([d[2:6] for d in a], float)
            b = [d for d in b if ed.iou(np.array(d[2:6], float), A).max() < DROP_IOU]
        out[k] = a + b
    return out


def relabel(first, second, cls=("three_wheeler",)):
    """merge(first, second), but a box of `first` takes the name `cls` when a box of `second` on the
    same object (overlap 0.5 or more) has that name. UVH-26 names three-wheelers well and YOLO-World
    calls an enclosed CNG a car, so this keeps YOLO-World's boxes and UVH-26's three-wheeler names."""
    out = {}
    for k, boxes in merge(first, second).items():
        b2 = [d for d in second.get(k, []) if d[0] in cls]
        n1 = len(first.get(k, []))
        if b2 and n1:
            B = np.array([d[2:6] for d in b2], float)
            for i in range(n1):
                ov = ed.iou(np.array(boxes[i][2:6], float), B)
                j = int(np.argmax(ov))
                if ov[j] >= 0.5:
                    boxes[i] = [b2[j][0]] + boxes[i][1:]
        out[k] = boxes
    return out


def score(dets, imgs, gts):
    n_gt = found = named = n_det = real = 0
    groups = {g: [0, 0, 0] for g, _ in ed.GROUPS}
    group_of = {m: g for g, ms in ed.GROUPS for m in ms}
    for x in imgs:
        name = os.path.basename(x)
        dd = [d for d in dets.get(name, []) if d[0] not in ("pedestrian", "other")]
        boxes = np.array([d[2:6] for d in dd], float).reshape(-1, 4)
        used = np.zeros(len(dd), bool)
        for raw, box in sorted(gts[name], key=lambda g: -(g[1][2] - g[1][0]) * (g[1][3] - g[1][1])):
            scored = raw in SCORED
            n_gt += scored
            if scored:
                groups[group_of[raw]][0] += 1
            if not len(dd):
                continue
            ov = ed.iou(np.array(box), boxes)
            ov[used] = 0
            k = int(np.argmax(ov))
            if ov[k] < 0.5:
                continue
            used[k] = True
            if scored:
                ok = dd[k][0] == ed.DHAKA_MAP.get(raw)
                found += 1
                named += ok
                groups[group_of[raw]][1] += 1
                groups[group_of[raw]][2] += ok
        n_det += len(dd)
        real += int(used.sum())
    p, r = real / max(n_det, 1), found / max(n_gt, 1)
    return {"found_pct": 100.0 * r, "named_pct": 100.0 * named / max(n_gt, 1),
            "precision_pct": 100.0 * p, "f1": 2 * p * r / max(p + r, 1e-9),
            "boxes": n_det, "boxes_matching_nothing": n_det - real,
            "groups": {g: {"n": v[0], "found_pct": 100.0 * v[1] / max(v[0], 1), "named_pct": 100.0 * v[2] / max(v[0], 1)}
                       for g, v in groups.items()}}


def main():
    from PIL import Image
    imgs = sorted(glob.glob(os.path.join(ed.DATA, "images", "val", "*")))
    gts = {}
    for x in imgs:
        w, h = Image.open(x).size
        gts[os.path.basename(x)] = ed.labels(x, w, h)
    cur = combined_boxes(imgs)
    yw = {t: stored("yoloworld", t) for t in (0.15, 0.20, 0.25, 0.35)}
    gd = {t: stored("gdino", t) for t in (0.25, 0.30)}
    runs = [("current (UVH-26 + COCO)", cur)]
    runs += [("YOLO-World, conf >= %.2f" % t, d) for t, d in yw.items()]
    runs += [("Grounding DINO, conf >= %.2f" % t, d) for t, d in gd.items()]
    runs += [("current + YOLO-World >= %.2f where current found nothing" % t, merge(cur, yw[t])) for t in (0.20, 0.25, 0.35)]
    runs += [("YOLO-World >= 0.25 + current where YOLO-World found nothing", merge(yw[0.25], cur))]
    runs += [("same, three-wheeler names from the current detector (t=%.2f)" % t, relabel(yw[t], cur)) for t in (0.20, 0.25)]
    runs += [("same, three- and two-wheeler names from the current detector (t=0.25)",
              relabel(yw[0.25], cur, ("three_wheeler", "motorcycle")))]
    for size, label in (("s", "small"), ("m", "medium")):          # the sizes a CPU can run
        for t in (0.15, 0.25):
            d = stored_size(size, t)
            if d is not None:
                runs += [("YOLO-World %s, conf >= %.2f" % (label, t), d),
                         ("current + YOLO-World %s >= %.2f where current found nothing" % (label, t), merge(cur, d))]
    out = []
    print("Dhaka-AI validation, %d photos, IoU >= 0.5" % len(imgs))
    print("%-62s %6s %6s %6s %6s %7s" % ("detector", "found", "named", "prec", "F1", "boxes"))
    for label, d in runs:
        s = score(d, imgs, gts)
        s["detector"] = label
        out.append(s)
        print("%-62s %5.1f%% %5.1f%% %5.1f%% %6.3f %7d" % (label, s["found_pct"], s["named_pct"], s["precision_pct"], s["f1"], s["boxes"]))
    print()
    print("found / named right by road user")
    print("%-62s" % "" + "".join("%15s" % g[:14] for g, _ in ed.GROUPS))
    for s in out:
        print("%-62s" % s["detector"][:62] + "".join("%15s" % ("%.0f/%.0f" % (v["found_pct"], v["named_pct"])) for v in s["groups"].values()))
    json.dump(out, open(os.path.join(RES, "precision.json"), "w", encoding="utf-8"), indent=1)
    print("->", os.path.join(RES, "precision.json"))


if __name__ == "__main__":
    main()
