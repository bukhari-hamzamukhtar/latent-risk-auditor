"""
gpu/run_gpu.py  -  run the GPU tests on Colab, two VMs at once, with checkpoints that come home.

    python -E -P gpu/run_gpu.py              # both jobs
    python -E -P gpu/run_gpu.py ov           # only the detector test
    python -E -P gpu/run_gpu.py trk          # only the tracker test

Each job gets its own VM (the first free of $GPUS, default L4, G4, T4) and its own CLI state file, so the
two never step on each other. While a job runs, its checkpoint files are copied home every
90 s into results/<job>/partial/, and results/gpu_results.html is rebuilt from whatever has
arrived, so results are visible as they land. If a VM dies, a new one is started, the
checkpoints are put back on it, and the job resumes where it stopped (up to 3 tries). Every VM
is stopped at the end, and then every assignment on the account is released, because a stopped
session can linger and keep billing.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FYP = os.path.dirname(HERE)
_LAPTOP_SP = r"C:\Users\HAMZAB~1\AppData\Local\Temp\claude\4fb57ee76a7c4619\4e8f521a-502d-4b2c-995c-61638169d05d\scratchpad"
SP = os.environ.get("SCRATCH") or (_LAPTOP_SP if os.path.isdir(_LAPTOP_SP) else tempfile.gettempdir())
# the colab command: this laptop's copy, or whatever is on the PATH (the team's Linux server)
_LAPTOP_C = r"C:\Users\Hamza Bukhari\AppData\Roaming\Python\Python314\Scripts\colab.exe"
C = os.environ.get("COLAB_CLI") or (_LAPTOP_C if os.path.exists(_LAPTOP_C) else shutil.which("colab") or "colab")
PY314 = r"C:\Python314\python.exe" if os.path.exists(r"C:\Python314\python.exe") else sys.executable
ENV = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
CLIP = os.path.join(FYP, "data", "pak_road_anomaly", "videos", "Accident__Road_Accident_(11).mp4")

JOBS = {
    "ov": {"session": "fyp-ov", "out": "/content/out_ov", "local": os.path.join(FYP, "results", "open_vocab"),
           "uploads": [(os.path.join(SP, "dhaka_val.zip"), "/content/dhaka_val.zip"),
                       (os.path.join(SP, "pk_frames.zip"), "/content/pk_frames.zip"),
                       (os.path.join(HERE, "open_vocab.py"), "/content/open_vocab.py")],
           "ckpts": ["progress.json", "yoloworld.jsonl", "gdino.jsonl", "pk.zip", "yoloworld.json", "gdino.json"],
           "env": {"SCRIPT": "/content/open_vocab.py"}},
    "trk": {"session": "fyp-trk", "out": "/content/out_trk", "local": os.path.join(FYP, "results", "track_refine"),
            "uploads": [(CLIP, "/content/clip.mp4"), (os.path.join(HERE, "track_refine.py"), "/content/track_refine.py")],
            "ckpts": ["progress.json", "bytetrack.json", "sam2.json", "cotracker.json", "track_refine.json", "overlay.mp4"],
            "env": {"SCRIPT": "/content/track_refine.py", "CLIP": "/content/clip.mp4", "OUT": "/content/out_trk",
                    "MAX_FRAMES": "240", "SAM2_OBJECTS": "8"}},
    "yws": {"session": "fyp-yws", "out": "/content/out_yws", "local": os.path.join(FYP, "results", "yoloworld_sizes"),
            "uploads": [(os.path.join(SP, "dhaka_val.zip"), "/content/dhaka_val.zip"),
                        (os.path.join(HERE, "yoloworld_sizes.py"), "/content/yoloworld_sizes.py")],
            "ckpts": ["progress.json", "timing.json", "yw_s.jsonl", "yw_m.jsonl"],
            "env": {"SCRIPT": "/content/yoloworld_sizes.py", "SIZES": "s,m"}},
    "ywt": {"session": "fyp-ywt", "out": "/content/out_ywt", "local": os.path.join(FYP, "results", "yoloworld_train"),
            "uploads": [(os.path.join(SP, "dhaka_train600.zip"), "/content/dhaka_train600.zip"),
                        (os.path.join(HERE, "yoloworld_sizes.py"), "/content/yoloworld_sizes.py")],
            "ckpts": ["progress.json", "timing.json", "yw_l.jsonl", "yw_m.jsonl", "yw_s.jsonl"],
            "env": {"SCRIPT": "/content/yoloworld_sizes.py", "PHOTOS": "/content/dhaka_train600.zip",
                    "OUT": "/content/out_ywt", "SIZES": "l,m,s"}},
}
# fine-tuning on Dhaka-AI (gpu/finetune_dhaka.py); the scores of every epoch come home as they are made
KD = os.path.join(SP, "kaggle_dataset")
for _tag, _base, _ep, _batch in (("s", "uvh", 80, 16), ("m", "yolo11m.pt", 60, 8)):
    JOBS["ft_" + _tag] = {
        "session": "fyp-ft-" + _tag, "out": "/content/out_ft_" + _tag,
        "local": os.path.join(FYP, "results", "finetune", "colab_" + _tag),
        "uploads": [(os.path.join(KD, "dhaka.zip"), "/content/ftdata/dhaka.zip"),
                    (os.path.join(KD, "heldout_photos.txt"), "/content/ftdata/heldout_photos.txt"),
                    (os.path.join(KD, "uvh26_yolo11s.pt"), "/content/ftdata/uvh26_yolo11s.pt"),
                    (os.path.join(HERE, "finetune_dhaka.py"), "/content/finetune_dhaka.py")],
        "ckpts": ["progress.json", "%s_results.csv" % _tag, "%s_summary.json" % _tag, "%s_val.jsonl" % _tag, "%s_held.jsonl" % _tag],
        "final": ["%s_best.pt" % _tag],
        "env": {"SCRIPT": "/content/finetune_dhaka.py", "TAG": _tag, "BASE": _base, "EPOCHS": str(_ep),
                "IMGSZ": "1024", "BATCH": str(_batch), "OUT": "/content/out_ft_" + _tag}}
# the mixed model: Dhaka-AI plus the Pakistani frames of half A (src/pk_mixed_data.py), from the Dhaka-tuned weights
JOBS["ft_mix"] = {
    "session": "fyp-ft-mix", "out": "/content/out_ft_mix", "local": os.path.join(FYP, "results", "finetune", "colab_mix"),
    "uploads": [(os.path.join(KD, "dhaka.zip"), "/content/ftdata/dhaka.zip"),
                (os.path.join(KD, "heldout_photos.txt"), "/content/ftdata/heldout_photos.txt"),
                (os.path.join(FYP, "data", "samples", "ft_dhaka_s.pt"), "/content/ftdata/ft_dhaka_s.pt"),
                (os.path.join(SP, "pk_train.zip"), "/content/ftdata/pk_train.zip"),
                (os.path.join(HERE, "finetune_dhaka.py"), "/content/finetune_dhaka.py")],
    "ckpts": ["progress.json", "mix_results.csv", "mix_summary.json", "mix_val.jsonl", "mix_held.jsonl"],
    "final": ["mix_best.pt"],
    "env": {"SCRIPT": "/content/finetune_dhaka.py", "TAG": "mix", "BASE": "ft_dhaka_s.pt", "EPOCHS": "40",
            "IMGSZ": "1024", "BATCH": "16", "PK_REPEAT": "8", "OUT": "/content/out_ft_mix"}}
# the two-fold test on Pakistani video (src/pk_folds.py, gpu/finetune_pk.py): fold A trains on the half-A
# videos and is scored at home on half B, fold B the other way round; "all" is the final model.
# Optional extras from the environment: PSEUDO=1 adds pseudo_<fold>.zip, PK_TAG renames the run.
for _fold in ("A", "B", "all"):
    _tag = os.environ.get("PK_TAG", "pk") + _fold
    _base = os.environ.get("PK_BASE", "ft_dhaka_s.pt")       # or a COCO name such as yolo11m.pt (downloaded on the VM)
    _up = [(os.path.join(SP, "pk_%s.zip" % _fold), "/content/ftdata/pk_%s.zip" % _fold),
           (os.path.join(HERE, "finetune_pk.py"), "/content/finetune_pk.py")]
    if not os.environ.get("NO_REPLAY"):                       # NO_REPLAY=1: no Dhaka-AI photos at all
        _up.insert(0, (os.path.join(SP, "replay.zip"), "/content/ftdata/replay.zip"))
    if _base == "ft_dhaka_s.pt":
        _up.append((os.path.join(FYP, "data", "samples", "ft_dhaka_s.pt"), "/content/ftdata/ft_dhaka_s.pt"))
    if os.environ.get("PSEUDO"):
        _up.append((os.path.join(SP, "pseudo_%s.zip" % _fold), "/content/ftdata/pseudo_%s.zip" % _fold))
    JOBS["pk_" + _fold] = {
        "session": "fyp-pk-" + _fold.lower(), "out": "/content/out_" + _tag,
        "local": os.path.join(FYP, "results", "finetune", _tag),
        "uploads": _up,
        "ckpts": ["progress.json", "%s_results.csv" % _tag, "%s_summary.json" % _tag],
        "final": ["%s_last.pt" % _tag],
        "env": {"SCRIPT": "/content/finetune_pk.py", "TAG": _tag, "FOLD": _fold, "BASE": _base,
                "EPOCHS": os.environ.get("PK_EPOCHS", "30"), "IMGSZ": os.environ.get("PK_IMGSZ", "1024"),
                "BATCH": os.environ.get("PK_BATCH", "16"), "PK_REPEAT": os.environ.get("PK_REPEAT", "10"),
                "PSEUDO_REP": os.environ.get("PSEUDO_REP", "1"),
                "OUT": "/content/out_" + _tag}}
# SAM3 on the labelling frames and the held-out Dhaka photos; the token comes from the environment
JOBS["sam3"] = {"session": "fyp-sam3", "out": "/content/out_sam3", "local": os.path.join(FYP, "results", "sam3"),
                "uploads": [(os.path.join(SP, "sam3_frames.zip"), "/content/sam3data/frames.zip"),
                            (os.path.join(SP, "dhaka_train600.zip"), "/content/sam3data/dhaka_train600.zip"),
                            (os.path.join(HERE, "sam3_propose.py"), "/content/sam3_propose.py")],
                "ckpts": ["progress.json", "sam3_pk.jsonl", "sam3_held.jsonl"],
                "env": {"SCRIPT": "/content/sam3_propose.py", "OUT": "/content/out_sam3", "HF_TOKEN": os.environ.get("HF_TOKEN", "")}}
# SAM3 on the extra frames of one half (src/pk_extra_frames.py), the second teacher for pseudo-labels
for _h in ("A", "B"):
    JOBS["sam3x_" + _h] = {
        "session": "fyp-sam3x-" + _h.lower(), "out": "/content/out_sam3x_" + _h,
        "local": os.path.join(FYP, "results", "sam3", "extra_" + _h),
        "uploads": [(os.path.join(SP, "extra%s.zip" % _h), "/content/sam3data/extra%s.zip" % _h),
                    (os.path.join(HERE, "sam3_propose.py"), "/content/sam3_propose.py")],
        "ckpts": ["progress.json", "sam3_x%s.jsonl" % _h],
        "env": {"SCRIPT": "/content/sam3_propose.py", "OUT": "/content/out_sam3x_" + _h, "SETS": "x%s:extra%s.zip" % (_h, _h),
                "HF_TOKEN": os.environ.get("HF_TOKEN", "")}}
# SAM3 variants on the 176 labelled frames (gpu/sam3_variants.py: tiles and more names), split over two VMs
for _k in ("0", "1"):
    JOBS["s3v_" + _k] = {
        "session": "fyp-s3v-" + _k, "out": "/content/out_s3v",
        "local": os.path.join(FYP, "results", "sam3", "variants_" + _k),
        "uploads": [(os.path.join(SP, "sam3_frames.zip"), "/content/sam3data/frames.zip"),
                    (os.path.join(HERE, "sam3_variants.py"), "/content/sam3_variants.py")],
        "ckpts": ["progress.json", "variants.jsonl"],
        "env": {"SCRIPT": "/content/sam3_variants.py", "OUT": "/content/out_s3v", "FRAMES": _k + "/2",
                "HF_TOKEN": os.environ.get("HF_TOKEN", "")}}
LOCK = threading.Lock()


def say(job, *a):
    with LOCK:
        print(time.strftime("%H:%M:%S"), "[%s]" % job, *a, flush=True)


def colab(cfg, *args, stdin=None, timeout=600):
    try:
        r = subprocess.run([C, "--config", cfg, *args], env=ENV, input=stdin, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired:
        return 1, "timed out"


def stage(spec):
    p = os.path.join(spec["local"], "partial", "progress.json")
    try:
        return json.load(open(p, encoding="utf-8")).get("stage", "")
    except (OSError, ValueError):
        return ""


def seconds(spec):
    """How long the job had been running when it last wrote progress.json (it grows while it lives)."""
    try:
        return json.load(open(os.path.join(spec["local"], "partial", "progress.json"), encoding="utf-8")).get("seconds")
    except (OSError, ValueError):
        return None


def pull(name, spec, cfg):
    os.makedirs(os.path.join(spec["local"], "partial"), exist_ok=True)
    for f in spec["ckpts"]:
        dst = os.path.join(spec["local"], "partial", f)
        colab(cfg, "download", "-s", spec["session"], spec["out"] + "/" + f, dst + ".part", timeout=300)
        if os.path.exists(dst + ".part") and os.path.getsize(dst + ".part") > 0:
            os.replace(dst + ".part", dst)
    subprocess.run([sys.executable, "-E", "-P", os.path.join(HERE, "show_results.py")], capture_output=True)
    say(name, "checkpoint home: stage '%s'" % stage(spec))


PIECE = 50 * 1024 * 1024


def upload(cfg, s, src, dst):
    """One file to the VM. The CLI's upload drops files of a few hundred MB (the 350 MB photo archive
    failed every time; 74 MB went through), so a large file goes in 50 MB pieces, joined on the VM."""
    size = os.path.getsize(src)
    if size <= PIECE:
        for tries in range(4):                          # this network drops a connection now and then
            rc, out = colab(cfg, "upload", "-s", s, src, dst, timeout=1800)
            if rc == 0:
                return
            time.sleep(5)
        raise RuntimeError("upload failed: " + out[-200:])
    cut = os.path.join(SP, "pieces", os.path.basename(src))
    os.makedirs(cut, exist_ok=True)
    n = (size + PIECE - 1) // PIECE
    with open(src, "rb") as f:
        for i in range(n):
            p = os.path.join(cut, "%03d" % i)
            if not os.path.exists(p) or os.path.getsize(p) != min(PIECE, size - i * PIECE):
                f.seek(i * PIECE)
                open(p, "wb").write(f.read(PIECE))
    for i in range(n):
        for tries in range(4):
            rc, out = colab(cfg, "upload", "-s", s, os.path.join(cut, "%03d" % i), "%s.%03d" % (dst, i), timeout=900)
            if rc == 0:
                break
            time.sleep(5)
        else:
            raise RuntimeError("upload of piece %d failed: %s" % (i, out[-200:]))
    join = ("import os\nwith open(%r, 'wb') as out:\n    for i in range(%d):\n        p = '%s.%%03d' %% i\n"
            "        out.write(open(p, 'rb').read()); os.remove(p)\nprint('joined', os.path.getsize(%r))\n") % (dst, n, dst, dst)
    rc, out = colab(cfg, "exec", "-s", s, stdin=join, timeout=600)
    if str(size) not in out:
        raise RuntimeError("joining the pieces failed: " + out[-200:])


def run_job(name):
    spec = JOBS[name]
    cfg = os.path.join(SP, "colab_state_%s.json" % name)
    for attempt in (1, 2, 3):
        s = spec["session"]
        say(name, "attempt %d: starting a VM" % attempt)
        ok = False
        for gpu in os.environ.get("GPUS", "L4,G4,T4").split(","):     # first one free wins
            rc, out = colab(cfg, "new", "-s", s, "--gpu", gpu, timeout=300)
            if rc == 0 and "READY" in out:
                say(name, "VM ready (%s)" % gpu)
                ok = True
                break
            say(name, "no %s: %s" % (gpu, out.strip().splitlines()[-1][:120] if out.strip() else rc))
            colab(cfg, "stop", "-s", s)
            if os.environ.get("SERIAL"):                  # a request that timed out can still be granted
                subprocess.run([PY314, os.path.join(HERE, "colab_release.py")], env=ENV, capture_output=True)
        if not ok:
            time.sleep(30)
            continue
        try:
            colab(cfg, "exec", "-s", s, stdin="import os; os.makedirs(%r, exist_ok=True); os.makedirs('/content/ftdata', exist_ok=True); os.makedirs('/content/sam3data', exist_ok=True)\n" % spec["out"])
            for src, dst in spec["uploads"]:
                upload(cfg, s, src, dst)
            for f in spec["ckpts"]:                       # resume: put the checkpoints back
                p = os.path.join(spec["local"], "partial", f)
                if os.path.exists(p) and f != "progress.json":
                    colab(cfg, "upload", "-s", s, p, spec["out"] + "/" + f, timeout=900)
            args = [C, "--config", cfg, "exec", "-s", s, "--timeout", "0"]
            for k, v in spec["env"].items():
                args += ["--env", "%s=%s" % (k, v)]
            args += ["-f", os.path.join(HERE, "launch.py")]
            log = open(os.path.join(spec["local"], "run_%s.log" % name), "a", encoding="utf-8")
            proc = subprocess.Popen(args, env=ENV, stdout=log, stderr=subprocess.STDOUT)
            say(name, "running")
            while proc.poll() is None:
                time.sleep(90)
                pull(name, spec, cfg)
            pull(name, spec, cfg)
            # the exec's connection can drop while the job carries on, on the VM (it did, 23 Nov): keep
            # watching its checkpoints while they still move, instead of stopping a VM that is working
            last, still = seconds(spec), 0
            while stage(spec) not in ("all done", "") and still < 4:
                say(name, "connection to the run lost; still watching its checkpoints")
                time.sleep(90)
                pull(name, spec, cfg)
                now = seconds(spec)
                still = still + 1 if now == last else 0
                last = now
            if stage(spec) == "all done":
                for f in spec.get("final", []):           # large files: fetched once, at the end
                    colab(cfg, "download", "-s", s, spec["out"] + "/" + f, os.path.join(spec["local"], f), timeout=1800)
                say(name, "finished")
                return True
            say(name, "the job stopped at stage '%s'; retrying on a new VM" % stage(spec))
        except Exception as e:                            # noqa: BLE001
            say(name, "error:", e)
        finally:
            colab(cfg, "stop", "-s", s)
    return False


def release_if_alone():
    """Release every assignment on the account, unless another GPU run (run_gpu.py, or a remote detection
    from src/remote_detect.py) is still going: the release is account-wide and would take that run's VM
    away (its retry would recover, slowly)."""
    if os.name == "nt":
        ps = subprocess.run(["powershell", "-NoProfile", "-Command",
                             "Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and "
                             "($_.CommandLine -like '*run_gpu.py*' -or $_.CommandLine -like '*remote_detect*' -or $_.CommandLine -like '*perception.py*gpu*') } "
                             "| Select-Object -ExpandProperty ProcessId"], capture_output=True, text=True)
        pids = ps.stdout.split()
    else:
        ps = subprocess.run(["ps", "-eo", "pid=,args="], capture_output=True, text=True)
        pids = [ln.split(None, 1)[0] for ln in ps.stdout.splitlines() if "python" in ln and
                any(k in ln for k in ("run_gpu.py", "remote_detect", "run_job.py"))]
    others = [int(x) for x in pids if x.isdigit() and int(x) not in (os.getpid(), os.getppid())]
    if others:
        print("another GPU run is going (%s): it will release the account at its end" % others)
    else:
        subprocess.run([PY314, os.path.join(HERE, "colab_release.py")], env=ENV)


def main(which):
    if os.environ.get("SERIAL"):                          # one job after the other, one VM at a time
        for name in which:
            run_job(name)
        which = []
    threads = []
    for i, name in enumerate(which):
        t = threading.Thread(target=run_job, args=(name,))
        t.start()
        threads.append(t)
        time.sleep(20 if i == 0 else 0)                   # do not ask for two VMs in the same second
    for t in threads:
        t.join()
    release_if_alone()
    subprocess.run([C, "usage"], env=ENV)
    subprocess.run([sys.executable, "-E", "-P", os.path.join(HERE, "show_results.py")])


if __name__ == "__main__":
    main(sys.argv[1:] or ["ov", "trk"])
