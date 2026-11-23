"""
gpu/kaggle_finetune.py  -  run gpu/finetune_dhaka.py on Kaggle GPUs and bring the results home.

    set KAGGLE_API_TOKEN in the environment (never written to a file here), then:
    python -E -P gpu/kaggle_finetune.py prepare      # the dataset folder and one kernel folder per run
    python -E -P gpu/kaggle_finetune.py data         # upload the dataset (once, about 360 MB)
    python -E -P gpu/kaggle_finetune.py push         # start every run
    python -E -P gpu/kaggle_finetune.py wait         # wait for each, download its outputs to results/finetune/

The dataset is the Dhaka-AI photos and labels as they are on disk (dhaka.zip), the held-out list
and the UVH-26 weights to start from. The runs (RUNS below) differ only in starting weights, size,
epochs and batch. The Kaggle account is the token's (KAGGLE_USER overrides).
"""

import json
import os
import subprocess
import sys
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
FYP = os.path.dirname(HERE)
SP = os.environ.get("SCRATCH", r"C:\Users\HAMZAB~1\AppData\Local\Temp\claude\4fb57ee76a7c4619\4e8f521a-502d-4b2c-995c-61638169d05d\scratchpad")
K = os.environ.get("KAGGLE", r"C:\Users\Hamza Bukhari\AppData\Roaming\Python\Python314\Scripts\kaggle.exe")
MIX = bool(os.environ.get("MIX"))                     # the mixed model: Dhaka-AI plus Pakistani frames
USER = os.environ.get("KAGGLE_USER", "bukharihamzamukhtar")   # the account with a GPU and internet
DATASET = "fyp-mixed" if MIX else "fyp-dhaka-ai"
DDIR = os.path.join(SP, "kaggle_mixed" if MIX else "kaggle_dataset")
KDIR = os.path.join(HERE, "kaggle")
OUT = os.path.join(FYP, "results", "finetune")
# name -> constants put above gpu/finetune_dhaka.py
RUNS = {"fyp-ft-s": {"TAG": "s", "BASE": "uvh", "EPOCHS": 80, "IMGSZ": 1024, "BATCH": 16},
        "fyp-ft-m": {"TAG": "m", "BASE": "yolo11m.pt", "EPOCHS": 60, "IMGSZ": 1024, "BATCH": 8}}
if MIX:
    RUNS = {"fyp-ft-mix": {"TAG": "mix", "BASE": "ft_dhaka_s.pt", "EPOCHS": 40, "IMGSZ": 1024, "BATCH": 16, "PK_REPEAT": 8}}
ENV = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")


def kaggle(*args):
    r = subprocess.run([K, *args], env=ENV, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return "\n".join(l for l in ((r.stdout or "") + (r.stderr or "")).splitlines() if "outdated" not in l.lower())


def prepare():
    data = os.path.join(FYP, "data", "dhaka_ai", "yolov5_formetted_dataset")
    os.makedirs(DDIR, exist_ok=True)
    z = os.path.join(DDIR, "dhaka.zip")
    old = os.path.join(SP, "kaggle_dataset", "dhaka.zip")
    if not os.path.exists(z) and os.path.exists(old):
        import shutil
        shutil.copy(old, z)
    if not os.path.exists(z):
        with zipfile.ZipFile(z, "w", zipfile.ZIP_STORED) as f:
            for root, _, files in os.walk(data):
                for name in files:
                    p = os.path.join(root, name)
                    f.write(p, os.path.relpath(p, data))
    extra = [(os.path.join(FYP, "data", "samples", "ft_dhaka_s.pt"), "ft_dhaka_s.pt"),
             (os.path.join(SP, "pk_train.zip"), "pk_train.zip")] if MIX else []
    for src, dst in [(os.path.join(FYP, "results", "open_vocab", "heldout_photos.txt"), "heldout_photos.txt"),
                     (os.path.join(FYP, "data", "samples", "uvh26_yolo11s.pt"), "uvh26_yolo11s.pt")] + extra:
        open(os.path.join(DDIR, dst), "wb").write(open(src, "rb").read())
    json.dump({"title": DATASET, "id": "%s/%s" % (USER, DATASET), "licenses": [{"name": "other"}]},
              open(os.path.join(DDIR, "dataset-metadata.json"), "w"), indent=1)
    body = open(os.path.join(HERE, "finetune_dhaka.py"), encoding="utf-8").read()
    for name, consts in RUNS.items():
        d = os.path.join(KDIR, name)
        os.makedirs(d, exist_ok=True)
        head = "".join("%s = %r\n" % kv for kv in consts.items())
        open(os.path.join(d, "run.py"), "w", encoding="utf-8").write(head + body)
        json.dump({"id": "%s/%s" % (USER, name), "title": name, "code_file": "run.py", "language": "python",
                   "kernel_type": "script", "is_private": True, "enable_gpu": True, "enable_tpu": False,
                   "enable_internet": True, "machine_shape": "NvidiaTeslaT4",
                   "dataset_sources": ["%s/%s" % (USER, DATASET)], "competition_sources": [],
                   "kernel_sources": [], "model_sources": []},
                  open(os.path.join(d, "kernel-metadata.json"), "w"), indent=1)
    print("dataset folder:", DDIR, "(%.0f MB)" % (os.path.getsize(z) / 1e6))
    print("kernels:", ", ".join(RUNS))


def data():
    out = kaggle("datasets", "create", "-p", DDIR)
    if "already" in out.lower() or "exists" in out.lower():
        out = kaggle("datasets", "version", "-p", DDIR, "-m", "update")
    print(out)
    for _ in range(60):                               # wait until Kaggle has processed it
        s = kaggle("datasets", "status", "%s/%s" % (USER, DATASET))
        print(time.strftime("%H:%M:%S"), "dataset:", s.strip()[-60:], flush=True)
        if "ready" in s.lower():
            return
        time.sleep(20)


def push():
    for name in RUNS:
        print(name, kaggle("kernels", "push", "-p", os.path.join(KDIR, name)).strip()[-200:], flush=True)


def wait():
    left = set(RUNS)
    while left:
        for name in sorted(left):
            s = kaggle("kernels", "status", "%s/%s" % (USER, name)).strip()
            if any(("KernelWorkerStatus." + w) in s for w in ("COMPLETE", "ERROR", "CANCEL")):  # not an error text from a dropped connection
                dest = os.path.join(OUT, name)
                os.makedirs(dest, exist_ok=True)
                print(time.strftime("%H:%M:%S"), name, s[-80:], flush=True)
                print(kaggle("kernels", "output", "%s/%s" % (USER, name), "-p", dest)[-300:], flush=True)
                left.discard(name)
            else:
                print(time.strftime("%H:%M:%S"), name, s[-60:], flush=True)
        if left:
            time.sleep(120)


if __name__ == "__main__":
    {"prepare": prepare, "data": data, "push": push, "wait": wait}[sys.argv[1]]()
