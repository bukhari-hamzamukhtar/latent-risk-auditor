"""
make_figures.py  -  the two summary charts for the report and the next presentation.

    python -E -P src/make_figures.py

Reads results/margins/*.csv and writes, per dataset, into results/figures/:

    near_misses_<dataset>.png   resolvable near misses per group of road users, split by
                                which baseline would flag them: TTC, only PET, or neither
    margin_vs_pet_<dataset>.png on crossing conflicts, the timing margin against PET; the two
                                should agree there, and do on the hand-solved test case

Colours: the dataviz reference palette's first three categorical slots (blue, orange, aqua),
validated together with its script (all checks pass on the light surface; aqua is below 3:1
against it, so every bar carries a visible label). Text stays in neutral ink.
"""

import collections
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt   # noqa: E402
import numpy as np                # noqa: E402
from scipy import stats           # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import analyze_margins as am      # noqa: E402

ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "results", "figures")
SURFACE, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
BLUE, ORANGE, AQUA = "#2a78d6", "#eb6834", "#1baf7a"   # categorical slots 1 to 3, validated together

plt.rcParams.update({"font.family": "sans-serif", "font.sans-serif": ["Arial", "DejaVu Sans"],
                     "text.color": INK, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                     "axes.edgecolor": GRID, "figure.facecolor": SURFACE, "axes.facecolor": SURFACE,
                     "savefig.facecolor": SURFACE, "font.size": 10})


def group(r):
    c = (r["a_cls"], r["b_cls"])
    if "pedestrian" in c:
        return "a pedestrian involved"
    if "motorcycle" in c or "bicycle" in c:
        return "a motorcycle, moped or bicycle"
    if "three_wheeler" in c:
        return "a three-wheeler involved"
    return "cars, buses and trucks only"


def near_misses(rows, ds):
    """Near misses per group of road users, split by which baseline would flag them."""
    near = [r for r in rows if r["near"]]
    if not near:
        return None
    seen = collections.defaultdict(collections.Counter)
    for r in near:
        seen[am.seen_by(r)][group(r)] += 1
    groups = sorted({group(r) for r in near}, key=lambda g: sum(seen[k][g] for k in seen))
    parts = [("TTC", BLUE, "TTC flags it (minimum TTC at most %.0f s)" % am.TTC_LINE),
             ("PET", ORANGE, "only PET flags it (PET at most %.0f s)" % am.PET_LINE),
             ("neither", AQUA, "neither TTC nor PET flags it")]
    if seen["unknown"]:
        parts.append(("unknown", GRID, "TTC does not, PET not computed"))
    fig, ax = plt.subplots(figsize=(8.6, 0.62 * len(groups) + 2.1))
    y = np.arange(len(groups))
    left = np.zeros(len(groups))
    for key, col, lab in parts:
        v = np.array([seen[key][g] for g in groups], float)
        ax.barh(y, v, left=left, height=0.56, color=col, edgecolor=SURFACE, linewidth=2, label=lab)
        left += v
    nb = np.array([seen["neither"][g] for g in groups])
    for yi, tot_i, nb_i in zip(y, left, nb):
        ax.text(tot_i + left.max() * 0.012, yi, "%d   (%d%% seen by neither)" % (tot_i, round(100 * nb_i / tot_i)),
                va="center", fontsize=9, color=INK2)
    ax.set_yticks(y, groups)
    ax.set_xlabel("near misses (one small change away from a collision)")
    ax.set_xlim(0, left.max() * 1.36)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.tick_params(axis="y", length=0)
    tot, tn = int(left.sum()), int(nb.sum())
    ax.set_title("%s: %d near misses, %d of them (%d%%) flagged by neither TTC nor PET"
                 % (ds, tot, tn, round(100 * tn / tot)), loc="left", fontsize=11, color=INK)
    ax.legend(loc="lower right", frameon=False, fontsize=8.5)
    fig.tight_layout()
    path = os.path.join(OUT, "near_misses_%s.png" % ds)
    fig.savefig(path, dpi=200)
    plt.close(fig)
    return path


def margin_vs_pet(rows, ds):
    cr = [r for r in rows if r["resolvable"] and r["type"] in ("angle", "head on")
          and np.isfinite(r["pet"]) and r["pet"] > 0 and np.isfinite(r["shift_s"])]
    if len(cr) < 20:
        return None
    pet = np.array([r["pet"] for r in cr]); shf = np.array([r["shift_s"] for r in cr])
    rho = stats.spearmanr(pet, shf)[0]
    fig, ax = plt.subplots(figsize=(5.6, 5.0))
    lim = float(min(4.0, max(np.percentile(pet, 99), np.percentile(shf, 99)) * 1.08))
    ax.plot([0, lim], [0, lim], color=INK2, linewidth=1, linestyle=(0, (4, 3)), zorder=1)
    ax.text(lim * 0.60, lim * 0.70, "margin = PET", ha="right", fontsize=8.5, color=INK2)   # above the line, clear of it
    ax.scatter(pet, shf, s=14, color=BLUE, alpha=0.55, edgecolors=SURFACE, linewidths=0.5, zorder=2)
    ax.set_xlim(0, lim); ax.set_ylim(0, lim)
    ax.set_xlabel("PET, post-encroachment time (s)")
    ax.set_ylabel("timing margin: arrival change that causes contact (s)")
    ax.grid(color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.set_title("%s crossing conflicts (%d): the timing margin\nagrees with PET, rank correlation %.3f" % (ds, len(cr), rho),
                 loc="left", fontsize=10.5)
    fig.tight_layout()
    path = os.path.join(OUT, "margin_vs_pet_%s.png" % ds)
    fig.savefig(path, dpi=200)
    plt.close(fig)
    return path


def main():
    os.makedirs(OUT, exist_ok=True)
    rows = am.load(None)
    if not rows:
        sys.exit("run src/run_margins.py first")
    for ds in sorted({r["dataset"] for r in rows}):
        sub = [r for r in rows if r["dataset"] == ds]
        for fn in (near_misses, margin_vs_pet):
            p = fn(sub, ds)
            if p:
                print(p)


if __name__ == "__main__":
    main()
