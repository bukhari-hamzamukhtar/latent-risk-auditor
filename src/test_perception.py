"""
test_perception.py  -  known-answer checks for the perception plumbing (BO-1), no video needed.

    python -E -P src/test_perception.py

1. The homography: a synthetic camera (known pinhole looking down at a road) projects ground
   points to pixels; fitting from 6 marked points must recover metres everywhere on the road,
   and with 1 pixel of marking noise the held-out error must stay small.
2. Detections to tracks: two road users drive known straight paths; their box-bottom points
   are projected through the same camera with 1 pixel of jitter, then perception.to_tracks
   turns them into the common track format. Speed and heading must come back right.
"""
import os, sys, tempfile
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import perception, tracks  # noqa: E402

FAILS = []


def check(name, got, want, tol):
    ok = abs(got - want) <= tol
    print("  %-52s got %8.3f  want %8.3f +- %.3f  %s" % (name, got, want, tol, "ok" if ok else "FAIL"))
    if not ok:
        FAILS.append(name)


def camera():
    """A pole camera 8 m up, 10 m behind the road origin, tilted 35 degrees down."""
    f, cx, cy = 1000.0, 960.0, 540.0
    tilt = np.radians(35)
    R = np.array([[1, 0, 0], [0, -np.sin(tilt), -np.cos(tilt)], [0, np.cos(tilt), -np.sin(tilt)]])
    C = np.array([0.0, -10.0, 8.0])
    K = np.array([[f, 0, cx], [0, f, cy], [0, 0, 1]])

    def project(x, y):
        P = np.stack([x, y, np.zeros_like(x)], 1) - C
        c = (K @ (R @ P.T)).T
        return c[:, 0] / c[:, 2], c[:, 1] / c[:, 2]
    return project


def main():
    rng = np.random.default_rng(0)
    project = camera()
    print("1. homography from marked points")
    world = np.array([[-6, 5], [6, 5], [-6, 30], [6, 30], [0, 15], [-3, 22]], float)
    u, v = project(world[:, 0], world[:, 1])
    H = perception.fit_h(np.stack([u, v], 1), world)
    gx, gy = np.meshgrid(np.linspace(-6, 6, 7), np.linspace(5, 30, 11))
    gu, gv = project(gx.ravel(), gy.ravel())
    x, y = perception.to_world(H, gu, gv)
    check("exact marks: worst error on the road (m)", float(np.hypot(x - gx.ravel(), y - gy.ravel()).max()), 0.0, 1e-3)
    cam = {"image": np.stack([u + rng.normal(0, 1, 6), v + rng.normal(0, 1, 6)], 1).tolist(), "world": world.tolist(),
           "check_image": np.stack([gu, gv], 1).tolist(), "check_world": np.stack([gx.ravel(), gy.ravel()], 1).tolist()}
    _, err, how = perception.position_error(cam)
    check("1 px marking noise: median held-out error (m)", float(np.median(err)), 0.0, 0.10)

    print("2. detections -> tracks")
    fps = 25.0
    t = np.arange(0, 8, 1 / fps)
    rows = []
    paths = {1: (lambda tt: (-2 + 0 * tt, 6 + 2.5 * tt), "car", 2.5, np.pi / 2),            # 9 km/h, straight ahead
             2: (lambda tt: (-8 + 3.0 * tt, 18 + 0 * tt), "motorcycle", 3.0, 0.0)}           # crossing, 10.8 km/h
    for tid, (path, cls, _, _) in paths.items():
        x, y = path(t)
        uu, vv = project(x, y)
        for k in range(len(t)):
            rows.append((tid, k, cls, 0.9, uu[k] + rng.normal(0, 1), vv[k] + rng.normal(0, 1), 50.0, 30.0))
    perception.ROOT = tempfile.mkdtemp()
    path = perception.to_tracks(rows, H, fps, "synthetic", "test", "synthetic")
    rec = tracks.load(path)
    for a, (tid, (_, cls, speed, yaw)) in enumerate(paths.items()):
        tr = rec.track(a)
        mid = slice(len(tr["frame"]) // 4, 3 * len(tr["frame"]) // 4)
        check("road user %d (%s): speed (m/s)" % (tid, cls), float(np.median(np.hypot(tr["vx"][mid], tr["vy"][mid]))), speed, 0.15)
        d = np.angle(np.exp(1j * (tr["yaw"][mid] - yaw)))
        check("road user %d (%s): heading error (deg)" % (tid, cls), float(np.degrees(np.median(np.abs(d)))), 0.0, 3.0)
    print("\nALL CHECKS PASSED" if not FAILS else "\nFAILED: " + ", ".join(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
