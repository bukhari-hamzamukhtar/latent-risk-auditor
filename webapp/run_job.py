"""
webapp/run_job.py  -  runs one audit job started from the app (see jobs.py). Not run by hand.

    video   footage file  -> src/audit.py video  (perception, tracks, the whole audit)
    live    camera stream -> src/audit.py live   (audited in chunks while it keeps recording)
    tracks  a CSV of tracks in metres -> src/convert_csv.py, then src/audit.py tracks
    scenario  a what-if for a whole scene -> src/scenario.py (both worlds built and audited)

Every step's output goes to the job's log, which the app reads for its progress bar. When the
audit is finished the app's result files are rebuilt, so the new site shows up at once.
"""
import glob, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PY = [sys.executable, "-E", "-P", "-X", "utf8"]


def run(args):
    print("$ " + " ".join(os.path.relpath(a, ROOT) if os.path.isabs(a) and a.startswith(ROOT) else a for a in args), flush=True)
    code = subprocess.call(PY + args, cwd=ROOT)
    if code:
        print("step failed with exit code %d" % code, flush=True)
        sys.exit(code)


def forget_video(p):
    """Privacy: once the audit has its tracks, the uploaded video is deleted unless the user ticked
    "keep the video". Tracks are positions in metres; no frame, face or number plate is kept. The
    camera's marked frame (for the map) lives with the camera file, not with the video."""
    if p.get("keep_video") or not p.get("file"):
        return
    if not glob.glob(os.path.join(ROOT, "data", "tracks", "*", p["name"] + ".npz")):
        return                                   # no tracks: keep the video so the audit can be run again
    up = os.path.abspath(os.path.join(ROOT, "data", "uploads"))
    f = os.path.abspath(p["file"])
    if os.path.commonpath([f, up]) != up:
        return                                   # only ever delete inside data/uploads
    for path in [f] + glob.glob(f + ".*"):
        try:
            os.remove(path)
            print("deleted the uploaded video %s (privacy: only the tracks are kept)" % os.path.basename(path), flush=True)
        except OSError as e:
            print("could not delete %s: %s" % (path, e), flush=True)
    meta = os.path.join(os.path.dirname(f), "upload.json")
    if os.path.exists(meta):                     # the upload is remembered as deleted, not as missing
        m = json.load(open(meta, encoding="utf-8"))
        m["deleted"] = True
        json.dump(m, open(meta, "w", encoding="utf-8"), indent=1)


def main(jid):
    job = json.load(open(os.path.join(ROOT, "results", "webapp", "jobs", jid + ".json"), encoding="utf-8"))
    p = job["params"]
    audit = os.path.join(ROOT, "src", "audit.py")
    common = ["--max-pairs", str(int(p.get("max_pairs", 4000)))]
    if job["kind"] == "video":
        run([audit, "video", p["file"], "--camera", p["camera"], "--name", p["name"], "--site", p["site"],
             "--stride", str(int(p.get("stride", 1))), "--detector", p.get("detector", "coco")] + common)
        forget_video(p)
    elif job["kind"] == "live":
        run([audit, "live", p["url"], "--camera", p["camera"], "--name", p["name"], "--site", p["site"],
             "--minutes", str(float(p.get("minutes", 10))), "--detector", p.get("detector", "coco")] + common)
    elif job["kind"] == "tracks":
        conv = [os.path.join(ROOT, "src", "convert_csv.py"), p["file"], "--name", p["name"], "--site", p["site"]]
        for k in ("fps", "city", "country", "sensor", "place_name"):
            if p.get(k):
                conv += ["--" + k.replace("_", "-"), str(p[k])]
        run(conv)
        run([audit, "tracks", p["name"]] + common)
    elif job["kind"] == "scenario":
        args = [os.path.join(ROOT, "src", "scenario.py"), p["file"], "--t0", str(float(p["t0"])),
                "--minutes", str(float(p["minutes"])), "--who", p["who"]]
        for k in ("kmh", "factor", "cap_kmh"):
            if p.get(k) is not None:
                args += ["--" + k.replace("_", "-"), str(float(p[k]))]
        run(args)
        print("scenario ready: " + p["tag"], flush=True)
        return                                   # simulated worlds never enter the site results
    else:
        sys.exit("unknown job kind " + job["kind"])
    run([os.path.join(HERE, "build.py")])


if __name__ == "__main__":
    main(sys.argv[1])
