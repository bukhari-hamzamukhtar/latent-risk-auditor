"""
convert_ind.py  -  inD trajectories -> the common track format (tracks.py).

    python -E -P src/convert_ind.py                 # every recording found under data/ind/
    python -E -P src/convert_ind.py --only 7 18     # chosen recording ids
    python -E -P src/audit.py dataset ind           # then the whole audit

inD (Bock et al., IEEE IV 2020, levelXdata; free for non-commercial research) is drone video
of four junctions in Aachen at 25 Hz, about 10 hours: cars, trucks and buses, cyclists and
pedestrians, each with its measured footprint and heading. Extract the download anywhere under
data/ind/: every XX_tracks.csv is found together with its XX_tracksMeta.csv and
XX_recordingMeta.csv.

    positions   xCenter, yCenter, metres in the recording's own frame
    velocity    xVelocity, yVelocity (m/s), as published
    heading     degrees in the file, radians here
    size        each road user's own length and width; where the file gives none (or zero),
                the class's nominal size
    rate        25 Hz is halved to 12.5 Hz, as for pNEUMA: under 3 cm of motion per step at
                20 km/h, while the scan and margin search cost grows with the number of frames

Writes data/tracks/ind/loc<locationId>_<recordingId>.npz, site loc<locationId>. A missing
column stops the script with the column's name, so a different release of inD cannot be
converted wrongly in silence.
"""

import argparse
import glob
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tracks  # noqa: E402

ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "data", "ind")
OUT = os.path.join(ROOT, "data", "tracks", "ind")
STEP = 2                                  # 25 Hz -> 12.5 Hz
NEED = ["trackId", "frame", "xCenter", "yCenter", "heading", "xVelocity", "yVelocity"]
NOMINAL = {"car": (4.5, 1.8), "truck_bus": (10.0, 2.5), "truck": (10.0, 2.5), "bus": (12.0, 2.5),
           "bicycle": (1.8, 0.6), "pedestrian": (0.5, 0.5), "motorcycle": (2.0, 0.8)}


def need(df, cols, what):
    miss = [c for c in cols if c not in df.columns]
    if miss:
        raise SystemExit("%s has no column %s; found: %s" % (what, ", ".join(miss), ", ".join(df.columns)))


def convert(tracks_csv):
    stem = os.path.basename(tracks_csv)[:-len("_tracks.csv")]
    folder = os.path.dirname(tracks_csv)
    rmeta = pd.read_csv(os.path.join(folder, stem + "_recordingMeta.csv"))
    tmeta = pd.read_csv(os.path.join(folder, stem + "_tracksMeta.csv"))
    need(rmeta, ["recordingId", "locationId", "frameRate"], stem + "_recordingMeta.csv")
    need(tmeta, ["trackId", "class"], stem + "_tracksMeta.csv")
    df = pd.read_csv(tracks_csv)
    need(df, NEED, os.path.basename(tracks_csv))
    fps_src = float(rmeta["frameRate"].iloc[0])
    loc, rid = int(rmeta["locationId"].iloc[0]), int(rmeta["recordingId"].iloc[0])
    cls_of = dict(zip(tmeta["trackId"].astype(int), tmeta["class"].astype(str)))
    size_cols = [c for c in ("length", "width") if c in tmeta.columns]
    sizes = {int(t): (float(r["length"]), float(r["width"])) for t, r in tmeta.set_index("trackId")[size_cols].iterrows()} \
        if len(size_cols) == 2 else {}
    df = df[df["frame"] % STEP == 0].sort_values(["trackId", "frame"], kind="stable")

    rows = {k: [] for k in tracks.ROW_FIELDS}
    agents = {k: [] for k in tracks.AGENT_FIELDS}
    row = 0
    for tid, g in df.groupby("trackId", sort=True):
        f = (g["frame"].to_numpy(np.int64) // STEP)
        if len(f) < 2 or np.any(np.diff(f) != 1):
            keep = np.concatenate([[True], np.diff(f) != 0])     # drop duplicates; inD tracks have no holes
            g, f = g[keep], f[keep]
            if len(f) < 2 or np.any(np.diff(f) != 1):
                continue
        raw = cls_of.get(int(tid), "car")
        L, W = sizes.get(int(tid), (np.nan, np.nan))
        if not (np.isfinite(L) and np.isfinite(W) and L > 0 and W > 0):
            L, W = NOMINAL.get(raw, NOMINAL["car"])
        n = len(f)
        a = len(agents["agent_id"])
        rows["frame"].append(f.astype(np.int32))
        rows["agent"].append(np.full(n, a, np.int32))
        rows["x"].append(g["xCenter"].to_numpy(np.float32))
        rows["y"].append(g["yCenter"].to_numpy(np.float32))
        rows["vx"].append(g["xVelocity"].to_numpy(np.float32))
        rows["vy"].append(g["yVelocity"].to_numpy(np.float32))
        rows["yaw"].append(np.radians(g["heading"].to_numpy(np.float64)).astype(np.float32))
        rows["real"].append(np.ones(n, bool))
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
    rows = {k: np.concatenate(v) for k, v in rows.items()}
    agents = {"agent_id": np.array(agents["agent_id"], np.int64), "cls": np.array(agents["cls"]),
              "raw_type": np.array(agents["raw_type"]), "length": np.array(agents["length"], np.float32),
              "width": np.array(agents["width"], np.float32), "row0": np.array(agents["row0"], np.int64),
              "nrow": np.array(agents["nrow"], np.int64), "f0": np.array(agents["f0"], np.int32),
              "f1": np.array(agents["f1"], np.int32)}
    meta = {"dataset": "inD", "site": "loc%d" % loc, "recording": "%02d" % rid, "fps": fps_src / STEP,
            "frame": "metres, the recording's own local frame (inD xCenter, yCenter)",
            "source": os.path.relpath(tracks_csv, ROOT).replace("\\", "/"),
            "licence": "inD dataset, Bock et al. 2020, levelXdata, non-commercial research use"}
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, "loc%d_%02d.npz" % (loc, rid))
    tracks.save(path, rows, agents, meta)
    return path, rows, agents, meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", type=int, help="recording ids to convert")
    a = ap.parse_args()
    found = sorted(glob.glob(os.path.join(SRC, "**", "*_tracks.csv"), recursive=True))
    if not found:
        raise SystemExit("no *_tracks.csv under %s: extract the inD download there" % SRC)
    for p in found:
        rid = int(os.path.basename(p).split("_")[0])
        if a.only and rid not in a.only:
            continue
        path, rows, agents, meta = convert(p)
        speed = np.hypot(rows["vx"], rows["vy"])
        by = {c: int(np.sum(agents["cls"] == c)) for c in np.unique(agents["cls"])}
        print("%s: %d road users %s, %.1f min, median speed %.1f m/s, p99 %.1f m/s"
              % (os.path.relpath(path, ROOT), len(agents["agent_id"]), by,
                 (rows["frame"].max() - rows["frame"].min() + 1) / meta["fps"] / 60.0,
                 float(np.median(speed)), float(np.percentile(speed, 99))), flush=True)


if __name__ == "__main__":
    main()
