"""
src/pk_pseudo.py  -  pseudo-labels for the extra frames of each half (src/pk_extra_frames.py), from two
teachers that err differently: the fold model trained on that half's labelled frames
(results/finetune/pk<H>/pk<H>_last.pt) and SAM3 (results/sam3/extra_<H>/partial/sam3_x<H>.jsonl).

    python -E -P src/pk_pseudo.py          # -> <scratchpad>/pseudo_A.zip, pseudo_B.zip

A box is kept when
  - both teachers found it (IoU 0.5): the fold model's box and name (it learned the person's labels), or
  - only the fold model found it, at confidence FOLD_ALONE or more, or
  - only SAM3 found it, at score SAM3_ALONE or more (its name moved to the 10 classes).
Everything else is left out, so a guess from one teacher alone needs to be a confident one. The two
"alone" thresholds are measured, not guessed (calibrate(): a box found by one teacher alone must be real
85% of the time on the labelled frames of the same half).
The extra frames of half A only ever train fold A (scored on half B), and the other way round, so
no pseudo-label comes from, or reaches, a video its model is scored on.
"""

import json
import os
import sys
import zipfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import label_tool as L  # noqa: E402
from pk_mixed_data import SP  # noqa: E402
from sam3_merge import iou, plausible, strongest  # noqa: E402

ROOT = os.path.dirname(HERE)
CLASSES = ["car", "bus", "truck", "motorcycle", "bicycle", "cng", "auto_rickshaw", "rickshaw", "human_hauler", "cart"]
SAM3_TO = {"car": 0, "van": 0, "pickup truck": 2, "truck": 2, "bus": 1, "motorcycle": 3, "bicycle": 4,
           "auto rickshaw": 5, "motorcycle rickshaw": 6, "loader rickshaw": 6, "cycle rickshaw": 7,
           "donkey cart": 9, "tractor": 2, "handcart": 9}
FOLD_MIN, FOLD_ALONE, SAM3_MIN, SAM3_ALONE = 0.15, 0.45, 0.4, 0.6


def fold_boxes(h, names):
    import cv2
    from ultralytics import YOLO
    cache = os.path.join(ROOT, "results", "pk_folds", "extra_%s_fold.json" % h)
    if os.path.exists(cache):
        return json.load(open(cache, encoding="utf-8"))
    m = YOLO(os.path.join(ROOT, "results", "finetune", "pk" + h, "pk%s_last.pt" % h))
    out = {}
    for n in names:
        b = m.predict(cv2.imread(os.path.join(L.LAB, "extra", n)), conf=FOLD_MIN, imgsz=1024, augment=True, verbose=False)[0].boxes
        out[n] = [[int(c), round(float(s), 4), *[round(float(v), 1) for v in xy]]
                  for c, s, xy in zip(b.cls.tolist(), b.conf.tolist(), b.xyxy.tolist())]
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    json.dump(out, open(cache, "w", encoding="utf-8"))
    return out


def sam3_boxes(h):
    p = os.path.join(ROOT, "results", "sam3", "extra_" + h, "partial", "sam3_x%s.jsonl" % h)
    out = {}
    if os.path.exists(p):
        for line in open(p, encoding="utf-8"):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            out[r["img"]] = [[SAM3_TO[d[0]], d[1], *d[2:6]] for d in strongest([d for d in r["dets"] if d[1] >= SAM3_MIN])
                             if d[0] in SAM3_TO and plausible(d[2:6])]
    return out


COMMON = {0: "car", 1: "bus", 2: "truck", 3: "motorcycle", 4: "bicycle", 5: "three_wheeler", 6: "three_wheeler",
          7: "three_wheeler", 8: "other", 9: "other"}
BAND = 0.10                       # a box this close to a threshold, either side, goes to review
REVIEW = os.path.join(L.LAB, "pseudo_review.json")      # {id: a class name, "no" (not a vehicle), or "ok"}


