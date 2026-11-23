"""
src/eval_folds.py  -  the two-fold score on Pakistani video: every finished frame is scored by a model
that never saw its video.

    python -E -P src/eval_folds.py                 # fold models results/finetune/pkA, pkB
    python -E -P src/eval_folds.py --tag pk2 --tta # another pair of runs, with test-time augmentation

Fold A's model (trained on the half-A videos, gpu/finetune_pk.py) scores the half-B frames and fold B's
scores half A, so each frame is scored once by a model that never saw its video. The confidence
threshold for one half is the one that gave the best F1 on the OTHER half (cross-fitting), so no frame
helps choose the threshold it is scored with. The zero-shot detectors (current, YOLO-World merge,
SAM3) are scored on the same frames for comparison; they choose nothing.

Scoring is eval_pk.score: found (IoU 0.5), named right at the common level, the share of boxes that
are real, F1. Results -> results/pk_folds/<tag>.json; detections are cached beside them.
"""

import argparse
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import eval_pk as E  # noqa: E402
import label_tool as L  # noqa: E402
from pk_mixed_data import half  # noqa: E402

ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "results", "pk_folds")
GRID = [round(x, 2) for x in np.arange(0.05, 0.71, 0.05)]


def fold_dets(tag, imgsz, tta, frames, halves):
    """Every box at confidence 0.05 or more, from the fold model that never saw the frame's video."""
    import cv2
    from ultralytics import YOLO
    cache = os.path.join(OUT, "%s_dets_%d%s.json" % (tag, imgsz, "_tta" if tta else ""))
    if os.path.exists(cache):
        return json.load(open(cache, encoding="utf-8")), None
    w = {"B": os.path.join(ROOT, "results", "finetune", tag + "A", tag + "A_last.pt"),
         "A": os.path.join(ROOT, "results", "finetune", tag + "B", tag + "B_last.pt")}
    models = {h: YOLO(p) for h, p in w.items()}
    dets, t = {}, time.time()
    for name in frames:
        m = models[halves[name]]
        b = m.predict(cv2.imread(os.path.join(L.LAB, "frames", name)), conf=0.05, imgsz=imgsz, augment=tta, verbose=False)[0].boxes
        dets[name] = [[E.FT_COMMON[m.names[int(c)]], round(float(s), 4), *[round(float(v), 1) for v in xy]]
                      for c, s, xy in zip(b.cls.tolist(), b.conf.tolist(), b.xyxy.tolist())]
    secs = (time.time() - t) / max(len(frames), 1)
    json.dump(dets, open(cache, "w", encoding="utf-8"))
    return dets, secs


def baselines(frames):
    cache = os.path.join(OUT, "baselines_dets.json")
    if os.path.exists(cache):
        return json.load(open(cache, encoding="utf-8"))
    dets, secs = E.run_detectors(frames, os.path.join(ROOT, "data", "samples", "ft_dhaka_s.pt"))
    s3 = E.sam3_dets(frames)
    if s3:
        dets["SAM3, score >= 0.5 (zero-shot)"] = s3
    json.dump(dets, open(cache, "w", encoding="utf-8"))
    return dets


def above(dets, thr):
    return {k: [d for d in v if d[1] >= thr] for k, v in dets.items()}


def sam3_raw(frames):
    """SAM3's boxes on the labelling frames at score 0.25 or more, strongest per object, common classes."""
    from eval_sam3 import TO_COMMON as S3
    from sam3_merge import strongest
    raw = {}
    for line in open(os.path.join(ROOT, "results", "sam3", "partial", "sam3_pk.jsonl"), encoding="utf-8"):
        try:
            r = json.loads(line)
            raw[r["img"]] = r["dets"]
        except ValueError:
            pass
    return {f: [[S3[n], s, *b] for n, s, *b in strongest([d for d in raw.get(f, []) if d[1] >= 0.25])] for f in frames}


