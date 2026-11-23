"""
gpu/show_results.py  -  one page with whatever the GPU tests have brought home so far.

    python -E -P gpu/show_results.py     ->  results/gpu_results.html

Reads results/open_vocab/partial (detections per photo, drawn Pakistani frames) and
results/track_refine/partial (stage checkpoints, summary, overlay video). Scores the detectors on
the Dhaka photos done so far, exactly as src/eval_detector.py scores the pipeline's detectors.
gpu/run_gpu.py rebuilds it after every checkpoint, so it fills in while the tests run.
"""

import glob
import html
import json
import os
import sys
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
FYP = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(FYP, "src"))
RES = os.path.join(FYP, "results")
OV = os.path.join(RES, "open_vocab", "partial")
FT = os.path.join(RES, "finetune")
TR = os.path.join(RES, "track_refine", "partial")

PROMPTS = {"car": "car", "bus": "bus", "truck": "truck", "pickup truck": "truck", "van": "car",
           "motorcycle": "motorcycle", "scooter": "motorcycle", "bicycle": "bicycle",
           "auto rickshaw": "three_wheeler", "cycle rickshaw": "three_wheeler",
           "motorcycle rickshaw": "three_wheeler", "three-wheeler": "three_wheeler",
           "loader rickshaw": "three_wheeler", "donkey cart": "other", "tractor trolley": "truck",
           "person": "pedestrian"}


