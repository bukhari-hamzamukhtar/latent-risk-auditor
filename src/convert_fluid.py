"""
convert_fluid.py  -  FLUID trajectories -> the common track format (tracks.py).

    python -E -P src/convert_fluid.py

Reads data/fluid/<junction>/traj/*.csv and writes data/tracks/fluid/<junction>_<recording>.npz,
then prints the checks below for every recording, so a bad conversion is visible at once:

    frame rate     the CSV's own time column against frame * 0.1 s
    gaps           frames missing inside a track: up to MAX_FILL are filled by straight-line
                   interpolation and marked real=False, longer gaps split the track in two
    velocity       the published vx, vy against a finite difference of the positions
    speeds, sizes  per class, so a moped doing 120 km/h or a 9 m car stands out

FLUID: Chen et al., Scientific Data 2026, figshare 10.6084/m9.figshare.29974954, CC BY 4.0.
World coordinates are metres in a local transverse Mercator frame, one per junction.
"""

import glob
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tracks  # noqa: E402

ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "data", "fluid")
OUT = os.path.join(ROOT, "data", "tracks", "fluid")
FPS = 10.0
MAX_FILL = 5          # frames; longer holes split the track
COLS = ["frame", "id", "type", "cx_m", "cy_m", "vx", "vy", "yaw", "length_med", "width_med", "isReal", "time"]


def segments(frames, max_fill):
    """Split a sorted frame list into runs whose holes are at most max_fill frames."""
    cut = np.nonzero(np.diff(frames) > max_fill + 1)[0] + 1
    return np.split(np.arange(len(frames)), cut)


def convert(csv_path, junction):
    rec = os.path.basename(csv_path).replace("_Traj.csv", "").replace(".csv", "")
    df = pd.read_csv(csv_path, usecols=COLS)
    df = df.sort_values(["id", "frame"], kind="stable").reset_index(drop=True)

    # frame rate check: FLUID's time column should be frame / 10
    dt_err = float(np.nanmax(np.abs(df["time"].to_numpy() - df["frame"].to_numpy() / FPS)))

    rows = {k: [] for k in tracks.ROW_FIELDS}
    agents = {k: [] for k in tracks.AGENT_FIELDS}
    n_fill = n_split = 0
    row = 0
    for aid, g in df.groupby("id", sort=False):
        fr = g["frame"].to_numpy(np.int64)
        if len(np.unique(fr)) != len(fr):                    # duplicate frames: keep the first
            keep = np.unique(fr, return_index=True)[1]
            g, fr = g.iloc[keep], fr[keep]
        raw = g["type"].mode().iloc[0]
        L = float(np.nanmedian(g["length_med"])) if g["length_med"].notna().any() else np.nan
        Wd = float(np.nanmedian(g["width_med"])) if g["width_med"].notna().any() else np.nan
        segs = segments(fr, MAX_FILL)
        n_split += len(segs) - 1
        for s in segs:
            f = fr[s]
            full = np.arange(f[0], f[-1] + 1)
            n_fill += len(full) - len(f)
            def col(name):
                return np.interp(full, f, g[name].to_numpy(np.float64)[s])
            x, y = col("cx_m"), col("cy_m")
            vx = g["vx"].to_numpy(np.float64)[s]
            vy = g["vy"].to_numpy(np.float64)[s]
            if np.isnan(vx).any() or np.isnan(vy).any():      # derive missing velocity from positions
                fx = np.gradient(g["cx_m"].to_numpy(np.float64)[s], f / FPS) if len(f) > 1 else np.zeros(len(f))
                fy = np.gradient(g["cy_m"].to_numpy(np.float64)[s], f / FPS) if len(f) > 1 else np.zeros(len(f))
                vx, vy = np.where(np.isnan(vx), fx, vx), np.where(np.isnan(vy), fy, vy)
            vx, vy = np.interp(full, f, vx), np.interp(full, f, vy)
            yaw_src = g["yaw"].to_numpy(np.float64)[s]
            # interpolate heading through its unit vector, so 359 deg and 1 deg average to 0
            ok = ~np.isnan(yaw_src)
            if ok.any():
                c = np.interp(full, f[ok], np.cos(yaw_src[ok]))
                si = np.interp(full, f[ok], np.sin(yaw_src[ok]))
                yaw = np.arctan2(si, c)
            else:
                yaw = np.arctan2(vy, vx)
            real = np.isin(full, f) & np.interp(full, f, g["isReal"].fillna(1).to_numpy(np.float64)[s]).astype(bool)

            a = len(agents["agent_id"])
            n = len(full)
            rows["frame"].append(full.astype(np.int32))
            rows["agent"].append(np.full(n, a, np.int32))
            for k, v in (("x", x), ("y", y), ("vx", vx), ("vy", vy), ("yaw", yaw)):
                rows[k].append(v.astype(np.float32))
            rows["real"].append(real)
            agents["agent_id"].append(int(aid))
            agents["cls"].append(tracks.common_class(raw))
            agents["raw_type"].append(str(raw))
            agents["length"].append(L)
            agents["width"].append(Wd)
            agents["row0"].append(row)
            agents["nrow"].append(n)
            agents["f0"].append(int(full[0]))
            agents["f1"].append(int(full[-1]))
            row += n

    rows = {k: np.concatenate(v) for k, v in rows.items()}
    agents = {
        "agent_id": np.array(agents["agent_id"], np.int64),
        "cls": np.array(agents["cls"]),
        "raw_type": np.array(agents["raw_type"]),
        "length": np.array(agents["length"], np.float32),
        "width": np.array(agents["width"], np.float32),
        "row0": np.array(agents["row0"], np.int64),
        "nrow": np.array(agents["nrow"], np.int64),
        "f0": np.array(agents["f0"], np.int32),
        "f1": np.array(agents["f1"], np.int32),
    }
    meta = {
        "dataset": "FLUID", "site": junction, "recording": rec, "fps": FPS,
        "frame": "metres, local transverse Mercator per junction (see data/fluid/<junction>/map)",
        "source": os.path.relpath(csv_path, ROOT).replace("\\", "/"),
        "licence": "CC BY 4.0, Chen et al., Scientific Data 2026, doi 10.6084/m9.figshare.29974954",
    }
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, "%s_%s.npz" % (junction, rec))
    tracks.save(path, rows, agents, meta)
    return path, rows, agents, dt_err, n_fill, n_split


