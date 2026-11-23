"""
gpu/finetune_dhaka.py  -  on a Kaggle (or Colab) GPU: fine-tune a YOLO11 detector on Dhaka-AI's
labelled street photos, so it learns South Asian road users instead of guessing them.

Every detector tried so far was zero-shot: none had seen one labelled South Asian photo, and the
best merge found 58% of road users. This trains on them. The split is fixed and written down:
    fit   1,790 Dhaka-AI training photos (all of them except the held-out 600)
    val   the 600 Dhaka-AI validation photos: picks the best epoch, and the confidence threshold
    held  600 Dhaka-AI training photos drawn once with seed 0 (results/open_vocab/heldout_photos.txt):
          never trained on, never used to choose anything, scored once at the end
Classes (10): car, bus, truck, motorcycle, bicycle, cng, auto_rickshaw, rickshaw (pedal),
human_hauler, cart. The three rickshaw kinds stay apart because they move differently.

Settings come from the constants a builder puts above this text (gpu/kaggle_finetune.py):
TAG, BASE ("uvh" = the UVH-26 YOLO11s shipped in the dataset, or an Ultralytics name such as
"yolo11m.pt"), EPOCHS, IMGSZ, BATCH. Writes to /kaggle/working (or OUT):
    <TAG>_best.pt, <TAG>_results.csv, <TAG>_val.jsonl, <TAG>_held.jsonl, <TAG>_summary.json
The .jsonl files hold every box at confidence 0.05 or more, one photo per line, in the format
src/detector_precision.py scores.
"""

import glob
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile

T0 = time.time()
TAG = globals().get("TAG", os.environ.get("TAG", "s"))
BASE = globals().get("BASE", os.environ.get("BASE", "uvh"))
EPOCHS = int(globals().get("EPOCHS", os.environ.get("EPOCHS", 60)))
IMGSZ = int(globals().get("IMGSZ", os.environ.get("IMGSZ", 1024)))
BATCH = int(globals().get("BATCH", os.environ.get("BATCH", 16)))
OUT = os.environ.get("OUT", "/kaggle/working")
os.makedirs(OUT, exist_ok=True)


def log(*a):
    print("[%6.0f s]" % (time.time() - T0), *a, flush=True)


def progress(stage, **kw):
    json.dump(dict(stage=stage, seconds=round(time.time() - T0), **kw), open(os.path.join(OUT, "progress.json"), "w"))


progress("starting")
subprocess.run("nvidia-smi --query-gpu=name,memory.total --format=csv", shell=True)
held_list = (glob.glob("/kaggle/input/**/heldout_photos.txt", recursive=True)
             or glob.glob("/content/ftdata/heldout_photos.txt") or glob.glob("/content/**/heldout_photos.txt", recursive=True))
IN = os.path.dirname(held_list[0])
log("input at", IN, sorted(os.listdir(IN)))
# Ultralytics: from the wheels shipped beside the data when there is no internet (a Kaggle account
# without phone verification), from PyPI otherwise
wheels = os.path.join(IN, "wheels") if os.path.isdir(os.path.join(IN, "wheels")) else IN
try:
    import ultralytics  # noqa: F401
except ImportError:
    if glob.glob(os.path.join(wheels, "ultralytics-*.whl")):
        subprocess.run([sys.executable, "-m", "pip", "-q", "install", "--no-index", "--no-deps", "--find-links", wheels,
                        "ultralytics", "ultralytics-thop", "polars", "polars-runtime-32"], check=False)
        subprocess.run([sys.executable, "-m", "pip", "-q", "install", "--no-index", "--no-deps", "--find-links", wheels,
                        "ultralytics", "ultralytics-thop"], check=True)
    else:
        subprocess.run([sys.executable, "-m", "pip", "-q", "install", "ultralytics"], check=True)
# offline helpers: the starting weights, the 'yolo11n.pt' Ultralytics' AMP check loads, its font
os.chdir("/tmp")
for f in ("yolo11n.pt", "yolo11s.pt", "yolo11m.pt"):
    if os.path.exists(os.path.join(IN, f)) and not os.path.exists(os.path.join("/tmp", f)):
        shutil.copy(os.path.join(IN, f), os.path.join("/tmp", f))
