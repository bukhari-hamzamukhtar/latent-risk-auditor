"""
test_kinematics.py  -  does the smoother recover true motion from jittery detections?

    python -E -P src/test_kinematics.py

FLUID's drone positions are clean, so they serve as ground truth. Their published velocity
column does NOT: it differs from the derivative of their own positions by 0.18 m/s on a
typical frame and runs one to two frames ahead of it. The truth here is therefore the
central difference of the clean positions, not the published vx, vy. Each test track gets the kind of damage a CCTV tracker does:
Gaussian jitter on the ground point and frames the detector missed. The smoother has to
give back the true velocity. Plain differencing of the damaged positions is the reference.
Also picks q and r on half of the tracks and reports on the other half, so the chosen
setting is not tuned on the tracks it is scored on.
"""

import glob
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kinematics  # noqa: E402
import tracks      # noqa: E402

ROOT = os.path.dirname(HERE)
MAX_ACC = 10.0     # m/s^2, beyond what any road user here can do


def sample_tracks(n=400, seed=1):
    rng = np.random.default_rng(seed)
    out = []
    for p in sorted(glob.glob(os.path.join(ROOT, "data", "tracks", "fluid", "*.npz")))[:4]:
        rec = tracks.load(p)
        long_ = np.nonzero(rec.agents["nrow"] >= 80)[0]
        for a in rng.choice(long_, size=min(len(long_), n // 4), replace=False):
            tr = rec.track(a)
            if np.hypot(tr["vx"], tr["vy"]).max() < 2.0:      # keep road users that actually move
                continue
            t = tr["frame"] * rec.dt
            x, y = tr["x"].astype(float), tr["y"].astype(float)
            out.append((t, x, y, np.gradient(x, t), np.gradient(y, t), str(rec.agents["cls"][a])))
    return out


def damage(t, x, y, jitter, drop, rng):
    keep = rng.random(len(t)) >= drop
    keep[0] = keep[-1] = True
    return t[keep], x[keep] + rng.normal(0, jitter, keep.sum()), y[keep] + rng.normal(0, jitter, keep.sum())


def score(sample, q, r, jitter, drop, seed=7):
    rng = np.random.default_rng(seed)
    e_s, e_d = [], []
    for t, x, y, vx, vy, _ in sample:
        tt, xx, yy = damage(t, x, y, jitter, drop, rng)
        T, sx, sy, svx, svy, _ = kinematics.smooth_track(tt, xx, yy, q=q, r=r, dt=0.1)
        # Score away from the ends of a track (no future or past there), and only on frames
        # where the truth is physically possible: FLUID's own positions jump on about 1.7% of
        # frames, which shows up as a "true" acceleration above 10 m/s^2 that no road user
        # can produce, and no smoother should follow a jump in the ground truth.
        possible = np.hypot(np.gradient(vx, t), np.gradient(vy, t)) <= MAX_ACC
        possible[:3] = possible[-3:] = False
        e_s.append(np.hypot(svx - vx, svy - vy)[possible])
        dvx, dvy = np.gradient(xx, tt), np.gradient(yy, tt)          # differencing, kept frames only
        idx = np.rint((tt - t[0]) / 0.1).astype(int)
        e_d.append(np.hypot(dvx - vx[idx], dvy - vy[idx])[possible[idx]])
    e_s, e_d = np.concatenate(e_s), np.concatenate(e_d)
    return np.sqrt(np.mean(e_s ** 2)), np.sqrt(np.mean(e_d ** 2)), np.median(e_s)


def main():
    sample = sample_tracks()
    half = len(sample) // 2
    tune, test = sample[:half], sample[half:]
    print("tracks: %d to choose q and r, %d to report on" % (len(tune), len(test)))
    jitter, drop = 0.3, 0.10
    best = None
    for q in (0.5, 1.0, 2.0, 4.0, 8.0, 16.0):
        for r in (0.05, 0.1, 0.2, 0.3, 0.5):
            rm, _, _ = score(tune, q, r, jitter, drop)
            if best is None or rm < best[0]:
                best = (rm, q, r)
    _, q, r = best
    print("chosen on the first half: q = %.1f m^2/s^3, r = %.2f m" % (q, r))
    print("\nvelocity error on the held-out half (m/s), detections jittered and some missed:")
    print("  %-26s %10s %10s %15s" % ("damage", "smoothed", "differenced", "smoothed median"))
    for jit, dr in ((0.1, 0.0), (0.3, 0.10), (0.5, 0.20)):
        rs, rd, p95 = score(test, q, r, jit, dr)
        print("  jitter %.1f m, %2.0f%% missed   %10.3f %10.3f %15.3f" % (jit, 100 * dr, rs, rd, p95))
    ok = score(test, q, r, 0.3, 0.10)[0] < 0.5
    print("\n" + ("PASS: under 0.5 m/s at 0.3 m jitter" if ok else "FAIL"))
    print("use q=%.1f r=%.2f for CCTV-like data" % (q, r))


if __name__ == "__main__":
    main()
