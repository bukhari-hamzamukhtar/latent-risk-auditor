"""
convert_csv.py  -  any table of tracks in metres -> the common track format (tracks.py).

    python -E -P src/convert_csv.py my_tracks.csv --name yard_cam1_0900 --site YARD1
    python -E -P src/convert_csv.py my_tracks.csv --name ... --site ... --fps 25   # frames, not times

For users who already have trajectories (from another tracker, a simulator, a survey firm): one
row per road user and moment. Columns are found by name, whatever the case or separator:

    road user   id, track_id, object_id, vehicle_id, agent_id
    moment      time / t / timestamp (seconds), or frame (then give --fps)
    position    x, y in metres (x_m, xcenter, local_x ... also accepted)
    optional    class / type / category, length, width (metres)

Each track is smoothed and given a heading within its class's turning limit exactly as the open
datasets are, so the audit treats the user's data like everything else. Classes are read with
the same table as the datasets (car, bus, truck, motorcycle, bicycle, rickshaw, pedestrian ...);
anything unknown is "other" with a car's footprint.

Writes data/tracks/own/<name>.npz (dataset OWN, the site you name).
"""
import argparse, csv, io, json, os, sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kinematics  # noqa: E402
import tracks  # noqa: E402

ROOT = os.path.dirname(HERE)
NAMES = {
    "id": ["id", "track_id", "trackid", "object_id", "objectid", "vehicle_id", "agent_id", "track id"],
    "t": ["time", "t", "timestamp", "time_s", "time [s]", "sec", "seconds"],
    "frame": ["frame", "frame_id", "frame_number", "frameid"],
    "x": ["x", "x_m", "x [m]", "xcenter", "x_center", "local_x", "pos_x", "world_x_m"],
    "y": ["y", "y_m", "y [m]", "ycenter", "y_center", "local_y", "pos_y", "world_y_m"],
    "cls": ["class", "type", "category", "label", "vehicle_type", "object_type"],
    "L": ["length", "len", "length_m", "track length [m]"],
    "W": ["width", "wid", "width_m", "track width [m]"],
}
NOMINAL = {"car": (4.5, 1.8), "bus": (11.0, 2.5), "truck": (8.0, 2.4), "motorcycle": (2.0, 0.8),
           "bicycle": (1.8, 0.6), "three_wheeler": (2.8, 1.4), "pedestrian": (0.5, 0.5), "other": (4.5, 1.8)}