if os.path.exists(os.path.join(IN, "Arial.ttf")):
    for d in (os.path.expanduser("~/.config/Ultralytics"), "/root/.config/Ultralytics"):
        os.makedirs(d, exist_ok=True)
        shutil.copy(os.path.join(IN, "Arial.ttf"), os.path.join(d, "Arial.ttf"))

# ---------------------------------------------------------------- the data
SRC = "/tmp/dhaka"
if os.path.exists(os.path.join(IN, "dhaka.zip")):
    if not os.path.isdir(SRC):
        zipfile.ZipFile(os.path.join(IN, "dhaka.zip")).extractall(SRC)
else:                                               # Kaggle may have unpacked the zip itself
    SRC = os.path.dirname(os.path.dirname(glob.glob(IN + "/**/images/train", recursive=True)[0]))
log("photos at", SRC)

DHAKA = ["ambulance", "auto rickshaw", "bicycle", "bus", "car", "garbagevan", "human hauler", "minibus",
         "minivan", "motorbike", "pickup", "army vehicle", "policecar", "rickshaw", "scooter", "suv", "taxi",
         "three wheelers (CNG)", "truck", "van", "wheelbarrow"]
CLASSES = ["car", "bus", "truck", "motorcycle", "bicycle", "cng", "auto_rickshaw", "rickshaw", "human_hauler", "cart"]
TO = {"ambulance": 0, "auto rickshaw": 6, "bicycle": 4, "bus": 1, "car": 0, "garbagevan": 2, "human hauler": 8,
      "minibus": 1, "minivan": 0, "motorbike": 3, "pickup": 2, "army vehicle": 2, "policecar": 0, "rickshaw": 7,
      "scooter": 3, "suv": 0, "taxi": 0, "three wheelers (CNG)": 5, "truck": 2, "van": 0, "wheelbarrow": 9}
held = set(n for n in open(held_list[0], encoding="utf-8").read().splitlines() if n.strip())
DS = "/tmp/ds"
count = {}
for src, dst, keep in (("train", "fit", lambda n: n not in held), ("train", "held", lambda n: n in held),
                       ("val", "val", lambda n: True)):
    os.makedirs(os.path.join(DS, "images", dst), exist_ok=True)
    os.makedirs(os.path.join(DS, "labels", dst), exist_ok=True)
    n_img = 0
    for p in sorted(glob.glob(os.path.join(SRC, "images", src, "*"))):
        name = os.path.basename(p)
        if not keep(name):
            continue
        shutil.copy(p, os.path.join(DS, "images", dst, name))
        stem = name.rsplit(".", 1)[0]
        lab = os.path.join(SRC, "labels", src, stem + ".txt")
        rows = []
        if os.path.exists(lab):
            for line in open(lab, encoding="utf-8"):
                q = line.split()
                if len(q) == 5:
                    rows.append("%d %s" % (TO[DHAKA[int(q[0])]], " ".join(q[1:])))
        open(os.path.join(DS, "labels", dst, stem + ".txt"), "w").write("\n".join(rows) + ("\n" if rows else ""))
        n_img += 1
    count[dst] = n_img
log("photos per split", count)
assert count.get("held") == len(held), "the held-out list does not match the photos"
# Pakistani frames labelled in src/label_tool.py (pk_train.zip: images/ and labels/ in the same 10 classes),
# repeated PK_REPEAT times in the training list so 1,790 Dhaka photos do not drown them
train = "images/fit"
pkz = os.path.join(IN, "pk_train.zip")
# Kaggle unpacks a .zip in a dataset by itself, so the frames may arrive as a folder holding images/ and labels/
pkd = [os.path.dirname(d) for d in glob.glob(IN + "/**/labels", recursive=True)
       if "pk_train" in d and os.path.isdir(os.path.join(os.path.dirname(d), "images"))]
if os.path.exists(pkz) or pkd:
    if os.path.exists(pkz):
        zipfile.ZipFile(pkz).extractall(os.path.join(DS, "pk"))
    else:
        shutil.copytree(pkd[0], os.path.join(DS, "pk"))
    os.rename(os.path.join(DS, "pk", "images"), os.path.join(DS, "images", "pk"))
    os.rename(os.path.join(DS, "pk", "labels"), os.path.join(DS, "labels", "pk"))
    pk = sorted(glob.glob(os.path.join(DS, "images", "pk", "*")))
    rep = int(globals().get("PK_REPEAT", os.environ.get("PK_REPEAT", 8)))
    fit = sorted(glob.glob(os.path.join(DS, "images", "fit", "*")))
    open(os.path.join(DS, "train.txt"), "w").write("\n".join(fit + pk * rep) + "\n")
    train = "train.txt"
    count["pk"] = len(pk)
    log("Pakistani frames: %d, each repeated %d times" % (len(pk), rep))
