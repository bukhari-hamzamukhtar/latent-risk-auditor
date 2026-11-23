"""
gpu/finetune_pk.py  -  on a Colab (or Kaggle) GPU: fine-tune the Dhaka-AI YOLO11s on the Pakistani
frames a person labelled, for the two-fold test on Pakistani video (src/pk_folds.py).

Inputs, in /content/ftdata (or a Kaggle dataset):
    ft_dhaka_s.pt   the YOLO11s already fine-tuned on Dhaka-AI (10 classes), when BASE names it; a COCO
                    name such as yolo11m.pt is fetched by Ultralytics instead (its class layer is new)
    pk_<FOLD>.zip   the Pakistani frames of one half of the videos (or of all of them), images/ + labels/
    replay.zip      900 Dhaka-AI photos, so the Pakistani frames do not wipe out what Dhaka-AI taught
    pseudo_<FOLD>.zip  (optional) more frames of the same videos, boxed by a teacher, repeated PSEUDO_REP times

Each Pakistani frame is listed PK_REPEAT times per epoch, so about half of every epoch is Pakistani.
Nothing is selected on the frames of the other half: the run goes a fixed EPOCHS and the LAST
weights are kept, because the only Pakistani frames here are the ones it trains on. They also serve
as Ultralytics' val set, which only reports how well the run fits them (it chooses nothing).

Writes to OUT: progress.json, <TAG>_results.csv (every epoch), <TAG>_last.pt, <TAG>_summary.json.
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
TAG = os.environ.get("TAG", "pkA")
FOLD = os.environ.get("FOLD", "A")
BASE = os.environ.get("BASE", "ft_dhaka_s.pt")
EPOCHS = int(os.environ.get("EPOCHS", 30))
IMGSZ = int(os.environ.get("IMGSZ", 1024))
BATCH = int(os.environ.get("BATCH", 16))
REP = int(os.environ.get("PK_REPEAT", 10))
PSEUDO_REP = int(os.environ.get("PSEUDO_REP", 1))
OUT = os.environ.get("OUT", "/kaggle/working")
os.makedirs(OUT, exist_ok=True)


def log(*a):
    print("[%6.0f s]" % (time.time() - T0), *a, flush=True)


def progress(stage, **kw):
    json.dump(dict(stage=stage, seconds=round(time.time() - T0), **kw), open(os.path.join(OUT, "progress.json"), "w"))


progress("starting")
subprocess.run("nvidia-smi --query-gpu=name,memory.total --format=csv", shell=True)
found = (glob.glob("/content/ftdata/pk_%s.zip" % FOLD) or glob.glob("/kaggle/input/**/pk_%s.zip" % FOLD, recursive=True)
         or glob.glob("/kaggle/input/**/pk_%s" % FOLD, recursive=True))
IN = os.path.dirname(found[0])
log("input at", IN, sorted(os.listdir(IN)))
try:
    import ultralytics  # noqa: F401
except ImportError:
    subprocess.run([sys.executable, "-m", "pip", "-q", "install", "ultralytics"], check=True)
os.chdir("/tmp")

DS = "/tmp/ds"


def unpack(name, sub):
    """<IN>/<name>.zip (or the folder Kaggle unpacked it into) -> DS/images/<sub>, DS/labels/<sub>."""
    z = os.path.join(IN, name + ".zip")
    tmp = os.path.join("/tmp", "un_" + sub)
    if os.path.exists(z):
        zipfile.ZipFile(z).extractall(tmp)
    elif os.path.isdir(os.path.join(IN, name)):
        shutil.copytree(os.path.join(IN, name), tmp)
    else:
        return []
    for d in ("images", "labels"):
        os.makedirs(os.path.join(DS, d), exist_ok=True)
        src = glob.glob(os.path.join(tmp, "**", d), recursive=True)[0]
        shutil.move(src, os.path.join(DS, d, sub))
    return sorted(glob.glob(os.path.join(DS, "images", sub, "*")))


pk = unpack("pk_" + FOLD, "pk")
replay = unpack("replay", "replay")
pseudo = unpack("pseudo_" + FOLD, "pseudo")
log("Pakistani frames %d (x%d), Dhaka-AI replay %d, pseudo-labelled frames %d (x%d)"
    % (len(pk), REP, len(replay), len(pseudo), PSEUDO_REP))
open(os.path.join(DS, "train.txt"), "w").write("\n".join(replay + pk * REP + pseudo * PSEUDO_REP) + "\n")
CLASSES = ["car", "bus", "truck", "motorcycle", "bicycle", "cng", "auto_rickshaw", "rickshaw", "human_hauler", "cart"]
yaml = os.path.join(DS, "data.yaml")
open(yaml, "w").write("path: %s\ntrain: train.txt\nval: images/pk\nnames:\n%s" % (
    DS, "".join("  %d: %s\n" % (i, c) for i, c in enumerate(CLASSES))))

import torch  # noqa: E402
from ultralytics import YOLO  # noqa: E402
log("GPUs:", [torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())])
base = os.path.join(IN, BASE) if os.path.exists(os.path.join(IN, BASE)) else BASE
model = YOLO(base)


def epoch_done(trainer):
    try:
        shutil.copy(trainer.csv, os.path.join(OUT, "%s_results.csv" % TAG))
    except (OSError, AttributeError):
        pass
    m = {k: round(float(v), 4) for k, v in (trainer.metrics or {}).items() if "mAP" in k or "precision" in k or "recall" in k}
    progress("training", epoch=trainer.epoch + 1, epochs=EPOCHS, metrics=m)


model.add_callback("on_fit_epoch_end", epoch_done)
t_train = time.time()
model.train(data=yaml, epochs=EPOCHS, imgsz=IMGSZ, batch=BATCH, patience=EPOCHS, cos_lr=True, seed=0,
            project="/tmp/runs", name=TAG, exist_ok=True, workers=4, plots=False, device=0, verbose=False, cache="ram")
t_train = time.time() - t_train
run = os.path.join("/tmp/runs", TAG)
shutil.copy(os.path.join(run, "weights", "last.pt"), os.path.join(OUT, "%s_last.pt" % TAG))
shutil.copy(os.path.join(run, "results.csv"), os.path.join(OUT, "%s_results.csv" % TAG))
json.dump({"tag": TAG, "fold": FOLD, "base": BASE, "epochs": EPOCHS, "imgsz": IMGSZ, "batch": BATCH,
           "pk_frames": len(pk), "pk_repeat": REP, "replay": len(replay), "pseudo": len(pseudo), "pseudo_repeat": PSEUDO_REP,
           "train_seconds": round(t_train), "gpu": torch.cuda.get_device_name(0)},
          open(os.path.join(OUT, "%s_summary.json" % TAG), "w"), indent=1)
progress("all done")
log("done in %.0f s" % t_train)