def ensemble(s3, fd, ts, ty, gap=0.3, rename=False):
    """SAM3 at ts or more, plus the fine-tuned model's boxes at ty or more where SAM3 found nothing. With
    rename, a SAM3 box takes the fine-tuned model's name where one of its boxes (any confidence from 0.25)
    covers the same object (IoU 0.5): the model learned the person's names, SAM3 only reads a prompt."""
    out = {}
    for n in set(s3) | set(fd):
        a = [list(d) for d in s3.get(n, []) if d[1] >= ts]
        boxes = np.array([d[2:6] for d in a], float).reshape(-1, 4)
        f = fd.get(n, [])
        if rename and f:
            fb = np.array([d[2:6] for d in f], float).reshape(-1, 4)
            for d in a:
                ov = E.dp.ed.iou(np.array(d[2:6], float), fb)
                k = int(np.argmax(ov))
                if ov[k] >= 0.5 and f[k][1] >= 0.25:
                    d[0] = f[k][0]
        out[n] = a + [d for d in f if d[1] >= ty and (not len(boxes) or E.dp.ed.iou(np.array(d[2:6], float), boxes).max() < gap)]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="pk")
    ap.add_argument("--imgsz", type=int, default=1024)
    ap.add_argument("--tta", action="store_true")
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    frames = E.truth()
    props = L.load_props()
    halves = {n: half(props[n]["video"]) for n in frames}
    part = {h: {n: g for n, g in frames.items() if halves[n] == h} for h in "AB"}
    n_veh = {h: sum(1 for g in part[h].values() for lab, _ in g if E.TO_COMMON.get(lab)) for h in "AB"}
    print("%d frames: half A %d (%d vehicles), half B %d (%d vehicles)" % (len(frames), len(part["A"]), n_veh["A"],
                                                                          len(part["B"]), n_veh["B"]))
    rows = []

    def show(name, d, note=""):
        s = E.score(d, frames)
        sa, sb = E.score(d, part["A"]), E.score(d, part["B"])
        s.update(detector=name, note=note, half_A=sa, half_B=sb)
        rows.append(s)
        print("%-44s %5.1f%% %5.1f%% %5.1f%% %6.3f   A %5.1f/%5.1f  B %5.1f/%5.1f  %s" % (
            name[:44], s["found_pct"], s["named_pct"], s["precision_pct"], s["f1"],
            sa["found_pct"], sa["named_pct"], sb["found_pct"], sb["named_pct"], note))

    print("%-44s %6s %6s %6s %6s   %s" % ("detector (all frames, never seen)", "found", "named", "real", "F1",
                                         "found/named per half"))
    for name, d in baselines(frames).items():
        show(name, d)
    fd, secs = fold_dets(a.tag, a.imgsz, a.tta, frames, halves)
    curve = {h: {t: E.score(above(fd, t), part[h])["f1"] for t in GRID} for h in "AB"}
    thr = {"A": max(GRID, key=lambda t: curve["B"][t]), "B": max(GRID, key=lambda t: curve["A"][t])}
    cross = {n: [d for d in v if d[1] >= thr[halves[n]]] for n, v in fd.items()}
    label = "fine-tuned on Pakistani frames (%s%s, %d)" % (a.tag, " TTA" if a.tta else "", a.imgsz)
    show(label, cross, "threshold A %.2f, B %.2f (each chosen on the other half)" % (thr["A"], thr["B"]))
    show(label + " @0.25", above(fd, 0.25), "fixed threshold 0.25")
    # SAM3 alone and SAM3 + the fine-tuned model, thresholds cross-fitted the same way
    s3 = sam3_raw(frames)
    TS = [0.25, 0.3, 0.35, 0.4, 0.45, 0.5, 0.55, 0.6]
    c3 = {h: {t: E.score(above(s3, t), part[h])["f1"] for t in TS} for h in "AB"}
    t3 = {"A": max(TS, key=lambda t: c3["B"][t]), "B": max(TS, key=lambda t: c3["A"][t])}
    show("SAM3 alone, threshold cross-fitted", {n: [d for d in v if d[1] >= t3[halves[n]]] for n, v in s3.items()},
         "threshold A %.2f, B %.2f" % (t3["A"], t3["B"]))
    TY = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7]
    ce = {h: {(ts, ty): E.score(ensemble({n: s3[n] for n in part[h]}, {n: fd.get(n, []) for n in part[h]}, ts, ty), part[h])["f1"]
              for ts in TS for ty in TY} for h in "AB"}
    te = {"A": max(ce["B"], key=ce["B"].get), "B": max(ce["A"], key=ce["A"].get)}
    ens = {}
    for h in "AB":
        ens.update(ensemble({n: s3[n] for n in part[h]}, {n: fd.get(n, []) for n in part[h]}, *te[h]))
    show("SAM3 + fine-tuned (%s) where SAM3 found nothing" % a.tag, ens,
         "SAM3/model thresholds A %.2f/%.2f, B %.2f/%.2f" % (te["A"] + te["B"]))
    cr = {h: {(ts, ty): E.score(ensemble({n: s3[n] for n in part[h]}, {n: fd.get(n, []) for n in part[h]}, ts, ty, rename=True),
                                 part[h])["f1"] for ts in TS for ty in TY} for h in "AB"}
    tr = {"A": max(cr["B"], key=cr["B"].get), "B": max(cr["A"], key=cr["A"].get)}
    ens2 = {}
    for h in "AB":
        ens2.update(ensemble({n: s3[n] for n in part[h]}, {n: fd.get(n, []) for n in part[h]}, *tr[h], rename=True))
    show("  ... and names from the fine-tuned model", ens2,
         "SAM3/model thresholds A %.2f/%.2f, B %.2f/%.2f" % (tr["A"] + tr["B"]))
    print()
    best = rows[-5]
    print("%-44s" % "found / named right" + "".join("%17s" % g[:16] for g in E.GROUP.values()))
    print("%-44s" % "(vehicles labelled)" + "".join("%17d" % v["n"] for v in best["groups"].values()))
    for s in rows:
        print("%-44s" % s["detector"][:44] + "".join("%17s" % ("%.0f/%.0f" % (v["found_pct"], v["named_pct"])) for v in s["groups"].values()))
    json.dump({"tag": a.tag, "imgsz": a.imgsz, "tta": a.tta, "frames": len(frames), "vehicles": n_veh,
               "thresholds": thr, "f1_curves": curve, "cpu_s_per_frame": secs, "rows": rows},
              open(os.path.join(OUT, "%s_%d%s.json" % (a.tag, a.imgsz, "_tta" if a.tta else "")), "w", encoding="utf-8"), indent=1)


if __name__ == "__main__":
    main()
