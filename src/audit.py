"""
audit.py  -  the Latent Risk Auditor in one command: footage or tracks in, audit report out.

    # recorded video of a junction (camera file from mark_points.py, see docs/FILMING_GUIDE.md)
    python -E -P src/audit.py video junction.mp4 --camera cam.json --name PK_junction_1 --site PK1
    # a live camera stream: audited chunk by chunk while it keeps recording
    python -E -P src/audit.py live rtsp://camera/stream --camera cam.json --name gate --site GATE --minutes 10
    # recordings already converted to tracks (any dataset)
    python -E -P src/audit.py tracks TI_20250529_video-3 TI_20250529_video-1
    python -E -P src/audit.py dataset FLUID
    python -E -P src/audit.py dataset ind --max-pairs 4000   # after src/convert_ind.py

On its own, for every close encounter in the recording it tries every change the system knows
(arriving earlier or later, braking later, going faster or slower), in both directions, on both
road users, and searches the size of each change down to the smallest that still causes a
collision. It then ranks the near misses into the audit report, draws the worst, builds the
replay, and prints a short summary. Steps:

    perception (video only) -> conflict scan -> margin search -> PET for every near miss ->
    data-quality flags -> the what-if sweep (where and when) -> audit report page + replay page

Every step uses all cores (FYP_WORKERS, default 4) and is skipped when its output is already
newer than its input, so an interrupted audit (power cut, closed laptop) continues where it
stopped when the same command is run again. --redo forces every step.
"""
import argparse, glob, os, sys, time
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import tracks  # noqa: E402
ROOT = os.path.dirname(HERE)
RES = os.path.join(ROOT, "results")


def newer(out, *inputs):
    """True when `out` exists and is at least as new as every input (so the step can be skipped)."""
    if not os.path.exists(out):
        return False
    t = os.path.getmtime(out)
    return all(not os.path.exists(i) or os.path.getmtime(i) <= t for i in inputs)


def say(msg):
    print("[%s] %s" % (time.strftime("%H:%M:%S"), msg), flush=True)


def track_file(name):
    found = glob.glob(os.path.join(ROOT, "data", "tracks", "*", name + ".npz"))
    if not found:
        raise SystemExit("no data/tracks/*/%s.npz" % name)
    return found[0]


def audit_recordings(names, max_pairs, redo, ex, workers):
    """Scan, margins, PET and flags for each recording; returns the names that have margins."""
    import fill_pet, flag_reversals, run_margins, scan_conflicts
    done = []
    for name in names:
        trk = track_file(name)
        conf = os.path.join(RES, "conflicts", name + ".csv")
        marg = os.path.join(RES, "margins", name + ".csv")
        if redo or not newer(conf, trk):
            say("%s: scanning every pair of road users for close encounters" % name)
            out = scan_conflicts.scan_split(trk, ex, workers)
            say("%s: %d close encounters (%d with TTC <= 4 s)" % (name, out[2], out[3]))
        if redo or not newer(marg, conf):
            say("%s: searching the smallest change that collides, for every encounter" % name)
            n, n_out, sec = run_margins.run_split(name, max_pairs, ex, workers)[1:]
            say("%s: %d encounters replayed in %.0f s" % (name, n_out, sec))
        fill_pet.fill(marg)                       # both only touch rows that still need it
        flag_reversals.fill(marg)
        done.append(name)
    import scene_audit
    say("sweeping the what-ifs (timing, speed, braking) of every encounter")
    for name, n, sec in ex.map(scene_audit.one, done):
        say("%s: %s" % (name, "already swept" if n is None else "%d encounters swept in %.0f s" % (n, sec)))
    scene_audit.summary()
    return done


