"""
src/yoloworld_cpu.py  -  YOLO-World of each size on this laptop's CPU: detections for scoring, the
time each photo takes, and weights with the road-user names baked in.

    python -E -P src/yoloworld_cpu.py

The same job as gpu/yoloworld_sizes.py, run here when Colab has no GPU free, and it measures the
number that decides whether the pipeline can use it: seconds per photo on the CPU it runs on.
Writes, in the places the scorers read:
    results/yoloworld_sizes/partial_cpu/yw_<size>.jsonl   the 600 Dhaka-AI validation photos
    results/yoloworld_train/partial_cpu/yw_<size>.jsonl   the 600 held-out training photos
    results/yoloworld_sizes/yolow_pk_<size>.pt        weights with the names baked in (no CLIP needed)
    results/yoloworld_sizes/cpu_seconds.json          seconds per photo, by size
(partial_cpu, so a GPU run bringing its own files home into partial/ never overwrites these.)
One JSON line per photo, written as it is made, so a stopped run resumes where it stopped. The
large size on the validation photos already came from the GPU run (results/open_vocab).
"""

import glob
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import detector_heldout as dh  # noqa: E402
import eval_detector as ed  # noqa: E402
from eval_open_vocab import PROMPTS  # noqa: E402

NAMES = list(PROMPTS)                       # the same names, in the same order, as the GPU runs
SIZES = os.path.join(ed.ROOT, "results", "yoloworld_sizes")
TRAIN = os.path.join(ed.ROOT, "results", "yoloworld_train")
PLAN = [("l", "train"), ("s", "val"), ("s", "train"), ("m", "val"), ("m", "train")]


def run_set(model, size, which, imgs):
    folder = os.path.join(SIZES if which == "val" else TRAIN, "partial_cpu")
    os.makedirs(folder, exist_ok=True)
    jl = os.path.join(folder, "yw_%s.jsonl" % size)
    done = set()
    if os.path.exists(jl):
        for line in open(jl, encoding="utf-8"):
            try:
                done.add(json.loads(line)["img"])
            except ValueError:
                pass
    todo = [p for p in imgs if os.path.basename(p) not in done]
    t = time.time()
    with open(jl, "a", encoding="utf-8") as fh:
        for i, p in enumerate(todo):
            r = model.predict(p, conf=0.05, imgsz=640, verbose=False)[0].boxes
            dets = [[NAMES[int(c)], round(float(s), 4), *[round(float(v), 1) for v in xy]]
                    for c, s, xy in zip(r.cls.tolist(), r.conf.tolist(), r.xyxy.tolist())]
            fh.write(json.dumps({"img": os.path.basename(p), "dets": dets}) + "\n")
            fh.flush()
            if i % 100 == 99:
                print("  %s %s: %d of %d, %.2f s per photo" % (size, which, len(done) + i + 1, len(imgs),
                                                              (time.time() - t) / (i + 1)), flush=True)
    return (time.time() - t) / len(todo) if todo else None


def main():
    from ultralytics import YOLOWorld
    os.makedirs(SIZES, exist_ok=True)
    sets = {"val": sorted(glob.glob(os.path.join(ed.DATA, "images", "val", "*"))), "train": dh.photos()}
    sp = os.path.join(SIZES, "cpu_seconds.json")
    secs = json.load(open(sp, encoding="utf-8")) if os.path.exists(sp) else {}
    models = {}
    for size, which in PLAN:
        if size not in models:
            m = YOLOWorld("yolov8%s-worldv2.pt" % size)
            m.set_classes(NAMES)
            m.save(os.path.join(SIZES, "yolow_pk_%s.pt" % size))
            models[size] = m
        s = run_set(models[size], size, which, sets[which])
        if s is not None:
            secs[size] = round(s, 3)
            json.dump(secs, open(sp, "w", encoding="utf-8"), indent=1)
        print("%s on %s done (%s s per photo)" % (size, which, secs.get(size)), flush=True)


if __name__ == "__main__":
    main()