# what the numbers mean, written once they were in (empty while the tests run)
READING = """<div style="background:#eef6ee;border:1px solid #b7d7b9;border-radius:6px;padding:10px 16px;margin:12px 0">
<h2 style="margin-top:4px">What it shows</h2>
<p><b>Pakistani video (23 Nov, 16:00): SAM3 is the detector; a detector trained on our frames does not carry to new
videos.</b> 176 hand-labelled frames from 64 Pakistani videos, 807 vehicles after merging 87 duplicate boxes (the
labelling suggestions sometimes put two boxes on one vehicle and both were named; every detector lost those as misses).
Every frame is scored by a model that never saw its video: train on half the videos, score the other half, swap.</p>
<table><tr><th>detector (vehicles on videos it never saw)</th><th>found</th><th>named right</th><th>boxes that are real</th></tr>
<tr><td>current (UVH-26 + COCO)</td><td>60%</td><td>53%</td><td>72%</td></tr>
<tr><td>YOLO-World merge</td><td>65%</td><td>56%</td><td>75%</td></tr>
<tr><td>YOLO11s fine-tuned on Dhaka-AI, then on our frames</td><td>56%</td><td>47%</td><td>76%</td></tr>
<tr><td>YOLO11m from COCO, our frames + SAM3 boxes on 846 more frames</td><td>52%</td><td>45%</td><td>68%</td></tr>
<tr><td><b>SAM3, threshold chosen on the other half</b></td><td><b>77%</b></td><td><b>73%</b></td><td><b>81%</b></td></tr>
<tr><td><b>SAM3 at 0.40 (the GPU detector's setting)</b></td><td><b>86%</b></td><td><b>79%</b></td><td><b>71%</b></td></tr></table>
<p class=muted>The trained models score 98% found on frames of the videos they trained on and about 52-56% on the other
half: each video is a different camera, and 30 videos per half are too few for a detector to generalise from. SAM3 needs
no training. Showing it each frame as four larger quarter tiles, or asking it ten more names (motorbike, rickshaw, SUV ...),
added nothing (F1 0.794 to 0.801). Its misses are tiny, dark and blurred vehicles: it finds 92% of those larger than 80 px.
SAM3 runs on the account's Colab GPU from the pipeline and the app (<code>--detector gpu</code>; Kaggle if Colab is busy,
this laptop if neither answers): an 8-second test clip came back in 6.5 minutes and became 74 tracks.</p>
<p><b>SAM3 (23 Nov, 12:05): the strongest zero-shot detector, and now the labelling helper.</b> Asked fifteen road-user
names, with no training, SAM3 finds 80% of road users on the 600 held-out Dhaka photos and names 75% right (threshold
0.5, fixed in advance; 65% of its boxes real), against 58% / 46% for the YOLO-World merge. On 74 hand-labelled Pakistani
frames it finds 72% and names 68% (the merge: 74% / 64%, with more real boxes). It needs a GPU (1.8 s a frame on a T4
after encoding each picture once instead of once per name, 32 s before), so it labels, it does not run in the pipeline:
its 380 finds the detector missed are in the labelling tool for a person to confirm.</p>
<p><b>Newest (23 Nov, 11:00): fine-tuning on Dhaka works on Dhaka and fails on Pakistani video.</b> YOLO11s fine-tuned on
1,790 Dhaka-AI photos finds 78% of road users on 600 held-out Dhaka photos and names 75% right (78% of its boxes real),
far above every zero-shot detector. On 66 Pakistani frames labelled by hand (398 vehicles) the same model finds 45% and
names 40%, while the zero-shot YOLO-World merge finds 73% and names 63%, and the current detector 65% / 58%. It learned
Dhaka's photographs, not South Asian traffic in general. The next model trains on Pakistani frames too; the YOLO-World
merge stays the detector for Pakistani footage until then. (Bias, stated: the Pakistani labels began from the merge's own
boxes, which favours it a little; not by 28 points.)</p>
<p><b>Detector: the merge of YOLO-World and UVH-26 is better on every road user, and it held up on photos it was not
chosen on.</b> The rule: YOLO-World large (it reads vehicle names, confidence 0.25), plus the UVH-26 + COCO boxes where
YOLO-World found nothing, and UVH-26's name wherever UVH-26 says three-wheeler or two-wheeler (YOLO-World calls an
enclosed CNG a car and many motorbikes bicycles). It is now <code>--detector yw</code> in the pipeline and the third
choice on the web app's Add page.</p>
<table><tr><th></th><th>found</th><th>named right</th><th>boxes that are real</th></tr>
<tr><td>standard detector (COCO), pipeline default</td><td>38%</td><td>27%</td><td>not measured</td></tr>
<tr><td>UVH-26 + COCO (South Asian classes)</td><td>45% / 44%</td><td>35% / 34%</td><td>65% / 64%</td></tr>
<tr><td><b>the merge with YOLO-World</b></td><td><b>57% / 58%</b></td><td><b>46% / 46%</b></td><td><b>65% / 65%</b></td></tr></table>
<p class=muted>First number: the 600 validation photos the rule was chosen on. Second: 600 Dhaka-AI training photos drawn
once with seed 0 and scored once, after the rule was fixed. They agree, so the gain is not an effect of choosing.
On the held-out photos auto rickshaws are named right 23% of the time against 7%, pedal rickshaws 18% against 1%,
motorbikes 40% against 32%, buses 51% against 32%.</p>
<p><b>Cost:</b> YOLO-World large takes 1.6 s a photo on this laptop's CPU, against 0.33 s for UVH-26 + COCO, so on a
laptop it suits short clips; on a GPU it takes 0.03 s. The small and medium sizes are being measured now.</p>
<p><b>Grounding DINO: drop it.</b> It finds fewer road users than the current detector at every threshold, and on the
Pakistani frames it names ordinary cars "donkey cart".</p>
<p><b>Tracking: CoTracker3 is worth adding, SAM2 is not.</b> Across all 29 road users followed for at least a second,
CoTracker3 halves the ground point's jitter (0.0213 to 0.0108). On the 8 longest, cleanest tracks the box is already
steady and CoTracker3 does not beat it. SAM2 masks were the jumpiest (0.0091) and cost 0.03 s per road user per frame.
Steadier is not yet shown to be more accurate: this clip has no true positions.
The bigger problem on this Pakistani CCTV clip is that ByteTrack broke it into 100 tracks, of which only 29 last a second.</p>
</div>"""