def find(cols, key):
    low = {c.strip().lower(): c for c in cols}
    for n in NAMES[key]:
        if n in low:
            return low[n]
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("csv"); ap.add_argument("--name", required=True); ap.add_argument("--site", default="own")
    ap.add_argument("--fps", type=float, default=0.0, help="frames per second, when the table counts frames")
    ap.add_argument("--city", default=""); ap.add_argument("--country", default=""); ap.add_argument("--sensor", default="")
    ap.add_argument("--place-name", default="")
    a = ap.parse_args()
    with open(a.csv, encoding="utf-8", errors="replace") as fh:
        head = fh.read(20000)
    try:
        sep = csv.Sniffer().sniff(head.splitlines()[0], delimiters=",;\t ").delimiter
    except csv.Error:
        sep = ","
    df = pd.read_csv(a.csv, sep=sep, skipinitialspace=True, low_memory=False)
    c = {k: find(df.columns, k) for k in NAMES}
    missing = [k for k in ("id", "x", "y") if not c[k]] + ([] if c["t"] or c["frame"] else ["time or frame"])
    if missing:
        sys.exit("could not find the column(s) %s among: %s" % (", ".join(missing), ", ".join(map(str, df.columns))))
    if c["t"]:
        t_all = pd.to_numeric(df[c["t"]], errors="coerce").to_numpy(float)
    else:
        if a.fps <= 0:
            sys.exit("the table counts frames: give --fps")
        t_all = pd.to_numeric(df[c["frame"]], errors="coerce").to_numpy(float) / a.fps
    df = df.assign(_t=t_all, _x=pd.to_numeric(df[c["x"]], errors="coerce"), _y=pd.to_numeric(df[c["y"]], errors="coerce"))
    df = df.dropna(subset=["_t", "_x", "_y"]).sort_values([c["id"], "_t"], kind="stable")
    # the step is read per road user: when road users are sampled at staggered moments, the
    # table's times as a whole fall closer together than any one track's samples do
    steps = df.groupby(c["id"])["_t"].diff().to_numpy()
    steps = steps[np.isfinite(steps) & (steps > 1e-6)]
    dt = (1.0 / a.fps) if a.fps else (float(np.median(steps)) if len(steps) else 0.1)
    fps = 1.0 / dt
    rows = {k: [] for k in tracks.ROW_FIELDS}
    agents = {k: [] for k in tracks.AGENT_FIELDS}
    row = 0
    for tid, g in df.groupby(c["id"], sort=True):
        t = g["_t"].to_numpy(float)
        keep = np.concatenate([[True], np.diff(t) > 0.5 * dt])
        t, x, y = t[keep], g["_x"].to_numpy(float)[keep], g["_y"].to_numpy(float)[keep]
        k0, k1 = int(np.ceil(t[0] / dt - 1e-6)), int(np.floor(t[-1] / dt + 1e-6))
        if len(t) < 4 or k1 - k0 < 3:
            continue
        tg = np.arange(k0, k1 + 1) * dt              # one shared clock for every road user
        raw = str(g[c["cls"]].iloc[0]).strip() if c["cls"] else "car"
        cls = tracks.common_class(raw)
        T, sx, sy, vx, vy, measured = kinematics.smooth_track(tg, np.interp(tg, t, x), np.interp(tg, t, y), q=2.0, r=0.1, dt=dt)
        yaw = kinematics.heading_limited(vx, vy, dt, kinematics.R_MIN.get(cls, 5.0))
        L = float(pd.to_numeric(g[c["L"]], errors="coerce").median()) if c["L"] else np.nan
        W = float(pd.to_numeric(g[c["W"]], errors="coerce").median()) if c["W"] else np.nan
        if not (np.isfinite(L) and np.isfinite(W) and L > 0.2 and W > 0.2):
            L, W = NOMINAL.get(cls, NOMINAL["other"])
        f = k0 + np.arange(len(T), dtype=np.int64)
        k, n = len(agents["agent_id"]), len(T)
        rows["frame"].append(f.astype(np.int32)); rows["agent"].append(np.full(n, k, np.int32))
        for key, val in (("x", sx), ("y", sy), ("vx", vx), ("vy", vy), ("yaw", yaw)):
            rows[key].append(np.asarray(val, np.float32))
        rows["real"].append(measured)
        try:
            aid = int(tid)
        except (TypeError, ValueError):
            aid = len(agents["agent_id"])
        agents["agent_id"].append(aid); agents["cls"].append(cls); agents["raw_type"].append(raw)
        agents["length"].append(L); agents["width"].append(W)
        agents["row0"].append(row); agents["nrow"].append(n); agents["f0"].append(int(f[0])); agents["f1"].append(int(f[-1]))
        row += n
    if not agents["agent_id"]:
        sys.exit("no track with four or more samples")
    rows = {k: np.concatenate(v) for k, v in rows.items()}
    agents = {"agent_id": np.array(agents["agent_id"], np.int64), "cls": np.array(agents["cls"]),
              "raw_type": np.array(agents["raw_type"]), "length": np.array(agents["length"], np.float32),
              "width": np.array(agents["width"], np.float32), "row0": np.array(agents["row0"], np.int64),
              "nrow": np.array(agents["nrow"], np.int64), "f0": np.array(agents["f0"], np.int32),
              "f1": np.array(agents["f1"], np.int32)}
    meta = {"dataset": "OWN", "site": a.site, "recording": a.name, "fps": fps,
            "frame": "metres, the table's own frame", "source": os.path.basename(a.csv), "licence": "the user's own data",
            "place": {"name": a.place_name or a.site, "city": a.city, "country": a.country, "sensor": a.sensor or "tracks"}}
    out = os.path.join(ROOT, "data", "tracks", "own", a.name + ".npz")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    tracks.save(out, rows, agents, meta)
    by = {k: int(v) for k, v in zip(*np.unique(agents["cls"], return_counts=True))}
    print("converting %s: %d road users %s, %.1f min at %.2f Hz -> %s" % (
        os.path.basename(a.csv), len(agents["agent_id"]), json.dumps(by), (rows["frame"].max() - rows["frame"].min()) / fps / 60,
        fps, os.path.relpath(out, ROOT)), flush=True)


if __name__ == "__main__":
    main()
