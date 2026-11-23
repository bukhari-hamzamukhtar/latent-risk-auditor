"""
test_ssm.py  -  checks ssm.py on cases where the right answer is known.

    python -E -P src/test_ssm.py

1. analytic cases: head on, rear end, overlap, parallel, side gap
2. 2,000 random pairs: ttc2d against brute-force stepping with overlap() every millisecond
3. a crossing whose PET and DGT can be worked out by hand
"""

import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ssm  # noqa: E402


def box(x, y, yaw, L=4.0, W=2.0):
    return ssm.corners(np.array([x]), np.array([y]), np.array([yaw]), np.array([L]), np.array([W]))


def ttc(a, b, va, vb):
    return float(ssm.ttc2d(a, b, np.array([va], float), np.array([vb], float))[0])


def check(name, got, want, tol):
    ok = abs(got - want) <= tol if np.isfinite(want) else not np.isfinite(got)
    print("  %-34s got %8.4f  want %8.4f  %s" % (name, got, want, "ok" if ok else "FAIL"))
    return ok


def main():
    good = True
    print("analytic cases")
    good &= check("head on, 10 m gap, 10 m/s closing", ttc(box(0, 0, 0), box(14, 0, np.pi), (5, 0), (-5, 0)), 1.0, 1e-9)
    good &= check("rear end, 6 m gap, 5 m/s closing", ttc(box(0, 0, 0), box(10, 0, 0), (10, 0), (5, 0)), 1.2, 1e-9)
    good &= check("already overlapping", ttc(box(0, 0, 0), box(3, 0.5, 0.3), (1, 0), (0, 0)), 0.0, 0)
    good &= check("parallel, same speed", ttc(box(0, 0, 0), box(0, 3, 0), (5, 0), (5, 0)), np.inf, 0)
    good &= check("moving apart", ttc(box(0, 0, 0), box(10, 0, 0), (-3, 0), (3, 0)), np.inf, 0)
    good &= check("side gap 1 m", float(ssm.gap(box(0, 0, 0), box(0, 3, 0))[0]), 1.0, 1e-9)
    good &= check("corner gap (3-4-5)", float(ssm.gap(box(0, 0, 0), box(7, 6, 0))[0]), 5.0, 1e-9)

    print("random pairs against brute force (1 ms steps, up to 6 s)")
    rng = np.random.default_rng(0)
    n = 2000
    xa = rng.uniform(-15, 15, n); ya = rng.uniform(-15, 15, n)
    xb = rng.uniform(-15, 15, n); yb = rng.uniform(-15, 15, n)
    ra, rb = rng.uniform(-np.pi, np.pi, n), rng.uniform(-np.pi, np.pi, n)
    La, Wa = rng.uniform(1.5, 12, n), rng.uniform(0.6, 3, n)
    Lb, Wb = rng.uniform(0.5, 12, n), rng.uniform(0.5, 3, n)
    va = rng.uniform(-12, 12, (n, 2)); vb = rng.uniform(-12, 12, (n, 2))
    ca, cb = ssm.corners(xa, ya, ra, La, Wa), ssm.corners(xb, yb, rb, Lb, Wb)
    got = ssm.ttc2d(ca, cb, va, vb)
    want = np.full(n, np.inf)
    alive = np.ones(n, bool)
    for k in range(0, 6001):
        t = k * 1e-3
        hit = ssm.overlap(ca + (va * t)[:, None], cb + (vb * t)[:, None]) & alive
        want[hit] = t
        alive &= ~hit
    both = np.isfinite(got) & np.isfinite(want)
    agree = (np.isfinite(got) == np.isfinite(want)) | (got > 5.99) | (want > 5.99)
    err = np.abs(got[both] - want[both])
    print("  pairs that ever touch within 6 s : %d of %d" % (np.isfinite(want).sum(), n))
    print("  hit / no-hit verdicts that agree : %d of %d" % (agree.sum(), n))
    print("  worst time error where both hit  : %.4f s (step is 0.001 s)" % (err.max() if len(err) else 0))
    good &= bool(agree.all()) and (not len(err) or err.max() <= 1.5e-3)

    print("crossing with a known PET")
    t = np.arange(0, 60) * 0.1                      # 10 frames a second, as in FLUID
    oa = ssm.occupancy(-20 + 10 * t, np.zeros_like(t), np.zeros_like(t), 4.0, 2.0, t)
    ob = ssm.occupancy(np.zeros_like(t), -30 + 10 * t, np.full_like(t, np.pi / 2), 4.0, 2.0, t)
    pet, dgt, cells = ssm.pet_dgt(oa, ob)
    # A's rear leaves the shared 2 m x 2 m square at 2.3 s; B's front reaches it at 2.7 s,
    # so PET is 0.4 s. A first enters it at 1.7 s and B at 2.7 s, so DGT is 1.0 s.
    # Cells are judged by their centres, which puts the corner cell 0.125 m inside the
    # square on each side: 0.025 s of bias, plus 0.02 s of interpolation step.
    good &= check("PET of the crossing", pet, 0.4, 0.05)
    good &= check("DGT of the crossing", dgt, 1.0, 0.05)
    print("  shared cells: %d (the square is 2 m x 2 m at 0.25 m cells, so about 64)" % cells)

    print("\nconflict types")
    for name, args, want in [
        ("one behind the other", (0, 0, 0, 8, 0, 0.05), "rear end"),
        ("side by side, same way", (0, 0, 0, 1, 3, 0), "sideswipe"),
        ("crossing at 90 deg", (0, 0, 0, 5, 5, np.pi / 2), "angle"),
        ("opposite directions", (0, 0, 0, 8, 1, np.pi), "head on"),
    ]:
        got = str(ssm.conflict_type(*args))
        print("  %-26s %-10s %s" % (name, got, "ok" if got == want else "FAIL, want " + want))
        good &= got == want

    print("\nALL CHECKS PASSED" if good else "\nSOME CHECKS FAILED")
    sys.exit(0 if good else 1)


if __name__ == "__main__":
    main()
