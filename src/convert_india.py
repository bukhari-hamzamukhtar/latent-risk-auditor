"""
convert_india.py  -  Delhi NCR drone trajectories -> the common track format (tracks.py).

    python -E -P src/convert_india.py             # every file under data/india/
    python -E -P src/convert_india.py DEL4 NDA1   # chosen roads

The data (Ali, Rao, Bhaskar and Chatterjee 2025, "Microscopic vehicle trajectory datasets from
UAV-collected video for heterogeneous, area-based urban traffic", Zenodo concept 17745347,
CC BY 4.0) is drone video of six mid-block roads in Delhi and Noida with lane-less mixed traffic:
cars, motorised two-wheelers, three-wheelers (autos), buses and light and heavy goods vehicles.
It is the closest open match to Pakistani traffic we have found. Each road is one record.

The files are DataFromSky exports, semicolon separated, one row per vehicle and sample:
Track ID; Type; Track Width [m]; ...; Track Length [m]; ...; x [m]; y [m]; Speed [km/h];
Tan. Acc.; Lat. Acc.; Time [s]; Angle [rad]. This script
    1. keeps x, y (metres), time, type and the measured width and length
    2. resamples to the file's own rate (10 Hz in the files seen; checked, not assumed)
    3. smooths each track with the Kalman + RTS smoother (kinematics.py) and takes heading from
       the direction of travel within the bicycle-model turning limit, as for every other
       dataset, so the engine treats Delhi exactly like Dhaka or Athens

Writes data/tracks/india/<ROAD>.npz, one recording per road, site = the road.
"""
import glob, json, os, re, sys, time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kinematics  # noqa: E402
import tracks  # noqa: E402

ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "data", "india")
OUT = os.path.join(ROOT, "data", "tracks", "india")
# Zenodo record -> road. One record per road; the NDA record carries two files
ROAD = {"17745348": "DEL2", "17845856": "DEL3", "17948345": "DEL4", "19699751": "DEL5"}
CLASS = {"car": "car", "taxi": "car", "m2w": "motorcycle", "motorcycle": "motorcycle", "motorbike": "motorcycle",
         "two wheeler": "motorcycle", "two-wheeler": "motorcycle", "scooter": "motorcycle",
         "m3w": "three_wheeler", "tuk-tuk": "three_wheeler", "tuk tuk": "three_wheeler", "tuktuk": "three_wheeler", "auto": "three_wheeler", "auto rickshaw": "three_wheeler", "three wheeler": "three_wheeler",
         "bus": "bus", "lcv": "truck", "light commercial vehicle": "truck", "medium vehicle": "truck",
         "hcv": "truck", "heavy commercial vehicle": "truck", "heavy vehicle": "truck", "truck": "truck",
         "bicycle": "bicycle", "pedestrian": "pedestrian"}
NOMINAL = {"car": (4.4, 1.8), "motorcycle": (2.0, 0.8), "three_wheeler": (2.8, 1.4), "bus": (11.0, 2.5),
           "truck": (7.0, 2.4), "bicycle": (1.8, 0.6), "pedestrian": (0.5, 0.5), "other": (4.4, 1.8)}
COLS = {"Track ID": "id", "Type": "type", "Track Width [m]": "W", "Track Length [m]": "L",
        "x [m]": "x", "y [m]": "y", "Time [s]": "t"}


def road_of(path):
    base = os.path.basename(path)
    rec = base.split("_")[0]
    if rec in ROAD:
        return ROAD[rec]
    m = re.search(r"NDA_?(\d)", base, re.I)
    if m:
        return "NDA%s" % m.group(1)
    m = re.search(r"DEL_?\s?(\d)", base, re.I)
    return "DEL%s" % m.group(1) if m else os.path.splitext(base)[0]


def common(raw):
    k = str(raw).strip().lower()
    return CLASS.get(k, tracks.common_class(k))


