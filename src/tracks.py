"""
tracks.py  -  the one track format every dataset is converted into (BO-1, BO-2).

The engine only ever reads this format, so it does not care whether a clip came from a
Chinese drone, a Dhaka CCTV pole, an Athens drone swarm, or our own camera at the GIKI gate.

One file per recording, a compressed .npz, stored row by row (one row = one road user in
one frame), sorted by road user and then by frame. Dense [frame x road user] arrays would
be mostly empty: a 25-minute FLUID recording has 15,000 frames and about 2,000 road users,
but each one is on screen for well under a minute.

Rows
    frame   int32     frame number in the recording
    agent   int32     index into the per-agent arrays below
    x, y    float32   centre of the footprint on the ground, metres
    vx, vy  float32   velocity, metres per second
    yaw     float32   direction the body faces, radians, counter-clockwise from +x
    real    bool      False where the source filled a gap by interpolation

Agents
    agent_id   the id in the source dataset, so any result can be traced back. NOT unique:
               a source track cut at a long detection gap (DhaTraX) gives several rows
               with one id; look a road user up by id AND frame (run_margins.segment)
    cls        common class (CLASSES below)
    raw_type   the label the source used, kept verbatim
    length, width   footprint in metres (median over the track)
    row0, nrow      where the agent's rows sit; they are contiguous
    f0, f1          first and last frame

Meta (JSON): dataset, site, recording, fps, coordinate frame, source file, licence.
"""

import json
import os

import numpy as np

CLASSES = ("car", "bus", "truck", "motorcycle", "bicycle", "three_wheeler", "pedestrian", "other")


def workers(default=4):
    """How many processes the batch scripts start: FYP_WORKERS if it is set, else `default`.
    The default suits a 4-core laptop; on a 12-core machine set FYP_WORKERS=12."""
    try:
        return max(1, int(os.environ.get("FYP_WORKERS", default)))
    except ValueError:
        return default

# source label -> common class. Mopeds and e-bikes move like motorcycles (fast, narrow,
# weaving), and tricycles, rickshaws and CNGs share the three-wheeler footprint.
CLASS_MAP = {
    "car": "car", "van": "car", "taxi": "car", "suv": "car", "jeep": "car",
    "bus": "bus", "minibus": "bus", "coaster": "bus",
    "truck": "truck", "trailer": "truck", "lorry": "truck", "heavy vehicle": "truck",
    "medium vehicle": "truck", "pickup": "truck",
    "moped": "motorcycle", "motorcycle": "motorcycle", "motorbike": "motorcycle",
    "scooter": "motorcycle", "e-bike": "motorcycle", "ebike": "motorcycle",
    "bicycle": "bicycle", "bike": "bicycle", "cyclist": "bicycle",
    "tricycle": "three_wheeler", "rickshaw": "three_wheeler", "auto": "three_wheeler",
    "autorickshaw": "three_wheeler", "cng": "three_wheeler", "qingqi": "three_wheeler",
    "pedestrian": "pedestrian", "pedestrain": "pedestrian", "person": "pedestrian",
    # DhaTraX (Dhaka) labels
    "car_micro": "car", "ambulance": "car", "motor_cycle": "motorcycle", "bus_minibus": "bus",
    "pickup_truck": "truck", "special_purpose": "other",
    # pNEUMA (Athens) labels
    "medium vehicle": "truck", "heavy vehicle": "truck",
    # inD (Aachen) labels: trucks and buses share one class there
    "truck_bus": "truck",
}

ROW_FIELDS = ("frame", "agent", "x", "y", "vx", "vy", "yaw", "real")
AGENT_FIELDS = ("agent_id", "cls", "raw_type", "length", "width", "row0", "nrow", "f0", "f1")


def common_class(raw):
    return CLASS_MAP.get(str(raw).strip().lower(), "other")


class Recording:
    """A loaded recording. Rows are numpy arrays; agents are indexed 0..N-1."""

    def __init__(self, rows, agents, meta):
        self.rows, self.agents, self.meta = rows, agents, meta
        self.dt = 1.0 / float(meta["fps"])

    @property
    def n_agents(self):
        return len(self.agents["agent_id"])

    def track(self, a):
        """All rows of agent a, as a dict of arrays in frame order."""
        s = slice(int(self.agents["row0"][a]), int(self.agents["row0"][a] + self.agents["nrow"][a]))
        return {k: v[s] for k, v in self.rows.items()}

    def at(self, a, frame):
        """Row index of agent a at a frame, or -1 if it is not on screen then."""
        f0, f1 = int(self.agents["f0"][a]), int(self.agents["f1"][a])
        if frame < f0 or frame > f1:
            return -1
        return int(self.agents["row0"][a] + (frame - f0))

    def present(self, frame):
        """Indices of every agent on screen at a frame."""
        return np.nonzero((self.agents["f0"] <= frame) & (self.agents["f1"] >= frame))[0]


def save(path, rows, agents, meta):
    """Write one recording. Checks the invariants the engine relies on before writing."""
    n = len(agents["agent_id"])
    for a in range(n):
        r0, nr = int(agents["row0"][a]), int(agents["nrow"][a])
        fr = rows["frame"][r0:r0 + nr]
        assert np.all(rows["agent"][r0:r0 + nr] == a), "rows of agent %d are not contiguous" % a
        assert fr[0] == agents["f0"][a] and fr[-1] == agents["f1"][a], "f0/f1 wrong for agent %d" % a
        assert np.all(np.diff(fr) == 1), "agent %d has a gap in its frames" % a
    arrays = {"row_" + k: rows[k] for k in ROW_FIELDS}
    arrays.update({"agent_" + k: agents[k] for k in AGENT_FIELDS})
    arrays["meta"] = np.array(json.dumps(meta))
    np.savez_compressed(path, **arrays)


def load(path):
    z = np.load(path, allow_pickle=False)
    rows = {k: z["row_" + k] for k in ROW_FIELDS}
    agents = {k: z["agent_" + k] for k in AGENT_FIELDS}
    return Recording(rows, agents, json.loads(str(z["meta"])))
