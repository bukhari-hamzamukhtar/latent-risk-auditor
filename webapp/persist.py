"""
webapp/persist.py  -  keeps the team copy's work when its server restarts (deploy/README.md).

A free Hugging Face Space forgets its disk whenever it restarts or wakes from sleep. Everything the
team adds while it runs (verdicts, audits of new footage, what-ifs, cameras) is a file under results/
or data/, so this copies every file that is new or changed since the server started into a private
dataset (STATE_REPO), a minute after a verdict and every few minutes otherwise, and restore() puts
them back before the server starts. A file someone's work deleted is listed in deleted.json and
deleted again on restore. Off unless STATE_REPO and HF_TOKEN are set, so the laptop copy never uses it.

    restore()   before the server starts (deploy/space/boot.py)
    start()     in the server: the background saver
    poke()      something worth keeping changed (a verdict): save within a minute
    final()     the server is stopping: save now
"""
import json
import os
import shutil
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STATE_REPO = os.environ.get("STATE_REPO", "")
TOKEN = os.environ.get("HF_WRITE_TOKEN") or os.environ.get("HF_TOKEN", "")   # the server keeps HF_TOKEN read-only
MANIFEST = os.path.join(ROOT, ".persist_manifest.json")     # what was last saved, kept across restarts
WATCH = ["results", os.path.join("data", "tracks"), os.path.join("data", "cameras")]   # uploaded videos are left out:
SKIP = (".tmp", ".pyc", ".part", ".lock", ".incomplete")                              # big, and deleted once tracked
EVERY, SOON, SETTLE = 240, 60, 10
_seen = {}                    # file -> (size, mtime) as last saved, or as found at start
_deleted = set()
_wake = threading.Event()
_lock = threading.Lock()
_started = False


def on():
    return bool(STATE_REPO and TOKEN)


def _scan():
    out = {}
    for top in WATCH:
        for dp, dn, fn in os.walk(os.path.join(ROOT, top)):
            dn[:] = [d for d in dn if d not in ("__pycache__", ".cache")]
            for f in fn:
                if f.endswith(SKIP):
                    continue
                p = os.path.join(dp, f)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                out[os.path.relpath(p, ROOT).replace(os.sep, "/")] = (st.st_size, st.st_mtime)
    return out


def restore():
    """The team's saved work back in place. Returns how many files came back."""
    global _deleted
    if not on():
        return 0
    from huggingface_hub import HfApi, snapshot_download
    api = HfApi(token=TOKEN)
    if not api.repo_exists(STATE_REPO, repo_type="dataset"):
        api.create_repo(STATE_REPO, repo_type="dataset", private=True)
        return 0
    tmp = os.path.join(ROOT, ".state_download")
    shutil.rmtree(tmp, ignore_errors=True)
    snapshot_download(STATE_REPO, repo_type="dataset", token=TOKEN, local_dir=tmp)
    n = 0
    for dp, dn, fn in os.walk(tmp):
        dn[:] = [d for d in dn if not d.startswith(".")]
        for f in fn:
            src = os.path.join(dp, f)
            rel = os.path.relpath(src, tmp).replace(os.sep, "/")
            if rel in ("deleted.json", "README.md", ".gitattributes"):
                continue
            dst = os.path.join(ROOT, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
            n += 1
    try:
        _deleted = set(json.load(open(os.path.join(tmp, "deleted.json"), encoding="utf-8")))
    except (OSError, ValueError):
        _deleted = set()
    for rel in _deleted:
        try:
            os.remove(os.path.join(ROOT, rel))
        except OSError:
            pass
    shutil.rmtree(tmp, ignore_errors=True)
    return n


def save():
    """Every file new or changed since the last save, and the list of deleted ones, in one commit."""
    if not on():
        return 0
    from huggingface_hub import CommitOperationAdd, CommitOperationDelete, HfApi
    with _lock:
        now, t = _scan(), time.time()
        changed = [rel for rel, v in now.items() if _seen.get(rel) != v and t - v[1] >= SETTLE]   # still being written: next time
        gone = [rel for rel in _seen if rel not in now]
        if not changed and not gone:
            return 0
        ops = [CommitOperationAdd(path_in_repo=rel, path_or_fileobj=os.path.join(ROOT, rel)) for rel in changed]
        api = HfApi(token=TOKEN)
        if gone:
            _deleted.update(gone)
            _deleted.difference_update(changed)
            have = set(api.list_repo_files(STATE_REPO, repo_type="dataset"))
            ops += [CommitOperationDelete(path_in_repo=rel) for rel in gone if rel in have]
        ops.append(CommitOperationAdd(path_in_repo="deleted.json", path_or_fileobj=json.dumps(sorted(_deleted)).encode()))
        api.create_commit(STATE_REPO, repo_type="dataset", operations=ops,
                          commit_message="team work: %d files changed, %d deleted" % (len(changed), len(gone)))
        for rel in changed:
            _seen[rel] = now[rel]
        for rel in gone:
            _seen.pop(rel, None)
        _write_manifest()
        print("persist: saved %d changed and %d deleted files" % (len(changed), len(gone)), flush=True)
        return len(changed) + len(gone)


def _write_manifest():
    tmp = MANIFEST + ".tmp"
    json.dump({"seen": _seen, "deleted": sorted(_deleted)}, open(tmp, "w", encoding="utf-8"))
    os.replace(tmp, MANIFEST)


def _loop():
    while True:
        _wake.wait(EVERY)
        if _wake.is_set():
            _wake.clear()
            time.sleep(SOON)                       # gather a burst of verdicts into one save
        try:
            save()
        except Exception as e:                     # noqa: BLE001  the hub can be briefly unreachable: try next time
            print("persist: saving failed, trying again later: %s" % e, flush=True)


def start():
    """Remember what is on disk now (the bundle plus restored work) and start saving changes."""
    global _started
    if not on() or _started:
        return
    from huggingface_hub import HfApi
    HfApi(token=TOKEN).create_repo(STATE_REPO, repo_type="dataset", private=True, exist_ok=True)
    try:                                       # what was saved before this start: anything changed since is saved next
        m = json.load(open(MANIFEST, encoding="utf-8"))
        _seen.update({k: tuple(v) for k, v in m["seen"].items()})
        _deleted.update(m.get("deleted", []))
    except (OSError, ValueError, KeyError):    # first start on this disk: what is here now is the baseline
        _seen.update(_scan())
        _write_manifest()
    threading.Thread(target=_loop, daemon=True, name="persist").start()
    _started = True
    print("persist: saving the team's work to %s" % STATE_REPO, flush=True)


def poke():
    if _started:
        _wake.set()


def final():
    if _started:
        try:
            save()
        except Exception as e:                     # noqa: BLE001
            print("persist: last save failed: %s" % e, flush=True)