def fuse(fb, sb):
    """Both teachers' boxes on one frame -> candidates: class, box, why, keep, and a reason to review."""
    cands, used = [], np.zeros(len(sb), bool)
    sboxes = np.array([s[2:6] for s in sb], float).reshape(-1, 4)
    for c, conf, *box in sorted(fb, key=lambda d: -d[1]):
        ov = iou(np.array(box, float), sboxes)
        if len(ov):
            ov[used] = 0
        k = int(np.argmax(ov)) if len(ov) else -1
        if k >= 0 and ov[k] >= 0.5:
            used[k] = True
            sc = sb[k][0]
            why = None if COMMON[c] == COMMON[sc] else "F %s / S %s" % (CLASSES[c][:6], CLASSES[sc][:6])
            cands.append(dict(c=c, box=box, why="both", keep=True, review=why))
        else:
            near = abs(conf - FOLD_ALONE) < BAND
            cands.append(dict(c=c, box=box, why="fold", keep=conf >= FOLD_ALONE,
                              review="F%.2f %s" % (conf, CLASSES[c][:7]) if near else None))
    for i, (c, sc, *box) in enumerate(sb):
        if used[i]:
            continue
        have = np.array([k["box"] for k in cands if k["keep"]], float).reshape(-1, 4)
        if len(have) and iou(np.array(box, float), have).max() >= 0.5:
            continue
        near = abs(sc - SAM3_ALONE) < BAND
        cands.append(dict(c=c, box=box, why="sam3", keep=sc >= SAM3_ALONE,
                          review="S%.2f %s" % (sc, CLASSES[c][:7]) if near else None))
    return cands


def calibrate(h, want=0.85):
    """Thresholds for the pseudo-labels of half h, from half h's own labelled frames (its training data):
    there the OTHER fold's model and SAM3 are each scored, box by box, and the lowest confidence at which
    a box that only one of them found is real at least `want` of the time is chosen. Half h's model is
    not used here (it trained on these frames), and the frames of the half its fold is scored on are
    never read."""
    import eval_pk as E
    from pk_mixed_data import half
    frames = E.truth()
    props = L.load_props()
    frames = {n: g for n, g in frames.items() if half(props[n]["video"]) == h}
    fd = json.load(open(os.path.join(ROOT, "results", "pk_folds", "pk_dets_1024.json"), encoding="utf-8"))
    base = json.load(open(os.path.join(ROOT, "results", "pk_folds", "baselines_dets.json"), encoding="utf-8"))
    s3 = base.get("SAM3, score >= 0.5 (zero-shot)", {})
    alone = {"fold": [], "sam3": []}                       # (confidence, real?) of boxes one teacher found alone
    for n, gt in frames.items():
        g = np.array([b for _, b in gt], float).reshape(-1, 4)           # any road user counts as real
        a = [d for d in fd.get(n, []) if d[1] >= FOLD_MIN]
        b = [d for d in s3.get(n, []) if d[1] >= SAM3_MIN]
        ab = np.array([d[2:6] for d in a], float).reshape(-1, 4)
        bb = np.array([d[2:6] for d in b], float).reshape(-1, 4)
        for d, other, key in [(d, bb, "fold") for d in a] + [(d, ab, "sam3") for d in b]:
            if len(other) and iou(np.array(d[2:6], float), other).max() >= 0.5:
                continue
            alone[key].append((d[1], bool(len(g) and iou(np.array(d[2:6], float), g).max() >= 0.5)))
    out = {}
    for key, lo in (("fold", FOLD_MIN), ("sam3", SAM3_MIN)):
        rows = sorted(alone[key])
        pick = None
        for t in [round(x, 2) for x in np.arange(lo, 0.96, 0.05)]:
            r = [ok for c, ok in rows if c >= t]
            if len(r) >= 5 and np.mean(r) >= want:
                pick = t
                break
        out[key] = pick if pick is not None else 0.95
        print("  half %s, %s alone: %d boxes, threshold %.2f (real %s)" % (
            h, key, len(rows), out[key], "%.0f%%" % (100 * np.mean([ok for c, ok in rows if c >= out[key]]))
            if any(c >= out[key] for c, _ in rows) else "-"))
    return out


