"""
make_figure.py  -  the paper's map figure, drawn at one column's width so its text stays readable.

    python -E -P paper/make_figure.py        # -> paper/figures/where_fluid.png

It redraws the same recording and the same squares as the audit report's map
(results/scene/summary_FLUID_FI.json), only smaller and without a title, since the caption
says what it is.
"""
import glob, json, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "src"))
import scene_audit, tracks  # noqa: E402

DS, SITE = "FLUID", "FI"
s = json.load(open(os.path.join(ROOT, "results", "scene", "summary_%s_%s.json" % (DS, SITE)), encoding="utf-8"))
name = s.get("map_recording") or s["recordings"][0]
rec = tracks.load(glob.glob(os.path.join(ROOT, "data", "tracks", "*", name + ".npz"))[0])
W = np.load(os.path.join(ROOT, "results", "scene", name + ".npz"))["worlds"]
os.makedirs(os.path.join(HERE, "figures"), exist_ok=True)
out = os.path.join(HERE, "figures", "where_fluid.png")
scene_audit.draw_where(W, rec, s["sweep"]["cell_m"], out, width=3.4, font=7)
print(name, "->", out)