yaml = os.path.join(DS, "data.yaml")
open(yaml, "w").write("path: %s\ntrain: %s\nval: images/val\nnames:\n%s" % (
    DS, train, "".join("  %d: %s\n" % (i, c) for i, c in enumerate(CLASSES))))

# ---------------------------------------------------------------- train
import torch  # noqa: E402
from ultralytics import YOLO  # noqa: E402
log("GPUs:", [torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())])
# Starting from the UVH-26 weights gave a NaN loss from the very first step on a Colab T4
# (2026-11-23; Ultralytics stopped after 4 epochs of NaN), while COCO's YOLO11m trained normally;
# so the small model starts from COCO's YOLO11s, the same as the medium one starts from COCO's.
if BASE == "uvh":
    BASE = "yolo11s.pt"
base = os.path.join(IN, BASE) if os.path.exists(os.path.join(IN, BASE)) else BASE    # weights shipped with the data
model = YOLO(base)


def epoch_done(trainer):
    """After every epoch: the scores so far, and where the run is, where a runner can copy them home."""
    try:
        shutil.copy(trainer.csv, os.path.join(OUT, "%s_results.csv" % TAG))
    except (OSError, AttributeError):
        pass
    m = {k: round(float(v), 4) for k, v in (trainer.metrics or {}).items() if "mAP" in k or "precision" in k or "recall" in k}
    progress("training", epoch=trainer.epoch + 1, epochs=EPOCHS, metrics=m)


model.add_callback("on_fit_epoch_end", epoch_done)
t_train = time.time()
model.train(data=yaml, epochs=EPOCHS, imgsz=IMGSZ, batch=BATCH, patience=20, cos_lr=True, seed=0,
            project="/tmp/runs", name=TAG, exist_ok=True, workers=4, plots=False, device=0, verbose=False)
t_train = time.time() - t_train
run = os.path.join("/tmp/runs", TAG)
shutil.copy(os.path.join(run, "weights", "best.pt"), os.path.join(OUT, "%s_best.pt" % TAG))
shutil.copy(os.path.join(run, "results.csv"), os.path.join(OUT, "%s_results.csv" % TAG))
log("trained in %.0f s" % t_train)
progress("predicting")

# ---------------------------------------------------------------- every box on val and held-out, for scoring at home
best = YOLO(os.path.join(OUT, "%s_best.pt" % TAG))
secs = {}
for split in ("val", "held"):
    imgs = sorted(glob.glob(os.path.join(DS, "images", split, "*")))
    t = time.time()
    with open(os.path.join(OUT, "%s_%s.jsonl" % (TAG, split)), "w") as fh:
        for p in imgs:
            r = best.predict(p, conf=0.05, imgsz=IMGSZ, verbose=False, device=0)[0].boxes
            dets = [[CLASSES[int(c)], round(float(s), 4), *[round(float(v), 1) for v in xy]]
                    for c, s, xy in zip(r.cls.tolist(), r.conf.tolist(), r.xyxy.tolist())]
            fh.write(json.dumps({"img": os.path.basename(p), "dets": dets}) + "\n")
    secs[split] = round((time.time() - t) / max(len(imgs), 1), 4)
    log("%s: %d photos, %.3f s each" % (split, len(imgs), secs[split]))
import csv  # noqa: E402
rows = list(csv.DictReader(open(os.path.join(run, "results.csv"))))
key = [k for k in rows[0] if "mAP50-95" in k][0]
top = max(rows, key=lambda r: float(r[key]))
json.dump({"tag": TAG, "base": BASE, "epochs_asked": EPOCHS, "epochs_run": len(rows), "imgsz": IMGSZ,
           "batch": BATCH, "best_epoch": int(float(top["epoch"])),
           "best_val": {k.strip(): float(v) for k, v in top.items() if "metrics" in k},
           "train_seconds": round(t_train), "predict_seconds_per_photo": secs, "photos": count,
           "gpu": torch.cuda.get_device_name(0)},
          open(os.path.join(OUT, "%s_summary.json" % TAG), "w"), indent=1)
progress("all done")
log("done")
