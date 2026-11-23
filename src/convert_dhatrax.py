"""
convert_dhatrax.py  -  DhaTraX (Dhaka CCTV) -> the common track format (tracks.py), using the
kinematic state module (BO-2) because the source gives positions only.

    python -E -P src/convert_dhatrax.py                 # all three sites, every hour
    python -E -P src/convert_dhatrax.py INT --hours 1   # one site, first hour only

DhaTraX (Roy, Zenodo 22157752, CC BY 4.0) is fixed CCTV at three Dhaka roads (BM, BS, INT),
12 frames a second, in one-hour files. Each detection has a box in normalised image
coordinates and a ground point in metres (the bottom centre of the box, mapped through the
site's homography). There is no heading, no velocity and no vehicle size, and the ground
point jitters, so for every track this script

    1. keeps detections inside the calibrated road area
    2. takes time from the repaired presentation timestamps (frame_timing.csv), not frame/12
    3. smooths the ground point with the Kalman + RTS smoother (kinematics.py), which also
       fills frames the detector missed (gaps up to MAX_GAP_S; longer gaps split the track)
    4. takes heading from the smoothed direction of travel (held while nearly stopped), and
       turns it no faster than the vehicle can (kinematics.heading_limited: speed over the
       class's tightest turning radius), so a jump of the tracked point cannot spin the box
    5. gives the road user a nominal footprint for its class (SIZES; DhaTraX measures none)
    6. moves the reference point from the bottom of the box to the footprint centre. The
       bottom of a box is the part of the vehicle nearest the camera, so the centre lies
       half the footprint's depth further along the line of sight. The line of sight on the
       ground comes from the homography: one step up in the image, mapped to metres.

Writes data/tracks/dhatrax/<site>_<hour>.npz.
"""

import argparse
import io
import json
import os
import sys
import time
import zipfile

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kinematics  # noqa: E402
import tracks      # noqa: E402

ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "data", "dhatrax")
OUT = os.path.join(ROOT, "data", "tracks", "dhatrax")
FPS = 12.0
MAX_GAP_S = 1.0
MIN_LEN_S = 1.0
Q, R = 0.5, 0.5          # smoother settings chosen in test_kinematics.py for CCTV-like jitter
CENTRE_SHIFT = True      # move the box-bottom point to the footprint centre (step 6)

CLASSES = {0: "Ambulance", 1: "Bicycle", 2: "Bus_Minibus", 3: "CNG", 4: "Car_Micro",
           5: "Motor_Cycle", 6: "Pickup_Truck", 7: "Rickshaw", 8: "Special_Purpose", 9: "Van"}
# nominal footprints, length x width in metres, for Dhaka's fleet (not measured by DhaTraX)
SIZES = {"Ambulance": (5.0, 2.0), "Bicycle": (1.8, 0.6), "Bus_Minibus": (9.0, 2.4), "CNG": (2.7, 1.4),
         "Car_Micro": (4.3, 1.75), "Motor_Cycle": (2.0, 0.8), "Pickup_Truck": (5.2, 1.9),
         "Rickshaw": (2.0, 1.1), "Special_Purpose": (5.0, 2.0), "Van": (4.6, 1.8)}
COLS = ["track_id", "frame", "class_id", "confidence", "contact_u", "contact_v", "inside_active_area", "world_x_m", "world_y_m"]


def homography(site_zip_name, video_stem):
    with zipfile.ZipFile(os.path.join(SRC, "Homography.zip")) as zh:
        names = [n for n in zh.namelist() if n.endswith(".json")]
        # one calibration per site: the file whose name shares the camera prefix
        prefix = video_stem.split("_main_")[0]
        pick = [n for n in names if os.path.basename(n).startswith(prefix)]
        d = json.loads(zh.read(pick[0]))
    return np.array(d["homography"]["H_image_norm_to_final_world"], float), os.path.basename(pick[0])


def to_world(H, u, v):
    p = H @ np.vstack([u, v, np.ones_like(u)])
    return p[0] / p[2], p[1] / p[2]


