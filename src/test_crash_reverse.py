"""
test_crash_reverse.py  -  crash_reverse.py against answers known in advance.

    python -E -P src/test_crash_reverse.py

1. Two 4.5 x 1.8 m cars cross at right angles, both at 10 m/s, centres meeting at t = 5 s.
   Their rectangles overlap while both centres are within 2.25 + 0.9 = 3.15 m of the
   crossing point, which is 0.315 s either side of t = 5 for each car. Shifting one car by d
   keeps them apart exactly when d >= 2 x 0.315 = 0.63 s, either way.
2. The same two cars, but one passes 10 m to the side: carried on straight they never touch,
   so there is nothing to undo.
3. Braking earlier must avoid the crossing crash with a finite lead, and slowing down from
   3 s before must too.
"""

import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import crash_reverse as cr  # noqa: E402

t = np.round(np.arange(0.0, 10.0 + 1e-9, 0.1), 3)
L, W = 4.5, 1.8
names = {"A": "car A", "B": "car B"}
ok = True


def check(name, cond, detail):
    global ok
    ok &= bool(cond)
    print("%-58s %s   %s" % (name, "PASSED" if cond else "FAILED", detail))


# 1. the crossing crash: first frame of contact is t = 4.7 (centres 3.0 m from the crossing)
t_c = 4.7
ma = cr.uncrashed(t, 10 * (t - 5), 0 * t, 0 * t, L, W, t_c, smooth=False)
mb = cr.uncrashed(t, 0 * t, 10 * (t - 5), 0 * t + np.pi / 2, L, W, t_c, smooth=False)
res = cr.analyse(ma, mb, t_c, names)
check("crossing: contact without any change", res["contact_without_change"], "")
timing = [s for s in res["single"] if s["family"] == "timing"]
later = [s["size"] for s in timing if s["sign"] > 0]
earlier = [s["size"] for s in timing if s["sign"] < 0]
check("crossing: A later by 0.63 s keeps them apart", later and abs(later[0] - 0.63) < 0.01,
      "found %s s" % (later[0] if later else None))
check("crossing: A earlier by 0.63 s keeps them apart", earlier and abs(earlier[0] - 0.63) < 0.01,
      "found %s s" % (earlier[0] if earlier else None))
brake = [s for s in res["single"] if s["family"] == "brake"]
check("crossing: braking earlier is a way out for both", len(brake) == 2,
      ", ".join("%s %.2f s" % (s["who"], s["size"]) for s in brake))
slow = [s for s in res["single"] if s["family"] == "speed" and s["sign"] < 0]
check("crossing: going slower is a way out", len(slow) >= 1, ", ".join("%s %.1f km/h" % (s["who"], s["size"]) for s in slow))
best = res["best_single"]
check("crossing: the most ordinary way out is the smallest z", best and best["z"] == min(s["z"] for s in res["single"]),
      best["text"] if best else "")
if res["best_pair"]:
    p = res["best_pair"]
    check("crossing: a pair of changes is cheaper than the best single one", p["cost"] < best["z"] ** 2,
          "%s + %s" % (p["A"]["text"], p["B"]["text"]))

# 2. passing 10 m to the side (5 m would still clip A's front): never touches when carried on straight
mb2 = cr.uncrashed(t, 0 * t + 10.0, 10 * (t - 5), 0 * t + np.pi / 2, L, W, t_c, smooth=False)
res2 = cr.analyse(ma, mb2, t_c, names)
check("offset: no contact, nothing to undo", not res2["contact_without_change"] and not res2["single"], "")

print("ALL PASSED" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
