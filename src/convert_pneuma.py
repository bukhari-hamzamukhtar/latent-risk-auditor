"""
convert_pneuma.py  -  pNEUMA (Athens drone swarm) -> the common track format (tracks.py).

    python -E -P src/convert_pneuma.py 20181024_d1          # every half hour of drone 1 that day
    python -E -P src/convert_pneuma.py 20181024_d1_0830_0900

pNEUMA (Barmpounakis and Geroliminis 2020, Zenodo 10.5281/zenodo.10491409, CC BY 4.0) is
98 GB of CSV once unpacked: 221 half-hour files, one per drone and time slot, 25 samples a
second. Files are read straight out of the zip, one at a time, and nothing is unpacked.

Each CSV row is one vehicle: track_id; type; traveled_d; avg_speed; then repeating blocks of
lat; lon; speed (km/h); lon_acc; lat_acc; time. This script
    1. projects latitude and longitude to metres around the file's own centre
       (equirectangular; the error over one drone's few hundred metres is below a centimetre)
    2. keeps every second sample, 12.5 a second, which is plenty for vehicles in a city
    3. smooths each track with the Kalman + RTS smoother (kinematics.py) and takes heading
       from the direction of travel; pNEUMA gives neither heading nor a smooth velocity
    4. gives nominal footprints per type, since pNEUMA measures none (SIZES)

Writes data/tracks/pneuma/<day>_<drone>_<slot>.npz.
"""

import io
import json
import os
import sys
import time
import zipfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kinematics  # noqa: E402
import tracks      # noqa: E402

ROOT = os.path.dirname(HERE)
ZIP = os.path.join(ROOT, "data", "pneuma", "pNEUMA_dataset.zip")
OUT = os.path.join(ROOT, "data", "tracks", "pneuma")
SRC_HZ = 25.0
KEEP = 2                      # keep every 2nd sample -> 12.5 Hz
FPS = SRC_HZ / KEEP
EARTH = 6371000.0
SIZES = {"Car": (4.5, 1.8), "Taxi": (4.6, 1.8), "Bus": (12.0, 2.55), "Medium Vehicle": (6.5, 2.2),
         "Heavy Vehicle": (9.0, 2.5), "Motorcycle": (2.1, 0.8)}
CLASS = {"Car": "car", "Taxi": "car", "Bus": "bus", "Medium Vehicle": "truck", "Heavy Vehicle": "truck",
         "Motorcycle": "motorcycle"}


def parse(fh):
    """Yield (track_id, type, t, lat, lon) per vehicle."""
    txt = io.TextIOWrapper(fh, encoding="utf-8", errors="replace")
    next(txt)                                                   # header
    for line in txt:
        parts = [p.strip() for p in line.split(";")]
        if len(parts) < 10:
            continue
        tid, typ = int(parts[0]), parts[1]
        vals = parts[4:]
        n = len(vals) // 6
        if n < 4:
            continue
        a = np.array(vals[:n * 6], dtype=float).reshape(n, 6)
        yield tid, typ, a[:, 5], a[:, 0], a[:, 1]