def convert(path):
    t0 = time.time()
    road = road_of(path)
    # the roads were released at different times in two layouts: semicolons with sizes (DEL2,
    # DEL3, NDA1, NDA2) and commas without them (DEL4, DEL5); sizes then come from NOMINAL
    with open(path, encoding="utf-8", errors="replace") as fh:
        header = fh.readline()
    sep = ";" if header.count(";") > header.count(",") else ","
    present = [c.strip() for c in header.strip().split(sep)]
    use = [c for c in COLS if c in present]
    df = pd.read_csv(path, sep=sep, skipinitialspace=True, usecols=use, na_values=["-"], low_memory=False)
    df = df.rename(columns=COLS).dropna(subset=["id", "x", "y", "t"])
    for k in ("W", "L"):
        if k not in df:
            df[k] = np.nan
    df["type"] = df["type"].astype(str).str.strip()
    df = df.sort_values(["id", "t"], kind="stable")
    # Each vehicle is sampled every third frame of the 29.97 fps video (0.1001 s), but vehicles
    # start on different frames, so the times of the file as a whole fall every 1/30 s. The
    # step is therefore read per vehicle, and every track is put on one shared grid of that
    # step by interpolation: a vehicle 1/30 s off the shared clock would be 0.3 m off at 30 km/h.
    steps = df.groupby("id")["t"].diff().to_numpy()
    dt = float(np.median(steps[np.isfinite(steps) & (steps > 1e-6)]))
    fps = 1.0 / dt
    rows = {k: [] for k in tracks.ROW_FIELDS}
    agents = {k: [] for k in tracks.AGENT_FIELDS}
    row = 0
    for tid, g in df.groupby("id", sort=True):
        t = g["t"].to_numpy(float)
        keep = np.concatenate([[True], np.diff(t) > dt * 0.5])          # drop repeated samples
        t, x, y = t[keep], g["x"].to_numpy(float)[keep], g["y"].to_numpy(float)[keep]
        k0, k1 = int(np.ceil(t[0] / dt - 1e-6)), int(np.floor(t[-1] / dt + 1e-6))
        if len(t) < 4 or k1 - k0 < 3:
            continue
        tg = np.arange(k0, k1 + 1) * dt
        raw = g["type"].iloc[0]
        cls = common(raw)
        T, sx, sy, vx, vy, measured = kinematics.smooth_track(tg, np.interp(tg, t, x), np.interp(tg, t, y),
                                                              q=2.0, r=0.1, dt=dt)
        yaw = kinematics.heading_limited(vx, vy, dt, kinematics.R_MIN.get(cls, 5.0))
        Wm, Lm = float(np.nanmedian(g["W"])), float(np.nanmedian(g["L"]))
        L, W = (Lm, Wm) if np.isfinite(Lm) and np.isfinite(Wm) and Lm > 0.2 and Wm > 0.2 else NOMINAL.get(cls, NOMINAL["other"])
        f = k0 + np.arange(len(T), dtype=np.int64)
        a, n = len(agents["agent_id"]), len(T)
        rows["frame"].append(f.astype(np.int32))
        rows["agent"].append(np.full(n, a, np.int32))
        for key, val in (("x", sx), ("y", sy), ("vx", vx), ("vy", vy), ("yaw", yaw)):
            rows[key].append(np.asarray(val, np.float32))
        rows["real"].append(measured)
        agents["agent_id"].append(int(tid)); agents["cls"].append(cls); agents["raw_type"].append(raw)
        agents["length"].append(L); agents["width"].append(W)
        agents["row0"].append(row); agents["nrow"].append(n); agents["f0"].append(int(f[0])); agents["f1"].append(int(f[-1]))
        row += n
    rows = {k: np.concatenate(v) for k, v in rows.items()}
    agents = {"agent_id": np.array(agents["agent_id"], np.int64), "cls": np.array(agents["cls"]),
              "raw_type": np.array(agents["raw_type"]), "length": np.array(agents["length"], np.float32),
              "width": np.array(agents["width"], np.float32), "row0": np.array(agents["row0"], np.int64),
              "nrow": np.array(agents["nrow"], np.int64), "f0": np.array(agents["f0"], np.int32),
              "f1": np.array(agents["f1"], np.int32)}
    meta = {"dataset": "India", "site": road, "recording": road, "fps": fps,
            "frame": "metres, the road's own local frame (the files' x and y)",
            "source": os.path.relpath(path, ROOT).replace("\\", "/"),
            "licence": "CC BY 4.0, Ali, Rao, Bhaskar and Chatterjee 2025, doi 10.5281/zenodo.17745347",
            "sizes": "measured per vehicle by the data provider (DataFromSky), nominal where missing",
            "smoothing": "Kalman + RTS q=2.0 r=0.1 at the file's own rate"}
    os.makedirs(OUT, exist_ok=True)
    out = os.path.join(OUT, road + ".npz")
    tracks.save(out, rows, agents, meta)
    by = {k: int(v) for k, v in zip(*np.unique(agents["cls"], return_counts=True))}
    sp = np.hypot(rows["vx"], rows["vy"]) * 3.6
    print("%-6s %5d road users, %.1f min at %.1f Hz, speed p50 %.0f p99 %.0f km/h, %s  (%.0f s)"
          % (road, len(agents["agent_id"]), (rows["frame"].max() - rows["frame"].min()) / fps / 60, fps,
             np.median(sp[sp > 2]), np.percentile(sp, 99), by, time.time() - t0), flush=True)
    return out


def main(args):
    files = sorted(p for p in glob.glob(os.path.join(SRC, "*.csv")))
    if not files:
        sys.exit("no CSV files in data/india: run python -E -P src/download_data.py india")
    for p in files:
        if args and road_of(p) not in args:
            continue
        convert(p)


if __name__ == "__main__":
    main(sys.argv[1:])
