"""
test_margin.py  -  the margin search on two scenes whose margins can be worked out by hand.

    python -E -P src/test_margin.py

Crossing. A (4 m x 2 m) drives along +x at 10 m/s and B along +y at 10 m/s, B a little
later, so A clears the crossing 0.4 s before B arrives (A covers it between 1.7 and 2.3 s,
B between 2.7 and 3.3 s).
    A 0.4 s later                      -> they touch: shift margin 0.400 s
    A earlier (B later)                -> they only drift apart: no margin
    A slower from t = 0: 2.3/(1-f) = 2.7 -> f = 14.81%  = 5.33 km/h at 10 m/s
    B faster from t = 0: 2.7/(1+f) = 2.3 -> f = 17.39%  = 6.26 km/h

Rear end. B stands still (rear at x = -2). A comes at 10 m/s, brakes at 5 m/s^2 from
t = 2 s and stops with its front 2 m short of B.
    A brakes 0.2 s later               -> 2 m more travel: brake margin 0.200 s
    A 10% faster from t = 1 s          -> 20 m travelled x 10% = 2 m: 3.6 km/h at 10 m/s
    A earlier or later                 -> it still stops at the same spot: no shift margin
"""

import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import margin  # noqa: E402

DT = 0.1


def check(name, got, want, tol):
    if want is None:
        ok = got is None
        print("  %-44s got %-10s want none        %s" % (name, "none" if got is None else "%.4f" % got, "ok" if ok else "FAIL"))
        return ok
    ok = got is not None and abs(got - want) <= tol
    print("  %-44s got %-10s want %-9.4f %s" % (name, "none" if got is None else "%.4f" % got, want, "ok" if ok else "FAIL"))
    return ok


def best(res, fam, who, sign, key="margin"):
    for r in res:
        if r["family"] == fam and r["who"] == who and r["sign"] == sign:
            return r[key]
    return None


def crossing(smooth):
    t = np.arange(0, 60) * DT
    ma = margin.Motion(t, -20 + 10 * t, np.zeros_like(t), np.zeros_like(t), 4, 2, smooth=smooth)
    mb = margin.Motion(t, np.zeros_like(t), -30 + 10 * t, np.full_like(t, np.pi / 2), 4, 2, smooth=smooth)
    return margin.pair_margins(ma, mb, 2.5)


def rear_end(smooth):
    t = np.arange(0, 70) * DT
    xa = np.where(t < 2, -36 + 10 * t, -16 + 10 * (t - 2) - 2.5 * (t - 2) ** 2)
    xa = np.where(t >= 4, -6.0, xa)
    ma = margin.Motion(t, xa, np.zeros_like(t), np.zeros_like(t), 4, 2, smooth=smooth)
    mb = margin.Motion(t, np.zeros_like(t), np.zeros_like(t), np.zeros_like(t), 4, 2, smooth=smooth)
    return margin.pair_margins(ma, mb, 4.0)


def track_ends_midway(smooth):
    """A drives at 10 m/s and its track ends at t = 1 s (x = -10) while still moving, as when
    a tracker loses a road user. B stands at x = 0 throughout. They never meet in the
    recording, so a change of size zero must not make them touch. The first version of the
    search let A glide on after its track ended and reported a margin of zero here."""
    t = np.arange(0, 11) * DT
    ma = margin.Motion(t, -20 + 10 * t, np.zeros_like(t), np.zeros_like(t), 4, 2, smooth=smooth)
    tb = np.arange(0, 60) * DT
    mb = margin.Motion(tb, np.zeros_like(tb), np.zeros_like(tb), np.zeros_like(tb), 4, 2, smooth=smooth)
    return margin.pair_margins(ma, mb, 1.0)


