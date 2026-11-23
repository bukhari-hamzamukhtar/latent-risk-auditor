"""
src/time_yoloworld_cpu.py  -  how fast does each YOLO-World size run on this laptop's CPU?

    python -E -P src/time_yoloworld_cpu.py

Loads the weights with the road-user names baked in (results/yoloworld_sizes/yolow_pk_<size>.pt,
made by gpu/yoloworld_sizes.py), so no text model is needed, and times 30 Dhaka photos per size
after 3 warm-up photos. The current detector (UVH-26 + COCO) is timed the same way, on the same
photos, in the same run, so the comparison is fair. Run it with nothing else busy on the CPU.
"""

import glob
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import eval_detector as ed  # noqa: E402

N, WARM = 30, 3


def main():
    import cv2
    from ultralytics import YOLO
    imgs = sorted(glob.glob(os.path.join(ed.DATA, "images", "val", "*")))[: N + WARM]
    frames = [cv2.imread(p) for p in imgs]
    out = {}
    runs = [("current (UVH-26 + COCO)", ed.fused_detector())]
    for size in ("s", "m", "l"):
        w = os.path.join(ed.ROOT, "results", "yoloworld_sizes", "yolow_pk_%s.pt" % size)
        if os.path.exists(w):
            m = YOLO(w)
            runs.append(("YOLO-World %s" % size, lambda img, m=m: m.predict(img, conf=0.15, imgsz=640, verbose=False)))
    for label, fn in runs:
        for f in frames[:WARM]:
            fn(f)
        t = time.time()
        for f in frames[WARM:]:
            fn(f)
        out[label] = round((time.time() - t) / N, 3)
        print("%-28s %.3f s per photo" % (label, out[label]), flush=True)
    json.dump(out, open(os.path.join(ed.ROOT, "results", "yoloworld_sizes", "cpu_seconds.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