def read_jsonl(p):
    out = {}
    if os.path.exists(p):
        for line in open(p, encoding="utf-8"):
            try:
                d = json.loads(line)
                out[d["img"]] = d["dets"]
            except ValueError:
                pass
    return out


def detector_rows():
    import eval_detector as ed
    rows = []
    base = os.path.join(RES, "detector_eval.json")
    if os.path.exists(base):
        for r in json.load(open(base, encoding="utf-8")):
            rows.append((r["detector"] + " (all 600 photos)", r))
    allimg = sorted(glob.glob(os.path.join(ed.DATA, "images", "val", "*")))
    for tag, label, thr in (("yoloworld", "YOLO-World v2 L, zero-shot", 0.25), ("gdino", "Grounding DINO B, zero-shot", 0.30)):
        dets = read_jsonl(os.path.join(OV, tag + ".jsonl"))
        if not dets:
            continue
        imgs = [p for p in allimg if os.path.basename(p) in dets]

        def run(img, path, dets=dets, thr=thr):
            return [(PROMPTS[n], s, [x1, y1, x2, y2]) for n, s, x1, y1, x2, y2 in dets.get(os.path.basename(path), [])
                    if s >= thr and PROMPTS.get(n) not in ("pedestrian", "other")]
        run.wants_path = True
        r = ed.evaluate(label, run, imgs)
        rows.append(("%s, conf >= %.2f (%d of %d photos so far)" % (label, thr, len(imgs), len(allimg)), r))
    return rows


def score_table(P):
    groups = list(P[0]["groups"])
    t = ["<table><tr><th>detector</th><th>found</th><th>named right</th><th>boxes that are real</th><th>F1</th>"
         + "".join("<th>%s</th>" % html.escape(g) for g in groups) + "</tr>"]
    for r in P:
        t.append("<tr><td>%s</td><td><b>%.0f%%</b></td><td><b>%.0f%%</b></td><td><b>%.0f%%</b></td><td>%.2f</td>%s</tr>" % (
            html.escape(r["detector"]), r["found_pct"], r["named_pct"], r["precision_pct"], r["f1"],
            "".join("<td>%.0f / %.0f</td>" % (v["found_pct"], v["named_pct"]) for v in r["groups"].values())))
    return "".join(t) + "</table>"


def pct_cell(g):
    return "<td>%.0f%% / %.0f%%</td>" % (g["found_pct"], g["named_pct"])


def pk_folds_section():
    """Every finished Pakistani frame, scored by models that never saw its video (src/eval_folds.py),
    and where the fold runs are while they train."""
    import glob as _g
    d = os.path.join(RES, "pk_folds")
    out = ["<h2>0. Pakistani video: trained on half the videos, scored on the other half</h2>"]
    runs = []
    for tag in sorted({os.path.basename(x)[:-1] for x in _g.glob(os.path.join(FT, "pk*")) if os.path.isdir(x)}):
        for f in "AB":
            pg = os.path.join(FT, tag + f, "partial", "progress.json")
            if os.path.exists(pg):
                g = json.load(open(pg, encoding="utf-8"))
                runs.append("<tr><td>%s fold %s</td><td>%s %s</td></tr>" % (html.escape(tag), f, html.escape(str(g.get("stage"))),
                            "epoch %s/%s" % (g.get("epoch"), g.get("epochs")) if g.get("epoch") else ""))
    if runs:
        out.append("<table><tr><th>run</th><th>stage</th></tr>" + "".join(runs) + "</table>")
    files = sorted(_g.glob(os.path.join(d, "pk*_*.json")), key=os.path.getmtime)
    files = [f for f in files if "_dets_" not in f and "extra_" not in os.path.basename(f)]
    seen, rows = set(), []
    for f in files:
        r = json.load(open(f, encoding="utf-8"))
        for row in r["rows"]:
            if row["detector"] not in seen:
                seen.add(row["detector"])
                rows.append(row)
    if not rows:
        out.append("<p class=muted>No scores yet: the fold models are training.</p>")
        return "".join(out)
    v = r.get("vehicles", {})
    out.append("<p class=muted>%d frames from 64 videos, %s vehicles (half A %s, half B %s); people and riders left out. "
               "Each fine-tuned model is scored only on the half whose videos it never saw; its confidence threshold "
               "comes from the other half.</p>" % (r["frames"], v.get("A", 0) + v.get("B", 0), v.get("A"), v.get("B")))
    t = ["<table><tr><th>detector</th><th>found</th><th>named right</th><th>boxes that are real</th><th>F1</th>"
         "<th>half A found / named</th><th>half B found / named</th></tr>"]
    for row in rows:
        t.append("<tr><td>%s</td><td>%.1f%%</td><td>%.1f%%</td><td>%.1f%%</td><td>%.3f</td><td>%.0f / %.0f</td><td>%.0f / %.0f</td></tr>" % (
            html.escape(row["detector"]), row["found_pct"], row["named_pct"], row["precision_pct"], row["f1"],
            row["half_A"]["found_pct"], row["half_A"]["named_pct"], row["half_B"]["found_pct"], row["half_B"]["named_pct"]))
    out.append("".join(t) + "</table>")
    return "".join(out)