def check(rows, agents):
    """Velocity consistency and per-class speeds and sizes."""
    out = {}
    v_given, v_fd = [], []
    for a in range(len(agents["agent_id"])):
        s = slice(agents["row0"][a], agents["row0"][a] + agents["nrow"][a])
        if agents["nrow"][a] < 5:
            continue
        x, y = rows["x"][s].astype(np.float64), rows["y"][s].astype(np.float64)
        fx, fy = np.gradient(x, 1 / FPS), np.gradient(y, 1 / FPS)
        v_given.append(np.hypot(rows["vx"][s], rows["vy"][s]))
        v_fd.append(np.hypot(fx, fy))
    vg, vf = np.concatenate(v_given), np.concatenate(v_fd)
    moving = vf > 1.0
    out["vel_ratio"] = float(np.median(vg[moving] / vf[moving])) if moving.any() else np.nan
    out["per_class"] = {}
    for c in tracks.CLASSES:
        idx = np.nonzero(agents["cls"] == c)[0]
        if not len(idx):
            continue
        sp = []
        for a in idx:
            s = slice(agents["row0"][a], agents["row0"][a] + agents["nrow"][a])
            v = np.hypot(rows["vx"][s], rows["vy"][s])
            sp.append(v[v > 0.5])
        out["per_class"][c] = (np.concatenate(sp) * 3.6 if sp else np.array([]),
                               agents["length"][idx], agents["width"][idx])
    return out


def main():
    files = []
    for j in ("FI", "FIDRT", "TI"):
        files += [(p, j) for p in sorted(glob.glob(os.path.join(SRC, j, "traj", "*.csv")))]
    if not files:
        sys.exit("no FLUID csv files under " + SRC)
    tot_rows = tot_agents = 0
    pool = {}
    for p, j in files:
        path, rows, agents, dt_err, n_fill, n_split = convert(p, j)
        c = check(rows, agents)
        for k, (sp, L, Wd) in c["per_class"].items():
            acc = pool.setdefault(k, [[], [], []])
            acc[0].append(sp); acc[1].append(L); acc[2].append(Wd)
        n = len(agents["agent_id"])
        tot_rows += len(rows["frame"]); tot_agents += n
        interp = 100.0 * (1 - rows["real"].mean())
        print("%-28s %6d agents %8d rows  interp %4.1f%%  filled %d  split %d  time err %.3f s  |v| given/fd %.3f"
              % (os.path.basename(path), n, len(rows["frame"]), interp, n_fill, n_split, dt_err, c["vel_ratio"]))
    print("\nall FLUID: %d agents, %d rows -> %s" % (tot_agents, tot_rows, OUT))
    print("\nper class, all recordings (tracks, median km/h when moving, p99 km/h, median length m, width m):")
    for k in tracks.CLASSES:
        if k not in pool:
            continue
        sp, L, Wd = (np.concatenate(v) for v in pool[k])
        print("  %-14s %6d  %6.1f  %6.1f  %5.2f  %5.2f" % (
            k, len(L), np.median(sp) if len(sp) else np.nan, np.percentile(sp, 99) if len(sp) else np.nan,
            np.nanmedian(L), np.nanmedian(Wd)))


if __name__ == "__main__":
    main()