def sam3_only(thr=0.5):
    """Pseudo-labels from SAM3 alone: its strongest box per object at score thr or more, not a sliver,
    people left out. Round 1 showed why the fold models are not used as teachers: on videos they had
    not seen they found 56% of the vehicles a person labelled, SAM3 80% (score 0.5, which is also where
    its F1 peaks on the labelled frames, 0.800)."""
    idx = json.load(open(os.path.join(L.LAB, "extra.json"), encoding="utf-8"))
    for h in "AB":
        names = sorted(n for n, v in idx.items() if v["half"] == h)
        sb = sam3_boxes(h)
        z = os.path.join(SP, "pseudo_%s.zip" % h)
        n_box, missing = 0, 0
        with zipfile.ZipFile(z, "w", zipfile.ZIP_STORED) as f:
            for n in names:
                if n not in sb:
                    missing += 1
                    continue
                w, hh = idx[n]["w"], idx[n]["h"]
                rows = ["%d %.6f %.6f %.6f %.6f" % (c, (x1 + x2) / 2 / w, (y1 + y2) / 2 / hh, (x2 - x1) / w, (y2 - y1) / hh)
                        for c, s, x1, y1, x2, y2 in sb[n] if s >= thr]
                n_box += len(rows)
                f.write(os.path.join(L.LAB, "extra", n), "images/" + n)
                f.writestr("labels/" + n.rsplit(".", 1)[0] + ".txt", "\n".join(rows) + ("\n" if rows else ""))
        print("pseudo_%s.zip: %d frames, %d SAM3 boxes at %.2f or more%s" % (
            h, len(names) - missing, n_box, thr, " (%d frames not yet boxed by SAM3, left out)" % missing if missing else ""))


def main():
    global FOLD_ALONE, SAM3_ALONE
    idx = json.load(open(os.path.join(L.LAB, "extra.json"), encoding="utf-8"))
    fixes = json.load(open(REVIEW, encoding="utf-8")) if os.path.exists(REVIEW) else {}
    for h in "AB":
        names = sorted(n for n, v in idx.items() if v["half"] == h)
        t = calibrate(h)
        FOLD_ALONE, SAM3_ALONE = t["fold"], t["sam3"]
        fb, sb = fold_boxes(h, names), sam3_boxes(h)
        if len(sb) < len(names):
            print("half %s: SAM3 has %d of %d frames; the rest use the fold model alone" % (h, len(sb), len(names)))
        z = os.path.join(SP, "pseudo_%s.zip" % h)
        tally = {"both": 0, "fold": 0, "sam3": 0}
        review, fixed = [], 0
        with zipfile.ZipFile(z, "w", zipfile.ZIP_STORED) as f:
            for n in names:
                w, hh = idx[n]["w"], idx[n]["h"]
                rows = []
                for k, cd in enumerate(fuse(fb.get(n, []), sb.get(n, []))):
                    rid = "%s:%s:%d" % (h, n, k)
                    if cd["review"]:
                        review.append({"id": rid, "img": os.path.join(L.LAB, "extra", n), "box": cd["box"], "say": cd["review"]})
                    fx = fixes.get(rid)
                    if fx:
                        fixed += 1
                        if fx == "no":
                            continue
                        if fx != "ok":
                            cd["c"] = CLASSES.index(fx)
                        cd["keep"] = True
                    if not cd["keep"]:
                        continue
                    tally[cd["why"]] += 1
                    x1, y1, x2, y2 = cd["box"]
                    rows.append("%d %.6f %.6f %.6f %.6f" % (cd["c"], (x1 + x2) / 2 / w, (y1 + y2) / 2 / hh, (x2 - x1) / w, (y2 - y1) / hh))
                f.write(os.path.join(L.LAB, "extra", n), "images/" + n)
                f.writestr("labels/" + n.rsplit(".", 1)[0] + ".txt", "\n".join(rows) + ("\n" if rows else ""))
        json.dump(review, open(os.path.join(ROOT, "results", "pk_folds", "review_%s.json" % h), "w", encoding="utf-8"), indent=0)
        print("pseudo_%s.zip: %d frames, %d boxes (both teachers %d, fold model alone %d, SAM3 alone %d); "
              "%d to review, %d reviewed" % (h, len(names), sum(tally.values()), tally["both"], tally["fold"], tally["sam3"],
                                             len(review), fixed))


if __name__ == "__main__":
    sam3_only() if "--sam3-only" in sys.argv else main()