def main():
    parts = []
    # ---------------------------------------------------------------- detectors
    try:
        rows = detector_rows()
    except Exception as e:                         # noqa: BLE001  the page must always build
        rows = []
        parts.append("<p class=err>Scoring failed: %s</p>" % html.escape(str(e)))
    prog_ov = {}
    if os.path.exists(os.path.join(OV, "progress.json")):
        prog_ov = json.load(open(os.path.join(OV, "progress.json"), encoding="utf-8"))
    # ---------------------------------------------------------------- Pakistani video, two-fold (src/eval_folds.py)
    try:
        parts.append(pk_folds_section())
    except Exception as e:                         # noqa: BLE001  the page must always build
        parts.append("<p class=err>Pakistani fold table failed: %s</p>" % html.escape(str(e)))
    parts.append("<h2>1. Finding South Asian vehicles: detectors that read vehicle names</h2>")
    parts.append("<p class=muted>Stage: <b>%s</b> %s</p>" % (html.escape(str(prog_ov.get("stage", "not started"))),
                 "(%s of %s)" % (prog_ov.get("done"), prog_ov.get("total")) if "done" in prog_ov else ""))
    prec = os.path.join(RES, "open_vocab", "precision.json")
    held = os.path.join(RES, "open_vocab", "heldout.json")
    if os.path.exists(prec):
        P = json.load(open(prec, encoding="utf-8"))
        parts.append(score_table(P))
        parts.append("<p class=muted>All 600 Dhaka-AI validation photos, IoU 0.5. Road-user columns: found / named right (%). "
                     "'Boxes that are real' counts boxes matching a labelled object; Dhaka-AI leaves some distant and parked "
                     "vehicles unlabelled, so it is a lower bound, the same for every row.</p>")
        parts.append("<h3>1b. The chosen rule on 600 photos it was not chosen on (Dhaka-AI training photos, seed 0)</h3>")
        if os.path.exists(held):
            parts.append(score_table(json.load(open(held, encoding="utf-8"))))
        else:
            parts.append("<p class=muted>Running.</p>")
        rows = []
    if rows:
        groups = [g["group"] for g in rows[0][1]["groups"]]
        t = ["<table><tr><th>detector</th>" + "".join("<th>%s</th>" % html.escape(g) for g in groups) + "<th>all</th></tr>"]
        for label, r in rows:
            n = sum(g["n"] for g in r["groups"])
            tot = (100.0 * sum(g["found"] for g in r["groups"]) / max(n, 1), 100.0 * sum(g["named_right"] for g in r["groups"]) / max(n, 1))
            t.append("<tr><td>%s</td>%s<td><b>%.0f%% / %.0f%%</b></td></tr>" % (
                html.escape(label), "".join(pct_cell(g) for g in r["groups"]), tot[0], tot[1]))
        t.append("</table><p class=muted>Each cell: found / named right, on Dhaka-AI validation photos (IoU 0.5). "
                 "The first rows are the pipeline's current detectors on all 600 photos.</p>")
        parts.append("".join(t))
    # Pakistani frames
    pkz = os.path.join(OV, "pk.zip")
    pkdir = os.path.join(RES, "open_vocab", "pk")
    if os.path.exists(pkz):
        try:
            zipfile.ZipFile(pkz).extractall(os.path.join(RES, "open_vocab"))
        except zipfile.BadZipFile:
            pass
    pics = sorted(glob.glob(os.path.join(pkdir, "*.jpg")))
    if pics:
        parts.append("<h3>Pakistani frames (%d so far): left YOLO-World, right Grounding DINO</h3><div class=grid>" % len(pics))
        for p in pics[:40]:
            rel = os.path.relpath(p, RES).replace(os.sep, "/")
            parts.append("<a href='%s'><img src='%s' loading=lazy></a>" % (rel, rel))
        parts.append("</div>")
    # ---------------------------------------------------------------- trackers
    parts.append("<h2>2. Following road users: boxes, SAM2 masks, CoTracker3 points</h2>")
    prog = {}
    if os.path.exists(os.path.join(TR, "progress.json")):
        prog = json.load(open(os.path.join(TR, "progress.json"), encoding="utf-8"))
    parts.append("<p class=muted>Clip: Lahore Safe City accident video, 8 s. Stage: <b>%s</b></p>" % html.escape(str(prog.get("stage", "not started"))))
    sp = os.path.join(TR, "track_refine.json")
    if os.path.exists(sp):
        s = json.load(open(sp, encoding="utf-8"))
        rows = [("GPU", s.get("gpu")), ("road users tracked by ByteTrack (at least 1 s)", "%s (%s fragments under 1 s)" % (s["bytetrack_tracks_1s"], s["bytetrack_fragments_under_1s"])),
                ("compared on the same road users", s.get("compared_road_users")),
                ("ground-point jitter, box bottom (lower is steadier)", s.get("median_jitter_box")),
                ("ground-point jitter, SAM2 mask", s.get("median_jitter_sam2")),
                ("ground-point jitter, CoTracker3 points", s.get("median_jitter_cotracker")),
                ("SAM2 time", "%s s (%s s per road user per frame)" % (s.get("sam2_seconds"), s.get("sam2_s_per_user_frame"))),
                ("CoTracker3 time", "%s s for %s points" % (s.get("cotracker_seconds"), s.get("cotracker_points")))]
        parts.append("<table>" + "".join("<tr><td>%s</td><td><b>%s</b></td></tr>" % (html.escape(a), html.escape(str(b))) for a, b in rows) + "</table>")
        parts.append("<p class=muted>Jitter: the median size of a ground point's frame-to-frame acceleration, as a share of the road user's height.</p>")
        rows2 = [("ByteTrack tracks in all", s.get("bytetrack_tracks")),
                 ("missing frames inside the 1 s tracks", s.get("bytetrack_missing_frames_inside_tracks")),
                 ("jitter on all %s road users: box bottom" % s["bytetrack_tracks_1s"], s.get("median_jitter_box_all")),
                 ("jitter on all %s road users: CoTracker3" % s["bytetrack_tracks_1s"], s.get("median_jitter_cotracker_all"))]
        parts.append("<table>" + "".join("<tr><td>%s</td><td><b>%s</b></td></tr>" % (html.escape(a), html.escape(str(b))) for a, b in rows2) + "</table>")
        per = [r for r in s.get("per_road_user", []) if r.get("jit_sam2") is not None]
        if per:
            f = lambda v: "-" if v is None else "%.4f" % v
            parts.append("<h3>The %d road users all three followed</h3><table><tr><th>id</th><th>type</th><th>frames</th>"
                         "<th>box bottom</th><th>SAM2 mask</th><th>CoTracker3</th></tr>" % len(per)
                         + "".join("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
                             r["id"], html.escape(r["cls"]), r["frames"], f(r["jit_box"]), f(r["jit_sam2"]), f(r["jit_cotracker"])) for r in per)
                         + "</table>")
    if os.path.exists(os.path.join(TR, "overlay.mp4")):
        parts.append("<p><a href='track_refine/partial/overlay.mp4'>Overlay video</a> (white dot: box; coloured dot: SAM2; cross: CoTracker3)</p>")
    # ---------------------------------------------------------------- fine-tuning on Dhaka-AI
    FT = os.path.join(RES, "finetune")
    runs = []
    for tag, label in (("s", "YOLO11s, starting from COCO"), ("m", "YOLO11m, starting from COCO")):
        for where, folder in (("Colab", os.path.join(FT, "colab_" + tag, "partial")), ("Kaggle", os.path.join(FT, "fyp-ft-" + tag))):
            pj, rc = os.path.join(folder, "progress.json"), os.path.join(folder, "%s_results.csv" % tag)
            if not (os.path.exists(pj) or os.path.exists(rc)):
                continue
            prog = json.load(open(pj, encoding="utf-8")) if os.path.exists(pj) else {}
            last = ""
            if os.path.exists(rc):
                import csv
                rows = list(csv.DictReader(open(rc, encoding="utf-8")))
                if rows:
                    r = {k.strip(): v for k, v in rows[-1].items()}
                    b = max(rows, key=lambda q: float({k.strip(): v for k, v in q.items()}.get("metrics/mAP50-95(B)", 0)))
                    b = {k.strip(): v for k, v in b.items()}
                    last = "epoch %s: mAP50 %.3f, mAP50-95 %.3f (best so far %.3f at epoch %s)" % (
                        r.get("epoch"), float(r.get("metrics/mAP50(B)", 0)), float(r.get("metrics/mAP50-95(B)", 0)),
                        float(b.get("metrics/mAP50-95(B)", 0)), b.get("epoch"))
            runs.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
                html.escape(label), where, html.escape(str(prog.get("stage", ""))) + (
                    " %s/%s" % (prog.get("epoch"), prog.get("epochs")) if prog.get("epoch") else ""), html.escape(last)))
    if runs:
        parts.append("<h2>3. Fine-tuning on Dhaka-AI's labelled photos (training now)</h2>"
                     "<table><tr><th>model</th><th>where</th><th>stage</th><th>validation scores</th></tr>" + "".join(runs) + "</table>"
                     "<p class=muted>Trained on 1,790 Dhaka-AI training photos; the 600 validation photos pick the best epoch "
                     "and the confidence threshold; the 600 held-out photos are scored once at the end, in the same table as above.</p>")
    sc = os.path.join(FT, "scores.json")
    if os.path.exists(sc):
        P = [dict(r["held"], detector=r["detector"] + " (held-out)") for r in json.load(open(sc, encoding="utf-8"))]
        if P:
            parts.append(score_table(P))
    page = ("<!doctype html><meta charset=utf-8><title>GPU test results</title><style>"
            "body{font:15px/1.5 Segoe UI,system-ui,sans-serif;max-width:1180px;margin:24px auto;padding:0 16px;color:#1d232b;background:#fafbfc}"
            "table{border-collapse:collapse;margin:8px 0;font-size:13px}td,th{border:1px solid #d5dbe3;padding:5px 8px;text-align:left}"
            "th{background:#eef2f7}.muted{color:#5b6573;font-size:13px}.grid{display:grid;grid-template-columns:repeat(2,1fr);gap:8px}"
            ".grid img{width:100%;border-radius:4px}.err{color:#b42318}</style>"
            "<h1>GPU test results</h1><p class=muted>Updated " + time.strftime("%Y-%m-%d %H:%M:%S")
            + ". This page fills in while the tests run.</p>" + READING + "".join(parts))
    out = os.path.join(RES, "gpu_results.html")
    open(out, "w", encoding="utf-8").write(page)
    print("->", out)


if __name__ == "__main__":
    main()
