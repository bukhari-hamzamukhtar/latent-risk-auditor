"""
convert_songdo.py  -  Songdo Traffic (South Korea, drone swarm) -> the common track format.

    python -E -P src/convert_songdo.py                                  # every session in data/songdo/*.zip
    python -E -P src/convert_songdo.py 2022-10-05_H_PM4 2022-10-07_B_AM3   # chosen sessions

Songdo Traffic (Fonod, Cho, Yeo and Geroliminis 2025, Zenodo 13828384, CC BY 4.0) is the same
group's sequel to pNEUMA: a drone swarm over 20 intersections of Songdo, 700,000 vehicles. Each
zip is one intersection on one day, holding one CSV per flight session (AM1 to AM5, PM1 to PM5).
Rows are one vehicle at one video frame (29.97 a second): Vehicle_ID, Local_Time (hh:mm:ss.sss),
Local_X and Local_Y in metres (EPSG:5186, Korea Central Belt 2010), Vehicle_Length and _Width
measured per vehicle, Vehicle_Class (0 car or van, 1 bus, 2 truck, 3 motorcycle).

FLUID's authors labelled conflicts on it with their rule, which makes Songdo a third outside
check of the baseline (compare_labels.py). This script keeps every third frame (9.99 a second,
the same instant for every vehicle, since they share the video), smooths lightly, takes heading
within the turning limit as for every dataset, and stores positions relative to a round origin
near the intersection; the origin is kept in the metadata so labelled positions can be mapped.

Writes data/tracks/songdo/<date>_<intersection>_<session>.npz, site = the intersection.
"""
import glob, io, os, re, sys, time, zipfile

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kinematics  # noqa: E402
import tracks  # noqa: E402

ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "data", "songdo")
OUT = os.path.join(ROOT, "data", "tracks", "songdo")
FPS_SRC = 29.97
KEEP = 3
CLASS = {0: "car", 1: "bus", 2: "truck", 3: "motorcycle"}
RAW = {0: "car or van", 1: "bus", 2: "truck", 3: "motorcycle"}
USE = ["Vehicle_ID", "Local_Time", "Local_X", "Local_Y", "Vehicle_Length", "Vehicle_Width", "Vehicle_Class"]


def seconds(hms):
    h, m, s = hms.str.split(":", expand=True).T.values
    return h.astype(float) * 3600 + m.astype(float) * 60 + s.astype(float)


def convert(zf, member):
    t0 = time.time()
    name = os.path.basename(member)[:-4]
    date, inter, sess = name.split("_")
    df = pd.read_csv(zf.open(member), usecols=USE)
    df = df.dropna(subset=["Vehicle_ID", "Local_Time", "Local_X", "Local_Y"])
    t = seconds(df["Local_Time"].astype(str))
    t_start = float(t.min())
    frame_src = np.rint((t - t_start) * FPS_SRC).astype(np.int64)
    df = df.assign(_f=frame_src)
    df = df[df["_f"] % KEEP == 0].sort_values(["Vehicle_ID", "_f"], kind="stable")
    ox, oy = float(np.round(df["Local_X"].median(), -2)), float(np.round(df["Local_Y"].median(), -2))
    fps = FPS_SRC / KEEP
    dt = 1.0 / fps
    rows = {k: [] for k in tracks.ROW_FIELDS}
    agents = {k: [] for k in tracks.AGENT_FIELDS}
    row = 0
    for vid, g in df.groupby("Vehicle_ID", sort=True):
        k = (g["_f"].to_numpy() // KEEP).astype(np.int64)
        keep = np.concatenate([[True], np.diff(k) > 0])
        k = k[keep]
        if len(k) < 4:
            continue
        x = g["Local_X"].to_numpy(float)[keep] - ox
        y = g["Local_Y"].to_numpy(float)[keep] - oy
        code = int(g["Vehicle_Class"].iloc[0]) if np.isfinite(g["Vehicle_Class"].iloc[0]) else 0
        cls = CLASS.get(code, "other")
        T, sx, sy, vx, vy, measured = kinematics.smooth_track(k * dt, x, y, q=2.0, r=0.05, dt=dt)
        yaw = kinematics.heading_limited(vx, vy, dt, kinematics.R_MIN.get(cls, 5.0))
        L = float(np.nanmedian(g["Vehicle_Length"])); W = float(np.nanmedian(g["Vehicle_Width"]))
        if not (np.isfinite(L) and np.isfinite(W) and L > 0.5 and W > 0.3):
            L, W = {"car": (4.6, 1.9), "bus": (11.0, 2.5), "truck": (8.0, 2.4), "motorcycle": (2.0, 0.8)}.get(cls, (4.6, 1.9))
        f = int(k[0]) + np.arange(len(T), dtype=np.int64)
        a, n = len(agents["agent_id"]), len(T)
        rows["frame"].append(f.astype(np.int32)); rows["agent"].append(np.full(n, a, np.int32))
        for key, val in (("x", sx), ("y", sy), ("vx", vx), ("vy", vy), ("yaw", yaw)):
            rows[key].append(np.asarray(val, np.float32))
        rows["real"].append(measured)
        agents["agent_id"].append(int(vid)); agents["cls"].append(cls); agents["raw_type"].append(RAW.get(code, str(code)))
        agents["length"].append(L); agents["width"].append(W)
        agents["row0"].append(row); agents["nrow"].append(n); agents["f0"].append(int(f[0])); agents["f1"].append(int(f[-1]))
        row += n
    rows = {k: np.concatenate(v) for k, v in rows.items()}
    agents = {"agent_id": np.array(agents["agent_id"], np.int64), "cls": np.array(agents["cls"]),
              "raw_type": np.array(agents["raw_type"]), "length": np.array(agents["length"], np.float32),
              "width": np.array(agents["width"], np.float32), "row0": np.array(agents["row0"], np.int64),
              "nrow": np.array(agents["nrow"], np.int64), "f0": np.array(agents["f0"], np.int32),
              "f1": np.array(agents["f1"], np.int32)}
    meta = {"dataset": "Songdo", "site": inter, "recording": name, "fps": fps,
            "frame": "metres, EPSG:5186 minus the origin (%.0f, %.0f)" % (ox, oy), "origin": [ox, oy],
            "start_local_time": float(t_start), "source": "data/songdo/%s.zip:%s" % ("_".join([date, inter]), member),
            "licence": "CC BY 4.0, Fonod, Cho, Yeo and Geroliminis 2025, doi 10.5281/zenodo.13828384",
            "sizes": "measured per vehicle", "smoothing": "every 3rd video frame (9.99 Hz), Kalman + RTS q=2.0 r=0.05"}
    os.makedirs(OUT, exist_ok=True)
    tracks.save(os.path.join(OUT, name + ".npz"), rows, agents, meta)
    by = {kk: int(v) for kk, v in zip(*np.unique(agents["cls"], return_counts=True))}
    print("%s: %d vehicles %s, %.1f min  (%.0f s)" % (name, len(agents["agent_id"]), by,
          (rows["frame"].max() - rows["frame"].min()) / fps / 60, time.time() - t0), flush=True)


def main(args):
    zips = sorted(glob.glob(os.path.join(SRC, "*.zip")))
    if not zips:
        sys.exit("no zips in data/songdo: run python -E -P src/download_data.py songdo")
    for zp in zips:
        with zipfile.ZipFile(zp) as zf:
            for member in sorted(n for n in zf.namelist() if n.endswith(".csv")):
                name = os.path.basename(member)[:-4]
                if args and name not in args:
                    continue
                convert(zf, member)


if __name__ == "__main__":
    main(sys.argv[1:])
