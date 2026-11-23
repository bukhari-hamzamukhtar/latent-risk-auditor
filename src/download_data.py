"""
download_data.py  -  fetch the public traffic datasets the FYP starts with.

    python -I src/download_data.py fluid dhatrax      # small ones, about 1.8 GB
    python -I src/download_data.py pneuma             # 15.8 GB, run it separately
    python -I src/download_data.py india songdo       # about 1.3 GB

Everything comes from open repositories with a CC BY 4.0 licence, so no request
form and no login is needed:

    fluid    Figshare 29974954   China, drone, 10 fps, mopeds, labelled conflicts
    dhatrax  Zenodo 22157752     Dhaka, fixed CCTV, ground-plane trajectories
    pneuma   Zenodo 10491409     Athens, drone swarm, many motorcycles
    india    Zenodo 17745347     Delhi and Noida, drone, six roads of lane-less mixed traffic:
                                 two- and three-wheelers, buses, goods vehicles (Ali et al. 2025);
                                 each road is its own version of the record, so all five are taken
    songdo   Zenodo 13828384     Songdo, South Korea, drone swarm (Fonod et al. 2025); 40 GB in
                                 all, so only the three day-intersections whose conflicts FLUID's
                                 authors labelled most densely

Files land in data/<name>/. A download that stops halfway resumes from where it
stopped on the next run, and every file is checked against the checksum the
repository publishes, so a broken file is never mistaken for a good one.
"""

import hashlib
import json
import os
import sys
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(HERE), "data")
UA = {"User-Agent": "GIKI-FYP-PID52-downloader/1.0"}

# which files to take from each record (the rest are not needed yet)
WANT = {
    # raw drone video (17 GB) is skipped for now; one clip is enough to test perception later
    "fluid": ("figshare", "29974954", lambda n: n in ("README.md", "Conflict.zip", "derived_data.zip")),
    # DhaTrxOutput_raw.zip holds the same tracks without metric coordinates, so it is skipped
    "dhatrax": ("zenodo", "22157752", lambda n: n != "DhaTrxOutput_raw.zip"),
    "pneuma": ("zenodo", "10491409", lambda n: True),
    # DEL2, DEL3, DEL4, DEL5, NDA 1 and 2: one record (version) per road; plots are skipped
    "india": ("zenodo", ["17745348", "17845856", "17948345", "19699751", "19699810"],
              lambda n: n.lower().endswith((".csv", ".txt"))),
    "songdo": ("zenodo", "13828384", lambda n: n in ("2022-10-04_H.zip", "2022-10-05_H.zip", "2022-10-07_B.zip")),
}


def get_json(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def file_list(kind, rec):
    """[(name in the record, local name, url, algorithm, checksum, size)] for one record."""
    out = []
    if kind == "figshare":
        d = get_json("https://api.figshare.com/v2/articles/" + rec)
        for f in d["files"]:
            name = f["name"]
            # FLUID uploads three files all called derived_data.zip, one per junction,
            # so the local copy carries the file id to keep them apart
            local = "derived_data_%s.zip" % f["id"] if name == "derived_data.zip" else name
            out.append((name, local, f["download_url"], "md5",
                        f.get("computed_md5") or f.get("supplied_md5"), f["size"]))
    else:
        d = get_json("https://zenodo.org/api/records/" + rec)
        for f in d["files"]:
            algo, _, value = f["checksum"].partition(":")
            out.append((f["key"], f["key"], f["links"]["self"], algo, value, f["size"]))
    return out


def checksum(path, algo):
    h = hashlib.new(algo)
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def get_range(url, part, start, end, done):
    """Download bytes start..end (inclusive) of url into the file `part`, resuming it.

    Zenodo serves each connection at about 0.4 MB/s, so a big file is split into several
    ranges fetched side by side; each range is its own resumable file.
    """
    want = end - start + 1
    for attempt in range(1, 41):
        have = os.path.getsize(part) if os.path.exists(part) else 0
        if have == want:
            return
        if have > want:
            os.remove(part)
            have = 0
        hdr = dict(UA)
        hdr["Range"] = "bytes=%d-%d" % (start + have, end)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=hdr), timeout=120) as r:
                if r.status != 206 and not (start + have == 0 and end == want - 1):
                    raise RuntimeError("the server ignored the byte range")
                with open(part, "ab") as out:
                    while True:
                        block = r.read(1 << 20)
                        if not block:
                            break
                        out.write(block)
                        done[part] = out.tell()
        except Exception as e:                      # dropped connection, timeout, 5xx
            print("    %s attempt %d failed: %s" % (os.path.basename(part), attempt, e), flush=True)
            time.sleep(min(60, 5 * attempt))
    raise RuntimeError("could not finish " + part)


