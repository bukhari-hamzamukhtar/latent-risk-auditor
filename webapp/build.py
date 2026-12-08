"""
webapp/build.py  -  turns the audit results into the small files the web app reads.

    python -E -P -X utf8 webapp/build.py          # rebuild only what is out of date
    python -E -P -X utf8 webapp/build.py --redo   # rebuild everything

The server runs this when it starts, so by hand it is only needed after an audit finishes while
the server is running (or press "Refresh results" in the app). Nothing here computes a new
result: every number comes from results/margins (the margin search), results/scene (the what-if
sweep) and data/tracks (the positions), so the app shows exactly what the audit found.

Writes results/webapp/:
    sites.json                  every site: name, place, numbers, recordings, picture
    events/<ds>__<site>.json    every near miss: when, where, who, the smallest change, TTC, PET
    heat/<ds>__<site>.json      where the what-if sweep found crashes, per 2 m square per hour
    bg/<key>.jpg|png + .json    the picture of each place and its world-to-pixel map

Pictures, and what may be shown where:
    inD       the dataset's aerial photo of each recording. inD's licence forbids passing the
              data on, so these never leave this computer ("public": false).
    FLUID     the junction's georeferenced aerial photo (CC BY 4.0).
    DhaTraX   the CCTV camera's own view and its calibration (CC BY 4.0): road users are drawn
              where the camera saw them, through the inverse of the published homography.
    pNEUMA    no photo is published, so a map is drawn from where road users drove.
"""
import argparse, glob, io, json, os, re, sys, time, zipfile

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "src")
sys.path.insert(0, SRC)
import analyze_margins as am  # noqa: E402
import run_margins, tracks  # noqa: E402

OUT = os.path.join(ROOT, "results", "webapp")
CELL = 2.0               # metres; side of a square of the risk map
MAX_W = 1600             # pixels; pictures are scaled down to this width

PLACE = {"FLUID": ("Xuancheng", "China", "drone"), "pNEUMA": ("Athens", "Greece", "drone swarm"),
         "DhaTraX": ("Dhaka", "Bangladesh", "pole CCTV"), "inD": ("Aachen", "Germany", "drone"),
         "India": ("Delhi", "India", "drone"), "Songdo": ("Songdo", "South Korea", "drone swarm"),
         "OWN": ("Pakistan", "Pakistan", "own camera")}
SITE_NAME = {("inD", "loc1"): "Bendplatz", ("inD", "loc2"): "Frankenburg", ("inD", "loc3"): "Heckstrasse",
             ("inD", "loc4"): "ASEAG depot", ("DhaTraX", "BM"): "Bangla Motors", ("DhaTraX", "BS"): "BS road",
             ("DhaTraX", "INT"): "INT road", ("FLUID", "FI"): "Junction FI", ("FLUID", "FIDRT"): "Junction FIDRT",
             ("FLUID", "TI"): "Junction TI",
             ("India", "DEL2"): "Delhi road 2", ("India", "DEL3"): "Delhi road 3", ("India", "DEL4"): "Delhi road 4",
             ("India", "DEL5"): "Delhi road 5", ("India", "NDA1"): "Noida road 1", ("India", "NDA2"): "Noida road 2"}
SITE_NAME.update({("pNEUMA", "d%d" % k): "City centre, drone %d" % k for k in range(1, 11)})
LICENCE = {"FLUID": "FLUID, Figshare 29974954, CC BY 4.0", "pNEUMA": "pNEUMA, Barmpounakis and Geroliminis 2020, CC BY 4.0",
           "DhaTraX": "DhaTraX, Zenodo 22157752, CC BY 4.0",
           "inD": "inD, Bock et al. 2020, levelXdata: non-commercial research use, not to be passed on",
           "India": "Delhi NCR trajectories, Ali, Rao, Bhaskar and Chatterjee 2025, Zenodo 17745347, CC BY 4.0",
           "Songdo": "Songdo Traffic, Fonod, Cho, Yeo and Geroliminis 2025, Zenodo 13828384, CC BY 4.0"}
