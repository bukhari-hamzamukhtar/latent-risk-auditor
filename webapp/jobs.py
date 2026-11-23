"""
webapp/jobs.py  -  audits started from the app: uploaded footage, a live camera, or track files.

One audit runs at a time: an audit uses every core of this laptop, so two at once only take
twice as long each. The others wait in a queue. Each job is its own process (webapp/run_job.py),
so the web server stays responsive and a job survives closing the page. State lives in
results/webapp/jobs/<id>.json, the job's output in <id>.log.
"""
import json, os, re, signal, subprocess, sys, threading, time, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
JOBS = os.path.join(ROOT, "results", "webapp", "jobs")
PY = [sys.executable, "-E", "-P", "-X", "utf8"]
_lock = threading.RLock()
_proc = {}

# what a log line says about how far a job has got, latest first wins
STAGES = [
    (re.compile(r"web app data ready|scenario ready"), "done", "Results ready"),
    (re.compile(r"audited .*_change in"), "compare", "Comparing the two worlds"),
    (re.compile(r"building the world with the change"), "world2", "Building and auditing the world with the change"),
    (re.compile(r"building the world without the change"), "world1", "Building and auditing the world without the change"),
    (re.compile(r"audit (ready|finished)"), "report", "Writing the report"),
    (re.compile(r"sweeping the what-ifs"), "sweep", "Sweeping the what-ifs"),
    (re.compile(r"searching the smallest change"), "margins", "Searching the smallest change that collides"),
    (re.compile(r"scanning every pair"), "scan", "Finding every close encounter"),
    (re.compile(r"detections turned into tracks|road users, .* min"), "tracks", "Turning detections into tracks"),
    (re.compile(r"perception: frame"), "perception", "Finding road users in the video"),
    (re.compile(r"homography|converting"), "start", "Starting"),
]
PERC = re.compile(r"perception: frame (\d+)(?: of (\d+) \((\d+)%\))?, ([\d.]+) frames a second")


def _path(jid, ext="json"):
    return os.path.join(JOBS, "%s.%s" % (jid, ext))


def _save(job):
    os.makedirs(JOBS, exist_ok=True)
    tmp = _path(job["id"]) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(job, fh, indent=1)
    os.replace(tmp, _path(job["id"]))


def load(jid):
    try:
        return json.load(open(_path(jid), encoding="utf-8"))
    except (OSError, ValueError):
        return None


def create(kind, params):
    """kind: video | live | tracks. params are checked by the server before they get here."""
    jid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
    job = {"id": jid, "kind": kind, "params": params, "state": "queued", "created": time.time(),
           "started": None, "ended": None, "pid": None, "exit": None}
    with _lock:
        _save(job)
    kick()
    return job


def all_jobs():
    out = []
    if os.path.isdir(JOBS):
        for f in sorted(os.listdir(JOBS), reverse=True):
            if f.endswith(".json"):
                j = load(f[:-5])
                if j:
                    out.append(status(j))
    return out


def tail(jid, n=60):
    p = _path(jid, "log")
    if not os.path.exists(p):
        return []
    with open(p, "rb") as fh:
        fh.seek(0, 2)
        size = fh.tell()
        fh.seek(max(0, size - 20000))
        lines = fh.read().decode("utf-8", "replace").splitlines()
    return lines[-n:]


def status(job):
    """The job with its stage and progress read from its log."""
    lines = tail(job["id"], 400)
    stage, label, pct, fps = None, None, None, None
    for line in reversed(lines):
        for rx, key, text in STAGES:
            if rx.search(line):
                stage, label = key, text
                break
        if stage:
            break
    for line in reversed(lines):
        m = PERC.search(line)
        if m:
            pct = float(m.group(3)) if m.group(3) else None
            fps = float(m.group(4))
            break
    if stage != "perception":
        pct = fps = None                     # the percent and speed belong to reading the video only
    job = dict(job)
    job.update(stage=stage, stage_label=label, percent=pct, fps=fps, log=lines[-25:])
    return job


def _alive(pid):
    if not pid:
        return False
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/NH"], capture_output=True, text=True).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def kick():
    """Start the oldest queued job when nothing is running."""
    with _lock:
        jobs = [load(f[:-5]) for f in os.listdir(JOBS) if f.endswith(".json")] if os.path.isdir(JOBS) else []
        jobs = [j for j in jobs if j]
        for j in jobs:                         # a job whose process is gone was interrupted
            if j["state"] == "running" and j["id"] not in _proc and not _alive(j.get("pid")):
                j.update(state="interrupted", ended=time.time())
                _save(j)
        if any(j["state"] == "running" for j in jobs):
            return
        queued = sorted((j for j in jobs if j["state"] == "queued"), key=lambda j: j["created"])
        if not queued:
            return
        job = queued[0]
        log = open(_path(job["id"], "log"), "ab")
        flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
        p = subprocess.Popen(PY + [os.path.join(HERE, "run_job.py"), job["id"]], cwd=ROOT, stdout=log,
                             stderr=subprocess.STDOUT, creationflags=flags)
        _proc[job["id"]] = p
        job.update(state="running", started=time.time(), pid=p.pid)
        _save(job)
        threading.Thread(target=_wait, args=(job["id"], p, log), daemon=True).start()


def _wait(jid, p, log):
    code = p.wait()
    log.close()
    with _lock:
        _proc.pop(jid, None)
        job = load(jid)
        if job and job["state"] == "running":
            job.update(state="done" if code == 0 else "failed", exit=code, ended=time.time())
            _save(job)
    kick()


def cancel(jid):
    with _lock:
        job = load(jid)
        if not job:
            return None
        if job["state"] == "queued":
            job.update(state="cancelled", ended=time.time())
            _save(job)
        elif job["state"] == "running":
            pid = job.get("pid")
            if pid:
                if os.name == "nt":
                    subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True)
                else:
                    os.killpg(os.getpgid(pid), signal.SIGTERM)
            job.update(state="cancelled", ended=time.time())
            _save(job)
    kick()
    return job