def fetch(url, path, size, parts=4):
    """Download url to path with `parts` parallel connections, then join the pieces."""
    if os.path.exists(path) and os.path.getsize(path) == size:
        return
    n = parts if size > 200e6 else 1
    step = -(-size // n)
    spans = [(i * step, min(size, (i + 1) * step) - 1) for i in range(n)]
    names = ["%s.part%d" % (path, i) for i in range(n)]
    # a single-connection download left by an earlier run becomes the first piece
    if os.path.exists(path) and not os.path.exists(names[0]):
        if os.path.getsize(path) <= spans[0][1] + 1:
            os.replace(path, names[0])
        else:
            os.remove(path)
    done = {p: (os.path.getsize(p) if os.path.exists(p) else 0) for p in names}
    start_bytes, t0 = sum(done.values()), time.time()
    workers = [threading.Thread(target=get_range, args=(url, p, a, b, done), daemon=True)
               for p, (a, b) in zip(names, spans)]
    for w in workers:
        w.start()
    while any(w.is_alive() for w in workers):
        time.sleep(30)
        got = sum(done.values())
        rate = (got - start_bytes) / max(time.time() - t0, 1e-6) / 1e6
        left = (size - got) / max(rate * 1e6, 1.0) / 60
        print("    %5.1f%%  %8.1f MB  %5.2f MB/s  about %.0f min left" % (100.0 * got / size, got / 1e6, rate, left), flush=True)
    for w in workers:
        w.join()
    if any(os.path.getsize(p) != b - a + 1 for p, (a, b) in zip(names, spans)):
        raise RuntimeError("a piece of %s is incomplete; run the script again to resume" % path)
    with open(path + ".joining", "wb") as out:
        for p in names:
            with open(p, "rb") as fh:
                for block in iter(lambda: fh.read(1 << 22), b""):
                    out.write(block)
    os.replace(path + ".joining", path)
    for p in names:
        os.remove(p)


def main(names):
    for name in names:
        kind, rec, keep = WANT[name]
        folder = os.path.join(DATA, name)
        os.makedirs(folder, exist_ok=True)
        files = []
        for r in (rec if isinstance(rec, list) else [rec]):
            for f in file_list(kind, r):
                if keep(f[0]):
                    # several records of one dataset can share file names (each has a Readme)
                    local = f[1] if not isinstance(rec, list) else "%s_%s" % (r, f[1].replace(" ", "_"))
                    files.append((f[0], local) + tuple(f[2:]))
        total = sum(f[5] for f in files) / 1e9
        print("%s: %d files, %.2f GB, %s record %s" % (name, len(files), total, kind, rec), flush=True)
        manifest = []
        for _, local, url, algo, value, size in files:
            path = os.path.join(folder, local)
            print("  %s  (%.1f MB)" % (local, size / 1e6), flush=True)
            fetch(url, path, size)
            ok = (value is None) or (checksum(path, algo) == value)
            print("    checksum %s" % ("ok" if ok else "MISMATCH, delete the file and run again"), flush=True)
            manifest.append({"file": local, "bytes": size, algo: value, "verified": ok, "url": url})
        with open(os.path.join(folder, "MANIFEST.json"), "w") as fh:
            json.dump({"dataset": name, "source": kind, "record": rec, "files": manifest}, fh, indent=1)
        print("%s done\n" % name, flush=True)


if __name__ == "__main__":
    args = sys.argv[1:] or ["fluid", "dhatrax"]
    bad = [a for a in args if a not in WANT]
    if bad:
        sys.exit("unknown dataset: %s (choose from %s)" % (", ".join(bad), ", ".join(WANT)))
    main(args)