PUBLIC = {"FLUID": True, "pNEUMA": True, "DhaTraX": True, "inD": False, "India": True, "Songdo": True, "OWN": False}
DAYS = {"monday": "Mon", "tuesday": "Tue", "tuesdays": "Tue", "wednesday": "Wed", "thursday": "Thu", "friday": "Fri"}


def newer(out, *inputs):
    if not os.path.exists(out):
        return False
    t = os.path.getmtime(out)
    return all(os.path.getmtime(i) <= t for i in inputs if os.path.exists(i))


def say(msg):
    print("[%s] %s" % (time.strftime("%H:%M:%S"), msg), flush=True)


def wjson(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, separators=(",", ":"), allow_nan=False)
    os.replace(tmp, path)


def fin(v, nd=2):
    """A JSON-safe number: None for inf or nan."""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return round(v, nd) if np.isfinite(v) else None


def track_path(file):
    found = glob.glob(os.path.join(ROOT, "data", "tracks", "*", file + ".npz"))
    return found[0] if found else None


def track_meta(file):
    p = track_path(file)
    if not p:
        return {}
    with np.load(p, allow_pickle=False) as z:
        return json.loads(str(z["meta"]))


# ---------------------------------------------------------------- recordings and their clocks

def clip_start(ds, file, meta):
    """The real date and time the recording starts, where the data says it: ISO text, and whether
    the time of day is known (FLUID gives only the day). None when nothing is known."""
    m = re.search(r"(20\d\d)(\d\d)(\d\d)(\d\d)(\d\d)(\d\d)", file)
    if m:                                             # DhaTraX hours
        y, mo, d, h, mi, s = m.groups()
        return "%s-%s-%sT%s:%s:%s" % (y, mo, d, h, mi, s), True
    m = re.search(r"(20\d\d)(\d\d)(\d\d)_d\d+_(\d\d)(\d\d)_", file)
    if m:                                             # pNEUMA flights
        y, mo, d, h, mi = m.groups()
        return "%s-%s-%sT%s:%s:00" % (y, mo, d, h, mi), True
    m = re.search(r"^(20\d\d)-(\d\d)-(\d\d)_", file)
    if m and meta.get("start_local_time") is not None:  # Songdo sessions: local time of the first frame
        sec = int(meta["start_local_time"])
        return "%s-%s-%sT%02d:%02d:%02d" % (m.group(1), m.group(2), m.group(3), sec // 3600, sec % 3600 // 60, sec % 60), True
    m = re.search(r"(20\d\d)(\d\d)(\d\d)_video", file)
    if m:                                             # FLUID: the day only
        return "%s-%s-%sT00:00:00" % m.groups(), False
    return None, False


def clip_label(ds, file, meta):
    """A human name for a recording, shown as the clip's name in the app."""
    if ds == "inD":
        rid = file.split("_")[-1]
        info = ind_meta(rid)
        day = DAYS.get(str(info.get("weekday", "")).strip().lower(), "")
        hour = info.get("startTime")
        when = ("%s %02d:00" % (day, int(hour))) if day and hour not in (None, "") and str(hour) != "nan" else day
        return "Recording %s" % rid, when
    m = re.search(r"(20\d\d)(\d\d)(\d\d)(\d\d)(\d\d)(\d\d)", file)
    if m:                                             # DhaTraX: one file per hour of CCTV
        y, mo, d, h, mi, _ = m.groups()
        return "%s:%s" % (h, mi), "%s-%s-%s" % (y, mo, d)
    m = re.search(r"(20\d\d)(\d\d)(\d\d)_d\d+_(\d\d)(\d\d)_(\d\d)(\d\d)", file)
    if m:                                             # pNEUMA: half-hour flights
        y, mo, d, h0, m0, h1, m1 = m.groups()
        return "%s:%s to %s:%s" % (h0, m0, h1, m1), "%s-%s-%s" % (y, mo, d)
    m = re.search(r"(20\d\d)(\d\d)(\d\d)_video-?(\d*)", file)
    if m:                                             # FLUID: drone flights
        y, mo, d, k = m.groups()
        return "Flight %s" % (k or "1"), "%s-%s-%s" % (y, mo, d)
    return file, ""


_IND = {}


def ind_meta(rid):
    if rid not in _IND:
        import csv
        found = glob.glob(os.path.join(ROOT, "data", "ind", "**", "%s_recordingMeta.csv" % rid), recursive=True)
        _IND[rid] = next(csv.DictReader(open(found[0], encoding="utf-8"))) if found else {}
    return _IND[rid]


def frame_offset(ds, meta, ref_meta):
    """Metres to add to this recording's positions to place them in the site's reference frame.
    Only pNEUMA needs it: each flight's frame has its own origin (equirectangular, lat0 lon0)."""
    if ds != "pNEUMA":
        return 0.0, 0.0
    pat = r"lat (-?[\d.]+) lon (-?[\d.]+)"
    a, b = re.search(pat, meta.get("frame", "")), re.search(pat, ref_meta.get("frame", ""))
    if not (a and b):
        return 0.0, 0.0
    lat, lon = float(a.group(1)), float(a.group(2))
    lat0, lon0 = float(b.group(1)), float(b.group(2))
    k = 6371000.0 * np.pi / 180.0
    return (lon - lon0) * np.cos(np.radians(lat0)) * k, (lat - lat0) * k


# ---------------------------------------------------------------- pictures

def save_picture(im, key, H, kind, credit, public, fmt="JPEG"):
    """Scale a picture down to MAX_W and record the world-to-pixel map that goes with it."""
    W, Hh = im.size
    f = min(1.0, MAX_W / float(W))
    if f < 1.0:
        im = im.resize((int(round(W * f)), int(round(Hh * f))), Image.LANCZOS)
        H = np.diag([f, f, 1.0]) @ H
    os.makedirs(os.path.join(OUT, "bg"), exist_ok=True)
    ext = "jpg" if fmt == "JPEG" else "png"
    path = os.path.join(OUT, "bg", "%s.%s" % (key, ext))
    if fmt == "JPEG":
        im.convert("RGB").save(path, "JPEG", quality=84, optimize=True, progressive=True)
    else:
        im.save(path, "PNG", optimize=True)
    thumb = im.copy()
    thumb.thumbnail((560, 560))
    thumb.convert("RGB").save(os.path.join(OUT, "bg", "%s_thumb.jpg" % key), "JPEG", quality=80, optimize=True)
    info = {"key": key, "url": "/bg/%s.%s" % (key, ext), "thumb": "/bg/%s_thumb.jpg" % key, "w": im.size[0],
            "h": im.size[1], "H": [[float(v) for v in row] for row in H], "kind": kind, "credit": credit, "public": public}
    wjson(os.path.join(OUT, "bg", key + ".json"), info)
    return info


def picture_ind(rid):
    key = "inD_%s" % rid
    out = os.path.join(OUT, "bg", key + ".json")
    src = glob.glob(os.path.join(ROOT, "data", "ind", "**", "%s_background.png" % rid), recursive=True)
    if not src:
        return None
    if newer(out, src[0]):
        return json.load(open(out, encoding="utf-8"))
    s = float(ind_meta(rid)["orthoPxToMeter"]) * 12.0     # the published backgrounds are 12x smaller than the video
    H = np.array([[1.0 / s, 0, 0], [0, -1.0 / s, 0], [0, 0, 1.0]])
    return save_picture(Image.open(src[0]), key, H, "aerial", "inD aerial photo, recording %s" % rid, False)


def picture_fluid(site):
    key = "FLUID_%s" % site
    out = os.path.join(OUT, "bg", key + ".json")
    tif = os.path.join(ROOT, "data", "fluid", site, "map", site + ".tif")
    if not os.path.exists(tif):
        return None
    if newer(out, tif):
        return json.load(open(out, encoding="utf-8"))
    Image.MAX_IMAGE_PIXELS = None
    im = Image.open(tif)
    t = im.tag_v2
    if 34264 in t:                                     # ModelTransformationTag: a full affine map
        M = [float(v) for v in t[34264]]
        A = np.array([[M[0], M[1], M[3]], [M[4], M[5], M[7]], [0, 0, 1.0]])
    else:                                              # tie point + pixel scale
        tie, sc = [float(v) for v in t[33922]], [float(v) for v in t[33550]]
        A = np.array([[sc[0], 0, tie[3] - tie[0] * sc[0]], [0, -sc[1], tie[4] + tie[1] * sc[1]], [0, 0, 1.0]])
    if im.mode == "RGBA":                              # masked parts of the photo: dark, like the page
        base = Image.new("RGB", im.size, (21, 25, 31))
        base.paste(im, mask=im.split()[3])
        im = base
    return save_picture(im, key, np.linalg.inv(A), "aerial", "FLUID aerial photo, junction %s" % site, True)


def picture_dhatrax(site, any_file):
    key = "DhaTraX_%s" % site
    out = os.path.join(OUT, "bg", key + ".json")
    zp = os.path.join(ROOT, "data", "dhatrax", "Homography.zip")
    if not os.path.exists(zp):
        return None
    if newer(out, zp):
        return json.load(open(out, encoding="utf-8"))
    m = re.search(r"homography (.+?\.json)", track_meta(any_file).get("frame", ""))
    if not m:
        return None
    with zipfile.ZipFile(zp) as z:
        names = z.namelist()
        jn = next(n for n in names if os.path.basename(n) == m.group(1))
        d = json.loads(z.read(jn))
        im = Image.open(io.BytesIO(z.read(jn[:-5] + "_frame_0.png")))
    Hn = np.array(d["homography"]["H_image_norm_to_final_world"], float)
    H = np.diag([im.size[0], im.size[1], 1.0]) @ np.linalg.inv(Hn)
    return save_picture(im, key, H / H[2, 2], "cctv", "DhaTraX CCTV camera view, %s" % site, True)


def picture_camera(ds, site, meta):
    """Own footage: the frame the ground points were marked on, through the inverse homography."""
    cp = meta.get("camera")
    cam = json.load(open(cp, encoding="utf-8")) if cp and os.path.exists(cp) else None
    if not cam or not cam.get("frame_image"):
        return None
    img_path = os.path.join(os.path.dirname(cp), cam["frame_image"])
    if not os.path.exists(img_path):
        return None
    key = "%s_%s" % (ds, site)
    out = os.path.join(OUT, "bg", key + ".json")
    if newer(out, img_path, cp):
        return json.load(open(out, encoding="utf-8"))
    import perception
    H = np.linalg.inv(perception.camera_h(cam))
    place = cam.get("place") or {}
    credit = ("camera view, %s" % place["licence"]) if place.get("licence") else "your camera's view, %s" % site
    return save_picture(Image.open(img_path).convert("RGB"), key, H / H[2, 2], "cctv", credit, bool(place.get("public", False)))


def picture_map(ds, site, files, offsets):
    """No photo: draw the place from where road users drove, light roads on a dark ground."""
    key = "%s_%s" % (ds, site)
    out = os.path.join(OUT, "bg", key + ".json")
    paths = [track_path(f) for f in files]
    if newer(out, *[p for p in paths if p]):
        return json.load(open(out, encoding="utf-8"))
    xs, ys = [], []
    for f, p in zip(files, paths):
        with np.load(p, allow_pickle=False) as z:
            dx, dy = offsets.get(f, (0.0, 0.0))
            xs.append(z["row_x"][::3] + dx)
            ys.append(z["row_y"][::3] + dy)
    x, y = np.concatenate(xs), np.concatenate(ys)
    x0, x1 = np.percentile(x, [0.2, 99.8])
    y0, y1 = np.percentile(y, [0.2, 99.8])
    pad = 0.06 * max(x1 - x0, y1 - y0)
    x0, x1, y0, y1 = x0 - pad, x1 + pad, y0 - pad, y1 + pad
    res = max((x1 - x0), (y1 - y0)) / 1400.0
    nx, ny = int((x1 - x0) / res) + 1, int((y1 - y0) / res) + 1
    h, _, _ = np.histogram2d(y, x, bins=[ny, nx], range=[[y0, y0 + ny * res], [x0, x0 + nx * res]])
    h = h[::-1]                                         # row 0 at the top (north up)
    from scipy.ndimage import gaussian_filter
    v = gaussian_filter(np.log1p(h), 1.6)
    v = np.clip(v / max(np.percentile(v[v > 0], 99), 1e-9), 0, 1) ** 0.6
    ground, road = np.array([24, 28, 34.0]), np.array([92, 101, 114.0])
    rgb = (ground[None, None, :] * (1 - v[..., None]) + road[None, None, :] * v[..., None]).astype(np.uint8)
    H = np.array([[1.0 / res, 0, -x0 / res], [0, -1.0 / res, (y0 + ny * res) / res], [0, 0, 1.0]])
    return save_picture(Image.fromarray(rgb), key, H, "map", "drawn from the tracks (no photo is published)",
                        PUBLIC.get(ds, False), fmt="PNG")


# ---------------------------------------------------------------- one recording

def severity(timing):
    if timing <= 0.1:
        return 3
    if timing <= 0.25:
        return 2
    return 1


def recording_events(file, rows, offset):
    """Near misses of one recording, each placed where the two road users were at the riskiest moment."""
    near = [r for r in rows if r["near"]]
    if not near:
        return []
    rec = tracks.load(track_path(file))
    out = []
    for r in near:
        a, b, t = int(r["a_id"]), int(r["b_id"]), float(r["t_star"])
        f = int(round(t / rec.dt))
        pos = []
        for aid in (a, b):
            k = run_margins.segment(rec, aid, f)
            ff = min(max(f, int(rec.agents["f0"][k])), int(rec.agents["f1"][k]))
            i = rec.at(k, ff)
            pos.append((float(rec.rows["x"][i]), float(rec.rows["y"][i]),
                        3.6 * float(np.hypot(rec.rows["vx"][i], rec.rows["vy"][i]))))
        timing = float(r["timing"])
        by = "brake" if r["brake_s"] <= r["shift_s"] else "shift"
        out.append({
            "id": "%s|%d|%d|%.2f" % (file, a, b, t), "file": file, "t": round(t, 2), "a": a, "b": b,
            "ac": r["a_cls"], "bc": r["b_cls"], "type": r.get("type", ""),
            "x": round((pos[0][0] + pos[1][0]) / 2 + offset[0], 2), "y": round((pos[0][1] + pos[1][1]) / 2 + offset[1], 2),
            "va": round(pos[0][2], 1), "vb": round(pos[1][2], 1),
            "timing": round(timing, 3), "by": by, "sev": severity(timing),
            "shift": fin(r["shift_s"], 3), "shift_who": r.get("shift_who", ""),
            "brake": fin(r["brake_s"], 3), "brake_who": r.get("brake_who", ""),
            "speed": fin(r["speed_kmh"], 1), "speed_who": r.get("speed_who", ""),
            "ttc": fin(r["min_ttc"]), "pet": fin(r["pet"]), "gap": fin(r["rec_min_gap"]),
            "seen": am.seen_by(r)})
    return out


def heat(files, offsets, hours):
    """What-if crash worlds of the sweep, summed per CELL square, per hour of video."""
    acc = {}
    for f in files:
        p = os.path.join(ROOT, "results", "scene", f + ".npz")
        if not os.path.exists(p):
            continue
        with np.load(p, allow_pickle=False) as z:
            cols = [str(c) for c in z["columns"]]
            w = z["worlds"]
        if not len(w):
            continue
        dx, dy = offsets.get(f, (0.0, 0.0))
        ix = np.floor((w[:, cols.index("x")] + dx) / CELL).astype(np.int64)
        iy = np.floor((w[:, cols.index("y")] + dy) / CELL).astype(np.int64)
        wt = w[:, cols.index("weight")]
        key = ix * 100003 + iy
        u, inv = np.unique(key, return_inverse=True)
        s = np.bincount(inv, weights=wt)
        n = np.bincount(inv)
        for k, sv, nv in zip(u, s, n):
            k = int(k)
            if k in acc:
                acc[k][0] += sv
                acc[k][1] += nv
            else:
                acc[k] = [sv, nv]
    cells = []
    for k, (sv, nv) in acc.items():
        ix = int(np.round(k / 100003.0))
        iy = k - ix * 100003
        cells.append([ix, iy, round(sv / max(hours, 1e-9), 2), int(nv)])
    cells.sort(key=lambda c: -c[2])
    return {"cell": CELL, "cells": cells[:4000]}


# ---------------------------------------------------------------- everything

def build(redo=False):
    t0 = time.time()
    import make_report
    margin_files = sorted(glob.glob(os.path.join(ROOT, "results", "margins", "*.csv")))
    if not margin_files:
        raise SystemExit("no results/margins/*.csv yet: run an audit first")
    state_p = os.path.join(OUT, "state.json")
    state = {} if redo or not os.path.exists(state_p) else json.load(open(state_p, encoding="utf-8"))
    files = {}
    for p in margin_files:
        f = os.path.basename(p)[:-4]
        if not track_path(f):
            continue
        with open(p, encoding="utf-8") as fh:
            fh.readline()
            first = fh.readline().split(",")
        if len(first) < 3:
            continue
        files.setdefault((first[0], first[1]), []).append(f)

    sites = []
    for (ds, site), fl in sorted(files.items()):
        fl = sorted(fl)
        metas = {f: track_meta(f) for f in fl}
        summ_p = os.path.join(ROOT, "results", "scene", "summary_%s_%s.json" % (ds, site))
        summ = json.load(open(summ_p, encoding="utf-8")) if os.path.exists(summ_p) else {}
        ref = summ.get("map_recording") if summ.get("map_recording") in fl else fl[0]
        offsets = {f: frame_offset(ds, metas[f], metas[ref]) for f in fl}
        inputs = [os.path.join(ROOT, "results", "margins", f + ".csv") for f in fl] + \
                 [os.path.join(ROOT, "results", "scene", f + ".npz") for f in fl] + [summ_p]
        ev_p = os.path.join(OUT, "events", "%s__%s.json" % (ds, site))
        heat_p = os.path.join(OUT, "heat", "%s__%s.json" % (ds, site))
        sig = "%d|%s" % (len(fl), max(int(os.path.getmtime(i)) for i in inputs if os.path.exists(i)))
        recs, events = [], []
        fresh = not redo and state.get("%s__%s" % (ds, site), {}).get("sig") == sig and os.path.exists(ev_p)
        if fresh:
            recs = state["%s__%s" % (ds, site)]["recs"]
        else:
            say("%s %s: reading %d recording%s" % (ds, site, len(fl), "" if len(fl) == 1 else "s"))
            for f in fl:
                rows = am.load(None, [f])
                ev = recording_events(f, rows, offsets[f])
                events += ev
                with np.load(track_path(f), allow_pickle=False) as z:
                    fr = z["row_frame"]
                    dur = float(fr.max() - fr.min() + 1) / float(metas[f]["fps"]) if len(fr) else 0.0
                    n_users = int(len(z["agent_agent_id"]))
                name, when = clip_label(ds, f, metas[f])
                start, has_time = clip_start(ds, f, metas[f])
                recs.append({"file": f, "name": name, "when": when, "duration": round(dur, 1),
                             "hours": round(make_report.hours_of([f]), 4), "road_users": n_users,
                             "encounters": len(rows), "examined": int(sum(r["resolvable"] for r in rows)),
                             "near": len(ev), "neither": int(sum(1 for e in ev if e["seen"] == "neither")),
                             "fps": float(metas[f]["fps"]), "offset": [round(o, 3) for o in offsets[f]],
                             "start": start, "start_has_time": has_time})
            events.sort(key=lambda e: (e["timing"], e["speed"] if e["speed"] is not None else 99))
            wjson(ev_p, events)
            hrs = sum(r["hours"] for r in recs)
            wjson(heat_p, heat(fl, offsets, hrs))
            state["%s__%s" % (ds, site)] = {"sig": sig, "recs": recs}
            wjson(state_p, state)

        # pictures: inD one per recording, the others one per site
        if ds == "inD":
            for r in recs:
                info = picture_ind(r["file"].split("_")[-1])
                r["bg"] = info["key"] if info else None
            site_bg = recs[0]["bg"] if recs else None
        else:
            info = (picture_fluid(site) if ds == "FLUID" else picture_dhatrax(site, fl[0]) if ds == "DhaTraX"
                    else picture_camera(ds, site, metas[fl[0]]) if ds == "OWN" and metas[fl[0]].get("camera")
                    else None)
            info = info or picture_map(ds, site, fl, offsets)
            site_bg = info["key"] if info else None
            for r in recs:
                r["bg"] = site_bg

        hrs = sum(r["hours"] for r in recs)
        near = sum(r["near"] for r in recs)
        city, country, sensor = PLACE.get(ds, (ds, "", ""))
        place = metas[fl[0]].get("place") or {} if ds == "OWN" else {}
        city, country, sensor = place.get("city") or city, place.get("country") or country, place.get("sensor") or sensor
        name = place.get("name") or place.get("place_name") or SITE_NAME.get((ds, site), ("Intersection %s" % site) if ds == "Songdo" else site)
        by_change = summ.get("by_change", {})
        tot = sum(v.get("risk_score", 0) for v in by_change.values()) or 1.0
        sites.append({
            "ds": ds, "site": site, "key": "%s__%s" % (ds, site), "name": name, "own": ds == "OWN",
            "city": city, "country": country, "sensor": sensor,
            "licence": place.get("licence") or LICENCE.get(ds, "your own footage" if ds == "OWN" else ""),
            "public": bool(place.get("public", PUBLIC.get(ds, False))), "bg": site_bg, "hours": round(hrs, 3), "recordings": recs,
            "encounters": sum(r["encounters"] for r in recs), "examined": sum(r["examined"] for r in recs),
            "near": near, "near_per_hour": round(near / hrs, 1) if hrs else None,
            "neither": sum(r["neither"] for r in recs),
            "risk_per_hour": summ.get("risk_score_per_hour"),
            "risk_share": {k: round(100.0 * v.get("risk_score", 0) / tot, 1) for k, v in by_change.items()},
            "by_road_users": summ.get("by_road_users", [])[:8],
            "top_moments": [{k: m[k] for k in ("file", "t0", "crash_worlds", "score", "encounters") if k in m}
                            for m in summ.get("top_moments", [])[:10]],
            "crash_worlds": summ.get("crash_whatifs"), "swept": summ.get("encounters"),
            "with_crash_world": summ.get("encounters_with_a_crash_world")})
    sites.sort(key=lambda s: -(s["near_per_hour"] or 0))
    wjson(os.path.join(OUT, "sites.json"), {"built": time.strftime("%Y-%m-%d %H:%M"), "sites": sites})
    say("web app data ready: %d sites, %d near misses (%.0f s)" % (len(sites), sum(s["near"] for s in sites), time.time() - t0))
    return sites


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--redo", action="store_true")
    build(ap.parse_args().redo)