def convert_hour(zf, realxy_name, timing_name, site):
    stem = os.path.basename(realxy_name).replace("_realxy.csv", "")
    H, hname = homography(site, stem)
    with zf.open(timing_name) as fh:
        tim = pd.read_csv(fh, usecols=["frame", "time_sec_pts_analysis"])
    with zf.open(realxy_name) as fh:
        df = pd.read_csv(fh, usecols=COLS)
    n_raw = len(df)
    df = df[df["inside_active_area"].astype(str).str.lower() == "true"]
    df = df[np.isfinite(df["world_x_m"]) & np.isfinite(df["world_y_m"])]
    df = df.merge(tim, on="frame", how="left")
    df["t"] = df["time_sec_pts_analysis"].fillna(df["frame"] / FPS)
    df = df.sort_values(["track_id", "t"], kind="stable")

    rows = {k: [] for k in tracks.ROW_FIELDS}
    agents = {k: [] for k in tracks.AGENT_FIELDS}
    resid = []
    row = 0
    for tid, g in df.groupby("track_id", sort=False):
        t = g["t"].to_numpy(float)
        keep = np.concatenate([[True], np.diff(t) > 1e-6])           # drop repeated timestamps
        g, t = g[keep], t[keep]
        # class: confidence-weighted vote over the track
        w = g.groupby("class_id")["confidence"].sum()
        raw = CLASSES.get(int(w.idxmax()), "Special_Purpose")
        L, W = SIZES[raw]
        cut = np.nonzero(np.diff(t) > MAX_GAP_S)[0] + 1
        for seg in np.split(np.arange(len(t)), cut):
            ts = t[seg]
            if len(seg) < 4 or ts[-1] - ts[0] < MIN_LEN_S:
                continue
            gx = g["world_x_m"].to_numpy(float)[seg]
            gy = g["world_y_m"].to_numpy(float)[seg]
            T, x, y, vx, vy, measured = kinematics.smooth_track(ts, gx, gy, q=Q, r=R, dt=1.0 / FPS)
            k = np.rint((ts - ts[0]) * FPS).astype(int)
            resid.append(np.hypot(gx - x[k], gy - y[k]))
            yaw = kinematics.heading_limited(vx, vy, 1.0 / FPS, kinematics.R_MIN[tracks.common_class(raw)])
            # line of sight on the ground at each detection, from the homography, then filled
            u = g["contact_u"].to_numpy(float)[seg]
            v = g["contact_v"].to_numpy(float)[seg]
            x0, y0 = to_world(H, u, v)
            x1, y1 = to_world(H, u, v - 0.01)
            phi_m = np.arctan2(y1 - y0, x1 - x0)
            phi = np.arctan2(np.interp(np.arange(len(T)), k, np.sin(phi_m)), np.interp(np.arange(len(T)), k, np.cos(phi_m)))
            depth = 0.5 * L * np.abs(np.cos(yaw - phi)) + 0.5 * W * np.abs(np.sin(yaw - phi))
            if CENTRE_SHIFT:
                x, y = x + depth * np.cos(phi), y + depth * np.sin(phi)
            # count frames from the first: rounding time * rate frame by frame can give two
            # samples the same number at exact halves (Python rounds 175.5 and 176.5 both to 176)
            f = int(np.floor(T[0] * FPS + 0.5)) + np.arange(len(T), dtype=np.int64)
            a = len(agents["agent_id"])
            n = len(T)
            rows["frame"].append(f.astype(np.int32))
            rows["agent"].append(np.full(n, a, np.int32))
            for key, val in (("x", x), ("y", y), ("vx", vx), ("vy", vy), ("yaw", yaw)):
                rows[key].append(val.astype(np.float32))
            rows["real"].append(measured)
            agents["agent_id"].append(int(tid))
            agents["cls"].append(tracks.common_class(raw))
            agents["raw_type"].append(raw)
            agents["length"].append(L)
            agents["width"].append(W)
            agents["row0"].append(row)
            agents["nrow"].append(n)
            agents["f0"].append(int(f[0]))
            agents["f1"].append(int(f[-1]))
            row += n
    if not agents["agent_id"]:
        return None
    rows = {k: np.concatenate(v) for k, v in rows.items()}
    agents = {
        "agent_id": np.array(agents["agent_id"], np.int64), "cls": np.array(agents["cls"]),
        "raw_type": np.array(agents["raw_type"]), "length": np.array(agents["length"], np.float32),
        "width": np.array(agents["width"], np.float32), "row0": np.array(agents["row0"], np.int64),
        "nrow": np.array(agents["nrow"], np.int64), "f0": np.array(agents["f0"], np.int32),
        "f1": np.array(agents["f1"], np.int32),
    }
    hour = stem.split("_main_")[1][:14]
    meta = {
        "dataset": "DhaTraX", "site": site, "recording": hour, "fps": FPS,
        "frame": "metres, the site's custom road axis (DhaTraX homography %s)" % hname,
        "source": "data/dhatrax/%s_realXY.zip:%s" % (site, realxy_name),
        "licence": "CC BY 4.0, Roy, DhaTraX, doi 10.5281/zenodo.22157752",
        "sizes": "nominal per class (DhaTraX does not measure them): %s" % json.dumps(SIZES),
        "smoothing": "Kalman + RTS, q=%.1f r=%.2f, gaps up to %.1f s filled" % (Q, R, MAX_GAP_S),
        "reference_point": "footprint centre, moved from the box bottom along the line of sight",
    }
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, "%s_%s.npz" % (site, hour))
    tracks.save(path, rows, agents, meta)
    resid = np.concatenate(resid)
    return path, n_raw, len(df), agents, rows, float(np.median(resid)), float(np.percentile(resid, 95))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sites", nargs="*", default=["INT", "BS", "BM"])
    ap.add_argument("--hours", type=int, default=0, help="only the first N hours of each site")
    ap.add_argument("--only", nargs="*", default=None, help="only these hours, e.g. 20260419080000")
    args = ap.parse_args()
    for site in args.sites:
        with zipfile.ZipFile(os.path.join(SRC, "%s_realXY.zip" % site)) as zf:
            names = sorted(n for n in zf.namelist() if n.endswith("_realxy.csv"))
            if args.hours:
                names = names[:args.hours]
            if args.only:
                names = [n for n in names if any(h in n for h in args.only)]
            for nm in names:
                t0 = time.time()
                out = convert_hour(zf, nm, nm.replace("_realxy.csv", "_frame_timing.csv"), site)
                if out is None:
                    print("%s %s: no usable tracks" % (site, nm), flush=True)
                    continue
                path, n_raw, n_in, agents, rows, rmed, r95 = out
                cls = pd.Series(agents["raw_type"]).value_counts()
                sp = np.hypot(rows["vx"], rows["vy"]) * 3.6
                print("%-24s %8d detections, %8d inside the road area -> %5d tracks, %8d rows  "
                      "smoother residual median %.2f m p95 %.2f m  speed p50 %.0f p99 %.0f km/h  %4.0f s"
                      % (os.path.basename(path), n_raw, n_in, len(agents["agent_id"]), len(rows["frame"]),
                         rmed, r95, np.median(sp[sp > 2]), np.percentile(sp, 99), time.time() - t0), flush=True)
                print("     " + "  ".join("%s %d" % (k, v) for k, v in cls.items()), flush=True)


if __name__ == "__main__":
    main()
