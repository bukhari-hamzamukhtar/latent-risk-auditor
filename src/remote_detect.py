"""
src/remote_detect.py  -  find the road users in a video on a borrowed GPU: the account's Colab first, then
its Kaggle, and None when neither answers, so the caller falls back to the laptop's own detector.

    python -E -P src/remote_detect.py video.mp4 [--stride 5] [--model pk_yolo11m.pt] [--only colab|kaggle]

The GPU runs gpu/detect_remote.py: SAM3 with fifteen road-user names on every stride-th frame (about
1.8 s a frame on a T4), and the fine-tuned YOLO when a model is given. The raw boxes come home as
results/remote/<video>_s<stride>/partial/detections.jsonl and are reused the next time the same video
is asked for with the same stride. Tracking, metres and the audit stay on the laptop
(perception.py --detector gpu).

Why this order: a Colab T4 is usually granted within a minute; a Kaggle GPU run can wait in a queue
(on 23 Nov one waited more than three hours), so Kaggle gets QUEUE_LIMIT seconds to start before it is
given up. SAM3 is gated on Hugging Face: the token comes from HF_TOKEN or from a saved Hugging Face login.

Colab's terms are meant for interactive use; running your own videos this way is what the project has
done all along, but a public site that sends strangers' videos to this account would be a different use.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GPU_DIR = os.path.join(ROOT, "gpu")
sys.path.insert(0, GPU_DIR)
SCRIPT = os.path.join(GPU_DIR, "detect_remote.py")
QUEUE_LIMIT = int(os.environ.get("KAGGLE_QUEUE_LIMIT", 600))
KAGGLE_USER = os.environ.get("KAGGLE_USER", "bukharihamzamukhtar")
_LAPTOP_K = r"C:\Users\Hamza Bukhari\AppData\Roaming\Python\Python314\Scripts\kaggle.exe"
K = os.environ.get("KAGGLE") or (_LAPTOP_K if os.path.exists(_LAPTOP_K) else shutil.which("kaggle") or "kaggle")


def say(*a):
    print("remote:", *a, flush=True)


def token():
    t = os.environ.get("HF_TOKEN", "")
    if not t:
        try:
            from huggingface_hub import get_token
            t = get_token() or ""
        except Exception:                                   # noqa: BLE001
            t = ""
    return t


def out_dir(video, stride, model):
    stem = os.path.splitext(os.path.basename(video))[0].replace(" ", "_")
    tag = "%s_s%d%s" % (stem, stride, "_" + os.path.splitext(os.path.basename(model))[0] if model else "")
    return os.path.join(ROOT, "results", "remote", tag)


def finished(d):
    try:
        return json.load(open(os.path.join(d, "partial", "progress.json"), encoding="utf-8")).get("stage") == "all done"
    except (OSError, ValueError):
        return False


def read(d):
    recs = {}
    for line in open(os.path.join(d, "partial", "detections.jsonl"), encoding="utf-8"):
        try:
            r = json.loads(line)
            recs[r["frame"]] = r
        except ValueError:
            pass
    return [recs[k] for k in sorted(recs)]


def colab(video, stride, model, d, tok):
    import run_gpu as R
    base = os.path.basename(video)
    up = [(video, "/content/ftdata/" + base), (SCRIPT, "/content/detect_remote.py")]
    env = {"SCRIPT": "/content/detect_remote.py", "VIDEO": base, "STRIDE": str(stride), "OUT": "/content/out_det",
           "HF_TOKEN": tok, "MODEL": ""}
    if model:
        up.append((model, "/content/ftdata/" + os.path.basename(model)))
        env["MODEL"] = os.path.basename(model)
    R.JOBS["det"] = {"session": "fyp-det", "out": "/content/out_det", "local": d, "uploads": up,
                     "ckpts": ["progress.json", "detections.jsonl"], "final": [], "env": env}
    os.environ.setdefault("GPUS", "T4,L4")
    try:
        ok = R.run_job("det")
    finally:
        R.release_if_alone()
    return ok and finished(d)


def kaggle(*args):
    r = subprocess.run([K, *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    return "\n".join(l for l in ((r.stdout or "") + (r.stderr or "")).splitlines() if "outdated" not in l.lower())


def on_kaggle(video, stride, model, d, tok):
    """The same script as a Kaggle GPU kernel. The kernel and its input live in the scratchpad, not in the
    project, because the kernel's text carries the Hugging Face token."""
    sp = os.environ.get("SCRATCH", os.path.join(tempfile.gettempdir(), "fyp_remote"))
    din, dk = os.path.join(sp, "kaggle_remote_in"), os.path.join(sp, "kaggle_remote_k")
    for x in (din, dk):
        shutil.rmtree(x, ignore_errors=True)
        os.makedirs(x)
    shutil.copy(video, os.path.join(din, os.path.basename(video)))
    if model:
        shutil.copy(model, os.path.join(din, os.path.basename(model)))
    ds = "fyp-remote-input"
    json.dump({"title": ds, "id": "%s/%s" % (KAGGLE_USER, ds), "licenses": [{"name": "other"}]},
              open(os.path.join(din, "dataset-metadata.json"), "w"))
    out = kaggle("datasets", "version", "-p", din, "-m", os.path.basename(video))
    if "not found" in out.lower() or "does not exist" in out.lower() or "404" in out:
        out = kaggle("datasets", "create", "-p", din)
    say("kaggle dataset:", out.strip()[-120:])
    for _ in range(45):                                    # Kaggle processes an upload before a kernel can read it
        if "ready" in kaggle("datasets", "status", "%s/%s" % (KAGGLE_USER, ds)).lower():
            break
        time.sleep(20)
    consts = {"VIDEO": os.path.basename(video), "MODEL": os.path.basename(model) if model else "", "STRIDE": stride,
              "OUT": "/kaggle/working", "HF_TOKEN": tok}
    body = open(SCRIPT, encoding="utf-8").read()
    open(os.path.join(dk, "run.py"), "w", encoding="utf-8").write("".join("%s = %r\n" % kv for kv in consts.items()) + body)
    kid = "%s/fyp-remote-detect" % KAGGLE_USER
    json.dump({"id": kid, "title": "fyp-remote-detect", "code_file": "run.py", "language": "python", "kernel_type": "script",
               "is_private": True, "enable_gpu": True, "enable_tpu": False, "enable_internet": True,
               "machine_shape": "NvidiaTeslaT4", "dataset_sources": ["%s/%s" % (KAGGLE_USER, ds)],
               "competition_sources": [], "kernel_sources": [], "model_sources": []},
              open(os.path.join(dk, "kernel-metadata.json"), "w"))
    say("kaggle push:", kaggle("kernels", "push", "-p", dk).strip()[-120:])
    t0, started = time.time(), False
    while True:
        s = kaggle("kernels", "status", kid)
        if "KernelWorkerStatus.RUNNING" in s:
            started = True
        if any(("KernelWorkerStatus." + w) in s for w in ("COMPLETE", "ERROR", "CANCEL")):
            break
        if not started and time.time() - t0 > QUEUE_LIMIT:
            say("kaggle has not started the run in %d s (queued); giving up on it" % QUEUE_LIMIT)
            return False
        time.sleep(30)
    os.makedirs(os.path.join(d, "partial"), exist_ok=True)
    say(kaggle("kernels", "output", kid, "-p", os.path.join(d, "partial")).strip()[-160:])
    return finished(d)


def boxes(video, stride=5, model="", only=None):
    """The raw per-frame boxes of a video from a GPU (a list of frame records), or None when no GPU answered."""
    d = out_dir(video, stride, model)
    if finished(d):
        say("using the boxes already brought home for this video:", d)
        return read(d)
    tok = token()
    if not tok:
        say("no Hugging Face token (HF_TOKEN, or a saved Hugging Face login): SAM3 cannot be downloaded")
        return None
    os.makedirs(d, exist_ok=True)
    for name, fn in (("colab", colab), ("kaggle", on_kaggle)):
        if only and name != only:
            continue
        say("trying %s" % name)
        try:
            if fn(video, stride, model, d, tok):
                say("%s finished; boxes in %s" % (name, d))
                return read(d)
        except Exception as e:                             # noqa: BLE001  one helper failing must not stop the other
            say("%s failed: %s" % (name, e))
    say("no GPU answered")
    return None


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--stride", type=int, default=5)
    ap.add_argument("--model", default="")
    ap.add_argument("--only", choices=["colab", "kaggle"])
    a = ap.parse_args()
    r = boxes(a.video, a.stride, a.model, a.only)
    print("frames with boxes:", None if r is None else len(r))