def build_outputs(names, ex):
    """Analysis, the audit report and the replay for every site the recordings belong to."""
    import analyze_margins as am, make_replay, make_report
    rows = am.load(None)
    sites = sorted({(r["dataset"], r["site"]) for r in rows if r["file"] in set(names)})
    pages = []
    import crash_flags
    for name in names:                                    # boxes that met like a real collision: for a person to check
        flagged = crash_flags.flag_file(name)
        if flagged:
            say("%s: %d possible crash%s for review (boxes met fast, one stopped abruptly, the other was jolted): %s"
                % (name, len(flagged), "" if len(flagged) == 1 else "es",
                   ", ".join("%s and %s at %.1f s" % (c["a_cls"], c["b_cls"], c["time_s"]) for c in flagged[:5])))
            import crash_reverse                          # from crash back to no crash: what would have prevented it
            for c in flagged[:5]:
                got = crash_reverse.one_case(name, int(c["a_id"]), int(c["b_id"]), float(c["time_s"]),
                                             c["dataset"], c["site"], c["a_cls"], c["b_cls"])
                if got:
                    say("   %s and %s at %.1f s: %s" % (c["a_cls"], c["b_cls"], c["time_s"], got["cause"]))
    for ds, site in sites:
        sr = [r for r in rows if r["dataset"] == ds and r["site"] == site]
        page = make_report.page(sr, ds, site, 40, 5)
        make_replay.build((ds, site, sr, 30))
        near = [r for r in sr if r["near"]]
        neither = sum(am.seen_by(r) == "neither" for r in near)
        say("%s %s: %d encounters examined, %d near misses, %d flagged by neither TTC nor PET"
            % (ds, site, sum(r["resolvable"] for r in sr), len(near), neither))
        if page:
            pages.append(page)
    pages.append(make_report.index_page(rows))           # every site ranked against the others
    return pages


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("mode", choices=["video", "live", "tracks", "dataset"])
    ap.add_argument("inputs", nargs="+", help="video file, stream address, recording names, or a dataset name")
    ap.add_argument("--camera"); ap.add_argument("--name"); ap.add_argument("--site", default="own")
    ap.add_argument("--minutes", type=float, default=10, help="live: length of each audited chunk")
    ap.add_argument("--stride", type=int, default=1, help="video: analyse every n-th frame")
    ap.add_argument("--detector", choices=["coco", "uvh", "yw", "pk", "gpu"], default="coco",
                    help="video/live: uvh adds South Asian vehicle classes (three-wheeler, LCV, ...), slower")
    ap.add_argument("--max-pairs", type=int, default=0, help="replay only the n most critical encounters per recording")
    ap.add_argument("--redo", action="store_true")
    a = ap.parse_args()
    workers = tracks.workers()
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=workers) as ex:
        if a.mode in ("video", "live"):
            import json, perception
            import numpy as np
            if not (a.camera and a.name):
                raise SystemExit("video and live need --camera cam.json and --name")
            cam = json.load(open(a.camera, encoding="utf-8"))
            H, err, how = perception.position_error(cam)
            say("homography: " + ("position error %.2f m median, %.2f m worst (%s)" % (float(np.median(err)), float(max(err)), how) if len(err) else how))
            minutes = a.minutes if a.mode == "live" else 0
            running = []
            for k, (rows, _) in enumerate(perception.detect(a.inputs[0], cam["fps"], a.stride, minutes, detector=a.detector)):
                name = a.name if not minutes else "%s_%03d" % (a.name, k)
                extra = {"camera": os.path.abspath(a.camera), "place": cam.get("place")}
                if not perception.to_tracks(rows, H, cam["fps"], name, a.site, a.inputs[0], extra, a.detector):
                    say("%s: no usable tracks" % name)
                    continue
                say("%s: %d detections turned into tracks" % (name, len(rows)))
                if minutes:
                    # live: audit the finished chunk in its own process, so detection keeps
                    # reading the stream instead of dropping frames while the audit runs
                    import subprocess
                    running.append(subprocess.Popen([sys.executable, "-E", "-P", os.path.abspath(__file__), "tracks", name,
                                                     "--max-pairs", str(a.max_pairs)]))
                    say("%s: audit started in the background" % name)
                else:
                    audit_recordings([name], a.max_pairs, True, ex, workers)
                    pages = build_outputs([name], ex)
                    say("audit ready: " + ", ".join(pages))
            for p in running:
                p.wait()
            return
        if a.mode == "dataset":
            folder = {"fluid": "fluid", "pneuma": "pneuma", "dhatrax": "dhatrax", "ind": "ind", "india": "india", "songdo": "songdo", "own": "own"}[a.inputs[0].lower()]
            names = sorted(os.path.basename(p)[:-4] for p in glob.glob(os.path.join(ROOT, "data", "tracks", folder, "*.npz")))
        else:
            names = a.inputs
        done = audit_recordings(names, a.max_pairs, a.redo, ex, workers)
        pages = build_outputs(done, ex)
    say("audit finished in %.0f s: %s" % (time.time() - t0, ", ".join(pages)))


if __name__ == "__main__":
    main()
