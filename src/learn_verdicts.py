"""
src/learn_verdicts.py  -  learns from the team's verdicts which near misses are tracking errors.

    python -E -P -X utf8 src/learn_verdicts.py        # -> results/webapp/verdict_model.json, verdict_scores.csv

Every verdict of "real" or "tracking error" in results/webapp/reviews.json is one example ("unsure"
teaches nothing and is left out). Each near miss is described by what the audit already measured:
the two speeds, the smallest change that makes it collide (timing, braking, speed), TTC, PET and the
closest gap, which standard measure flagged it, the kind of encounter, the two road-user classes, and
the audit's own warning signs (boxes already touching in the recording, a track that turns back on
itself, a short track fragment, how many frames could be replayed). A logistic regression learns from
the examples; its accuracy is measured on examples it did not learn from (cross-validation) and set
against always guessing the commoner verdict, so the number says what the model is worth.

The model is used only when it has at least MIN_EACH examples of each verdict: then the review queue
hands out first the cases it is least sure about (each verdict teaches it the most there), and every
near miss of every site gets the model's chance of being a tracking error (verdict_scores.csv), shown
on its page. The web app runs this again a couple of minutes after verdicts change.
"""
import csv
import glob
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WEB = os.path.join(ROOT, "results", "webapp")
MIN_EACH = 5
NUM = ["va", "vb", "timing", "shift", "brake", "speed", "ttc", "pet", "gap", "sev",
       "rec_min_gap", "min_gap", "replayed_frames"]
FLAGS = ["touching_in_recording", "track_reverses", "short_track"]
CLASSES = ["car", "bus", "truck", "motorcycle", "bicycle", "three_wheeler", "pedestrian", "other"]


def events():
    """Every near miss of every site, by id, with the site it belongs to."""
    out = {}
    for p in glob.glob(os.path.join(WEB, "events", "*.json")):
        site = os.path.basename(p)[:-5]
        for e in json.load(open(p, encoding="utf-8")):
            e = dict(e, site_key=site)
            out[e.get("id") or "%s|%d|%d|%.2f" % (e["file"], e["a"], e["b"], e["t"])] = e
    return out


def margin_extras(files):
    """The audit's warning signs per near miss, from results/margins/<file>.csv."""
    out = {}
    for f in files:
        p = os.path.join(ROOT, "results", "margins", f + ".csv")
        if not os.path.exists(p):
            continue
        with open(p, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                key = (f, min(int(r["a_id"]), int(r["b_id"])), max(int(r["a_id"]), int(r["b_id"])))
                out.setdefault(key, []).append(r)
    return out


def fnum(v):
    try:
        v = float(v)
        return v if np.isfinite(v) else np.nan
    except (TypeError, ValueError):
        return np.nan


def features(e, extras):
    rows = extras.get((e["file"], min(e["a"], e["b"]), max(e["a"], e["b"])), [])
    r = min(rows, key=lambda r: abs(fnum(r["t_star"]) - e["t"])) if rows else {}
    x = [fnum(e.get(k)) for k in NUM[:10]] + [fnum(r.get(k)) for k in NUM[10:]]
    x += [1.0 if str(r.get(k, "")).strip().lower() in ("1", "true", "yes") else 0.0 for k in FLAGS]
    x += [1.0 if e.get("seen") == s else 0.0 for s in ("TTC", "PET", "both", "neither")]
    x += [1.0 if e.get("type") == t else 0.0 for t in ("rear_end", "angle", "head_on", "crossing", "merge")]
    x += [float((e.get("ac") == c) + (e.get("bc") == c)) for c in CLASSES]
    return x


NAMES = NUM + FLAGS + ["seen_" + s for s in ("TTC", "PET", "both", "neither")] + \
        ["type_" + t for t in ("rear_end", "angle", "head_on", "crossing", "merge")] + ["n_" + c for c in CLASSES]


def main():
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import StratifiedKFold, cross_val_predict
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    verdicts = json.load(open(os.path.join(WEB, "reviews.json"), encoding="utf-8")) if os.path.exists(os.path.join(WEB, "reviews.json")) else {}
    ev = events()
    judged = {k: v["verdict"] for k, v in verdicts.items() if v.get("verdict") in ("real", "artefact")}
    counts = {"real": sum(1 for v in judged.values() if v == "real"), "artefact": sum(1 for v in judged.values() if v == "artefact"),
              "unsure": sum(1 for v in verdicts.values() if v.get("verdict") == "unsure")}
    out = {"trained": time.strftime("%Y-%m-%d %H:%M"), "examples": counts, "usable": False, "min_each": MIN_EACH}
    known = [k for k in judged if k in ev]
    if min(counts["real"], counts["artefact"]) < MIN_EACH or len(known) < 2 * MIN_EACH:
        out["why_not"] = "needs at least %d verdicts of each, real and tracking error (has %d and %d)" % (
            MIN_EACH, counts["real"], counts["artefact"])
        json.dump(out, open(os.path.join(WEB, "verdict_model.json"), "w", encoding="utf-8"), indent=1)
        print(out["why_not"])
        return
    files = sorted({ev[k]["file"] for k in ev})
    extras = margin_extras(files)
    X = np.array([features(ev[k], extras) for k in known], float)
    y = np.array([judged[k] == "artefact" for k in known], int)
    model = make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True), StandardScaler(),
                          LogisticRegression(C=0.5, class_weight="balanced", max_iter=2000))
    folds = min(5, int(min(y.sum(), len(y) - y.sum())))
    p_cv = cross_val_predict(model, X, y, cv=StratifiedKFold(folds, shuffle=True, random_state=0), method="predict_proba")[:, 1]
    acc = float(((p_cv >= 0.5) == y).mean())
    base = float(max(y.mean(), 1 - y.mean()))
    try:
        from sklearn.metrics import roc_auc_score
        auc = float(roc_auc_score(y, p_cv))
    except ValueError:
        auc = None
    model.fit(X, y)
    coef = model[-1].coef_[0]
    top = sorted(zip(NAMES, coef), key=lambda t: -abs(t[1]))[:6]
    ids = list(ev)
    P = model.predict_proba(np.array([features(ev[k], extras) for k in ids], float))[:, 1]
    with open(os.path.join(WEB, "verdict_scores.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "site", "p_tracking_error"])
        for k, p in zip(ids, P):
            w.writerow([k, ev[k]["site_key"], round(float(p), 3)])
    out.update(usable=acc > base, cv={"folds": folds, "accuracy": round(acc, 3), "auc": None if auc is None else round(auc, 3),
                                     "always_commoner": round(base, 3)},
               leans_on=[{"feature": n, "weight": round(float(c), 3)} for n, c in top],
               scored=len(ids), likely_tracking_errors=int((P >= 0.5).sum()))
    json.dump(out, open(os.path.join(WEB, "verdict_model.json"), "w", encoding="utf-8"), indent=1)
    print("learnt from %d verdicts (%d real, %d tracking error): right %.0f%% of the time on cases it did not see, "
          "against %.0f%% for always guessing the commoner verdict%s; %d of %d near misses look like tracking errors"
          % (len(y), counts["real"], counts["artefact"], 100 * acc, 100 * base, "" if auc is None else " (AUC %.2f)" % auc,
             out["likely_tracking_errors"], len(ids)))


if __name__ == "__main__":
    sys.exit(main())