def side_by_side(speed, r_min, L=4.0, W=2.0):
    """A and B drive side by side along +x at the same speed with 0.45 m of air between them.
    The sweep's drift (scene_audit.drift) moves A sideways by up to 1 m, eased in over 2 s:
    0.5 m to the left must touch B, 0.4 m must not, and no drift to the right ever touches. A
    car at 1 m/s cannot move half a metre sideways in 2 s (it would need a turn of radius about
    1.6 m), so with a car's turning limit nothing touches at that speed."""
    import scene_audit
    t = np.arange(0, 60) * DT
    ma = margin.Motion(t, -30 + speed * t, np.zeros_like(t), np.zeros_like(t), L, W, smooth=False)
    mb = margin.Motion(t, -30 + speed * t, np.full_like(t, W + 0.45), np.zeros_like(t), L, W, smooth=False)
    h = DT / margin.SUB
    T = np.arange(0, 5.9, h)
    x, y, yaw, pres = scene_audit.drift(ma, T, scene_audit.STEERS, 1.0, r_min=r_min)
    first = margin.contact(x, y, yaw, pres, mb.at(T), L, W, L, W, h)
    hits = scene_audit.STEERS[first >= 0]
    left = hits[hits > 0]
    return (float(left.min()) if len(left) else None), bool((hits < 0).any())


def main():
    good = True
    print("\ndrift (the sweep's steering what-if)")
    left, right = side_by_side(10.0, 5.0)
    good &= check("car at 10 m/s: smallest drift that touches", left, 0.5, 1e-9)
    good &= check("car at 10 m/s: drifting away touches", 1.0 if right else None, None, 0)
    left, right = side_by_side(1.0, 5.0)
    good &= check("car at 1 m/s: beyond its turning limit", left, None, 0)
    left, right = side_by_side(1.0, 0.0, 0.6, 0.6)
    good &= check("pedestrian at 1 m/s: no turning limit", left, 0.5, 1e-9)
    for smooth in (False, True):
        print("\n%s tracks" % ("Kalman-smoothed" if smooth else "exact"))
        res, touching, _ = crossing(smooth)
        print(" crossing (touching in the recording: %s)" % touching)
        good &= check("A later (shift +)", best(res, "shift", "A", +1), 0.400, 0.01)
        good &= check("A earlier (shift -)", best(res, "shift", "A", -1), None, 0)
        good &= check("A slower, fraction", best(res, "speed", "A", -1), 0.1481, 0.005)
        good &= check("A slower, km/h", best(res, "speed", "A", -1, "kmh"), 5.33, 0.2)
        good &= check("B faster, fraction", best(res, "speed", "B", +1), 0.1739, 0.005)
        good &= check("A faster (moves away)", best(res, "speed", "A", +1), None, 0)
        res, touching, _ = rear_end(smooth)
        print(" rear end (touching in the recording: %s)" % touching)
        good &= check("A brakes later", best(res, "brake", "A", +1), 0.200, 0.01)
        good &= check("A faster, km/h", best(res, "speed", "A", +1, "kmh"), 3.6, 0.15)
        good &= check("A later (shift +)", best(res, "shift", "A", +1), None, 0)
        good &= check("A earlier (shift -)", best(res, "shift", "A", -1), None, 0)
        good &= check("B (standing) faster", best(res, "speed", "B", +1), None, 0)
        good &= check("B brakes later (B never brakes)", best(res, "brake", "B", +1), None, 0)
        res, touching, _ = track_ends_midway(smooth)
        print(" track ends midway (touching in the recording: %s)" % touching)
        # to touch B (front at -2) by t = 1 s, A must cover 16 m instead of 10: 60% faster,
        # beyond the 50% searched, so there is no speed margin; and nothing at zero change
        good &= check("A faster: none within 50%", best(res, "speed", "A", +1), None, 0)
        good &= check("A slower", best(res, "speed", "A", -1), None, 0)
        good &= check("A later (shift +)", best(res, "shift", "A", +1), None, 0)
        good &= check("A earlier (shift -)", best(res, "shift", "A", -1), None, 0)
    print("\nALL CHECKS PASSED" if good else "\nSOME CHECKS FAILED")
    sys.exit(0 if good else 1)


if __name__ == "__main__":
    main()
