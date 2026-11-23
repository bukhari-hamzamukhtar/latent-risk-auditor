"""
deploy/make_bundle.py  -  what the team's online copy runs on, sent to a private Hugging Face dataset:
the code, the tracks and audit results of every dataset except inD, and the detector weights.

    HF_TOKEN=... python -E -P -X utf8 deploy/make_bundle.py          # stage, then upload (resumable)
    python -E -P -X utf8 deploy/make_bundle.py --stage-only          # only build the staging folder

inD stays on the laptop: its licence allows research use but not passing the data on. Files are
hard-linked into a staging folder (nothing is copied), then sent with upload_large_folder, which
resumes after a dropped connection and skips what is already there. Run it again after changing the
code or adding results, then restart the Space (deploy/deploy_space.py restart).
"""
import glob
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BUNDLE = os.environ.get("BUNDLE_REPO", "bukhari-hamzamukhtar/lra-bundle")
STAGE = os.environ.get("STAGE", os.path.join(os.environ.get("TEMP", "/tmp"), "lra_bundle"))
TRACKS = ("dhatrax", "fluid", "india", "pneuma", "songdo", "scenario")
WEIGHTS = ("yolo11n.pt", "uvh26_yolo11s.pt", "yolow_pk_m.pt")
RESULT_DIRS = ("margins", "scene", "conflicts", "scenario", "webapp", "figures", "cases", "prob")
IND = {os.path.basename(p)[:-4] for p in glob.glob(os.path.join(ROOT, "data", "tracks", "ind", "*.npz"))}


def is_ind(rel):
    base = os.path.basename(rel)
    return "inD" in rel or any(base.startswith(r) for r in IND) or re.match(r"^loc\d_\d\d", base) is not None


def wanted():
    out = []

    def walk(top, keep=lambda rel: True):
        for dp, dn, fn in os.walk(os.path.join(ROOT, top)):
            dn[:] = [d for d in dn if d not in ("__pycache__", ".cache", "jobs") or top == "src"]
            for f in fn:
                rel = os.path.relpath(os.path.join(dp, f), ROOT).replace(os.sep, "/")
                if not rel.endswith((".pyc", ".tmp")) and keep(rel):
                    out.append(rel)

    for top in ("src", "webapp", "deploy"):
        walk(top)
    out += [os.path.relpath(p, ROOT).replace(os.sep, "/") for p in glob.glob(os.path.join(ROOT, "gpu", "*.py"))]
    out += [f for f in ("requirements.txt", "README.md") if os.path.exists(os.path.join(ROOT, f))]
    for ds in TRACKS:
        walk(os.path.join("data", "tracks", ds), keep=lambda rel: not is_ind(rel))   # scenario worlds of inD too
    walk(os.path.join("data", "cameras"))
    out += ["data/samples/" + w for w in WEIGHTS if os.path.exists(os.path.join(ROOT, "data", "samples", w))]
    for p in glob.glob(os.path.join(ROOT, "results", "*")):
        rel = os.path.relpath(p, ROOT).replace(os.sep, "/")
        if os.path.isfile(p) and not is_ind(rel) and os.path.getsize(p) < 20e6:
            out.append(rel)
    for d in RESULT_DIRS:
        walk(os.path.join("results", d), keep=lambda rel: not is_ind(rel))
    return sorted(set(out))


def stage():
    files = wanted()
    shutil.rmtree(STAGE, ignore_errors=True)
    total = 0
    for rel in files:
        src, dst = os.path.join(ROOT, rel), os.path.join(STAGE, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        try:
            os.link(src, dst)                      # same disk: a second name for the file, no copy
        except OSError:
            shutil.copy2(src, dst)
        total += os.path.getsize(src)
    scrub()
    print("staged %d files, %.2f GB, in %s" % (len(files), total / 1e9, STAGE), flush=True)
    return files


def scrub():
    """inD's entries out of the staged site list and verdicts. The staged files are second names of the
    laptop's, so each is unlinked first and written anew: the laptop's own copy is never changed."""
    import json
    p = os.path.join(STAGE, "results", "webapp", "sites.json")
    if os.path.exists(p):
        d = json.load(open(p, encoding="utf-8"))
        d["sites"] = [x for x in d["sites"] if x["ds"] != "inD"]
        os.remove(p)
        json.dump(d, open(p, "w", encoding="utf-8"))
    p = os.path.join(STAGE, "results", "webapp", "reviews.json")
    if os.path.exists(p):
        d = json.load(open(p, encoding="utf-8"))
        d = {k: v for k, v in d.items() if not is_ind(k.split("|")[0])}
        os.remove(p)
        json.dump(d, open(p, "w", encoding="utf-8"), indent=1)


def _same(path, remote):
    """True when the file on disk already has the content of the one in the store."""
    import hashlib
    lfs = getattr(remote, "lfs", None)
    data = open(path, "rb").read()
    if lfs:
        return hashlib.sha256(data).hexdigest() == (lfs.get("sha256") if isinstance(lfs, dict) else lfs.sha256)
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() == getattr(remote, "blob_id", None)


def upload(part_mb=200):
    """In commits of about part_mb, each retried after a dropped connection; a file already in the store
    with the same content is skipped, so running this again resumes where it stopped."""
    import time
    from huggingface_hub import CommitOperationAdd, HfApi
    api = HfApi(token=os.environ["HF_TOKEN"])
    api.create_repo(BUNDLE, repo_type="dataset", private=True, exist_ok=True)
    have = {f.path: f for f in api.list_repo_tree(BUNDLE, repo_type="dataset", recursive=True) if hasattr(f, "size")}
    todo = []
    for dp, dn, fn in os.walk(STAGE):
        for f in fn:
            p = os.path.join(dp, f)
            rel = os.path.relpath(p, STAGE).replace(os.sep, "/")
            if rel in have and have[rel].size == os.path.getsize(p) and _same(p, have[rel]):
                continue
            todo.append((rel, p, os.path.getsize(p)))
    parts, cur, size = [], [], 0
    for item in sorted(todo):
        cur.append(item)
        size += item[2]
        if size >= part_mb * 1e6 or len(cur) >= 300:
            parts.append(cur)
            cur, size = [], 0
    if cur:
        parts.append(cur)
    print("%d files to send (%.2f GB) in %d commits; %d already there" % (
        len(todo), sum(t[2] for t in todo) / 1e9, len(parts), len(have)), flush=True)
    for i, part in enumerate(parts):
        for attempt in range(6):
            try:
                api.create_commit(BUNDLE, repo_type="dataset",
                                  operations=[CommitOperationAdd(path_in_repo=r, path_or_fileobj=p) for r, p, s in part],
                                  commit_message="bundle part %d of %d" % (i + 1, len(parts)))
                print("part %d of %d sent (%.0f MB)" % (i + 1, len(parts), sum(s for _, _, s in part) / 1e6), flush=True)
                break
            except Exception as e:                 # noqa: BLE001  this network drops now and then
                print("part %d failed (%s); trying again" % (i + 1, str(e)[:120]), flush=True)
                time.sleep(20 * (attempt + 1))
        else:
            raise SystemExit("part %d would not go through; run this again to resume" % (i + 1))
    print("uploaded to", BUNDLE, flush=True)


if __name__ == "__main__":
    stage()
    if "--stage-only" not in sys.argv:
        upload()