def convert(name):
    t0 = time.time()
    with zipfile.ZipFile(ZIP) as zf:
        member = "pNEUMA_dataset/%s.csv" % name
        with zf.open(member) as fh:
            vehicles = list(parse(fh))
    lat0 = float(np.mean([np.mean(v[3]) for v in vehicles]))
    lon0 = float(np.mean([np.mean(v[4]) for v in vehicles]))
    kx = EARTH * np.cos(np.radians(lat0)) * np.pi / 180.0
    ky = EARTH * np.pi / 180.0
    rows = {k: [] for k in tracks.ROW_FIELDS}
    agents = {k: [] for k in tracks.AGENT_FIELDS}
    row = 0
    for tid, typ, t, lat, lon in vehicles:
        t, lat, lon = t[::KEEP], lat[::KEEP], lon[::KEEP]
        if len(t) < 4:
            continue
        x, y = (lon - lon0) * kx, (lat - lat0) * ky
        T, sx, sy, vx, vy, measured = kinematics.smooth_track(t, x, y, q=2.0, r=0.1, dt=1.0 / FPS)
        # heading turns no faster than the vehicle can (bicycle-model limit), as for Dhaka: a
        # slow truck's heading otherwise swings with every small position wobble
        yaw = kinematics.heading_limited(vx, vy, 1.0 / FPS, kinematics.R_MIN[CLASS.get(typ, "car")])
        L, W = SIZES.get(typ, (4.5, 1.8))
        # count frames from the first: rounding time * rate frame by frame can give two
        # samples the same number at exact halves (Python rounds 175.5 and 176.5 both to 176)
        f = int(np.floor(T[0] * FPS + 0.5)) + np.arange(len(T), dtype=np.int64)
        a, n = len(agents["agent_id"]), len(T)
        rows["frame"].append(f.astype(np.int32))
        rows["agent"].append(np.full(n, a, np.int32))
        for key, val in (("x", sx), ("y", sy), ("vx", vx), ("vy", vy), ("yaw", yaw)):
            rows[key].append(val.astype(np.float32))
        rows["real"].append(measured)
        agents["agent_id"].append(tid)
        agents["cls"].append(CLASS.get(typ, "other"))
        agents["raw_type"].append(typ)
        agents["length"].append(L)
        agents["width"].append(W)
        agents["row0"].append(row)
        agents["nrow"].append(n)
        agents["f0"].append(int(f[0]))
        agents["f1"].append(int(f[-1]))
        row += n
    rows = {k: np.concatenate(v) for k, v in rows.items()}
    agents = {
        "agent_id": np.array(agents["agent_id"], np.int64), "cls": np.array(agents["cls"]),
        "raw_type": np.array(agents["raw_type"]), "length": np.array(agents["length"], np.float32),
        "width": np.array(agents["width"], np.float32), "row0": np.array(agents["row0"], np.int64),
        "nrow": np.array(agents["nrow"], np.int64), "f0": np.array(agents["f0"], np.int32),
        "f1": np.array(agents["f1"], np.int32),
    }
    day, drone = name.split("_")[0], name.split("_")[1]
    meta = {"dataset": "pNEUMA", "site": drone, "recording": name, "fps": FPS,
            "frame": "metres east and north of lat %.6f lon %.6f (equirectangular)" % (lat0, lon0),
            "source": "data/pneuma/pNEUMA_dataset.zip:" + member,
            "licence": "CC BY 4.0, Barmpounakis and Geroliminis 2020, doi 10.5281/zenodo.10491409",
            "sizes": "nominal per type (pNEUMA does not measure them): %s" % json.dumps(SIZES),
            "smoothing": "every 2nd sample (12.5 Hz), Kalman + RTS q=2.0 r=0.1"}
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, name + ".npz")
    tracks.save(path, rows, agents, meta)
    types = {k: int(v) for k, v in zip(*np.unique(agents["raw_type"], return_counts=True))}
    sp = np.hypot(rows["vx"], rows["vy"]) * 3.6
    print("%-24s %5d vehicles %8d rows  speed p50 %.0f p99 %.0f km/h  %s  %3.0f s"
          % (name, len(agents["agent_id"]), len(rows["frame"]), np.median(sp[sp > 2]), np.percentile(sp, 99), types, time.time() - t0), flush=True)


def main(args):
    with zipfile.ZipFile(ZIP) as zf:
        allnames = sorted(os.path.basename(n)[:-4] for n in zf.namelist() if n.endswith(".csv"))
    names = [n for n in allnames if any(n == a or n.startswith(a + "_") for a in args)]
    if not names:
        sys.exit("nothing matches; files look like " + ", ".join(allnames[:3]))
    for n in names:
        convert(n)


if __name__ == "__main__":
    main(sys.argv[1:] or ["20181024_d1"])
