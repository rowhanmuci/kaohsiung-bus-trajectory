"""Shared pieces of the UniTraj fine-tuning on the Kaohsiung bus data: paths, model loading, batching.

Input format follows the official TrajectoryDataset (UniTraj/utils/dataset.py), so the pre-trained weights see
what they were trained on: (lng, lat) minus the trip's first fix, normalised with the repo's mean / std, padded to
200 positions; the interval of each fix is the seconds since the previous fix (0 for the first and for padding).

Masking follows HW1's evaluation (repair_eval.keep_mask): keep every k-th fix plus the last, reconstruct the rest.
RANDOM ("r50") is the paper's recovery setting instead: half of the fixes (n // 2) masked at random, the first and
the last kept; at evaluation the draw is seeded by the trip id, so every method sees the same mask.
The model's encoder needs the same number of masked positions for every trajectory in a batch, so (as in the
official dataset) the count is topped up with padding positions; real visible fixes always stay visible.
"""
import importlib.util
from pathlib import Path

import numpy as np
import torch

PROJECT = Path(__file__).resolve().parents[1]           # Final/project
ROOT = PROJECT.parents[1]                                # course folder
HW1_SCRIPTS = ROOT / "HW1" / "scripts"
REPO = PROJECT / "UniTraj"                               # official code + model.pt
DATA = PROJECT / "data" / "processed"
RUNS = PROJECT / "runs"
STATIC = PROJECT / "data" / "static"
# per city: OSM drive network (HMM map matching, on-road share) and TDX route shapes (within-30 m-of-route share)
NETWORK = {"kaohsiung": ROOT / "HW1" / "data" / "static" / "osm" / "kaohsiung_drive.graphml",
           "taipei": STATIC / "osm" / "taipei_drive.graphml"}
SHAPES = {"kaohsiung": ROOT / "HW1" / "data" / "static" / "tdx_bus_shape_kaohsiung.json",
          "taipei": STATIC / "tdx_bus_shape_taipei.json"}


def city_of(data):
    """City of a trip table under data/processed/ (trips_taipei*.pkl: Taipei; the rest: Kaohsiung)."""
    return "taipei" if data.startswith("trips_taipei") else "kaohsiung"

L = 200            # positions per trajectory (padding length), as in pre-training
MAX_TRIP = 190     # longer training trips are cut into chunks, leaving padding slots to top up the mask count
MEAN = np.array([5.3311563533497974e-05, -7.49477039789781e-05])   # repo Normalize defaults (degrees)
STD = np.array([0.049923088401556015, 0.040688566863536835])
KS = (2, 4, 8)     # sparsity levels: keep 1 of every k fixes
RANDOM = "r50"     # mask code for random masking of 50% of the fixes
RANDOM_SEED = 50

_spec = importlib.util.spec_from_file_location("unitraj_model", REPO / "utils" / "unitraj.py")
unitraj = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(unitraj)


def build_model(init="pretrained", dt_scale=1.0, seed=0):
    """UniTraj with the paper's settings (Table 5, as in main.py).

    init: "pretrained" loads model.pt; "scratch" keeps the random initialisation.
    dt_scale: the interval-embedding weight is divided by it, which is the same as feeding dt / dt_scale
    (verified on model.pt), so the data always stays in seconds.
    """
    torch.manual_seed(seed)
    model = unitraj.UniTraj(trajectory_length=L, patch_size=1, embedding_dim=128, encoder_layers=8,
                            encoder_heads=4, decoder_layers=4, decoder_heads=4, mask_ratio=0.5)
    if init == "pretrained":
        model.load_state_dict(torch.load(REPO / "model.pt", map_location="cpu", weights_only=True))
    elif init != "scratch":
        raise ValueError(f"unknown init {init!r}")
    with torch.no_grad():
        model.interval_embedding.weight /= dt_scale
    return model


def load_trained(path):
    """A fine-tuned checkpoint (state_dict saved by train.py; the dt scale is already inside its weights)."""
    model = build_model("scratch", 1.0)
    model.load_state_dict(torch.load(path, map_location="cpu", weights_only=True))
    return model


def keep_mask(n, k, offset=0):
    """Visible fixes: every k-th from `offset`, plus the first and the last. offset 0 = HW1's keep_mask."""
    keep = np.zeros(n, bool)
    keep[offset::k] = True
    keep[0] = keep[-1] = True
    return keep


def visible(trip, k, rng=None):
    """Keep mask of one trip. k an int: every k-th fix (random offset if rng is given, else HW1's); k == RANDOM:
    n // 2 of the fixes between the first and the last masked at random (rng, or a draw seeded by the trip id)."""
    n = len(trip["t"])
    if k == RANDOM:
        r = rng if rng is not None else np.random.default_rng([RANDOM_SEED, int(trip["trip_id"])])
        keep = np.ones(n, bool)
        keep[1 + r.choice(n - 2, n // 2, replace=False)] = False
        return keep
    return keep_mask(n, k, int(rng.integers(k)) if rng is not None else 0)


def make_batch(trips, k, rng=None):
    """Model inputs for trips that share one sparsity k.

    rng: random keep offsets and random padding top-up (training); None: offset 0 and the first free padding
    slots (evaluation; the visible fixes are exactly HW1's).
    Returns X [B, 2, L], IV [B, L], IDX [B, n_mask] (masked positions), W [B, L] (1 at masked real fixes, the
    loss / evaluation targets) and the keep masks.
    """
    B = len(trips)
    X = np.zeros((B, 2, L), np.float32)
    IV = np.zeros((B, L), np.float32)
    W = np.zeros((B, L), np.float32)
    keeps = []
    for b, tr in enumerate(trips):
        n = len(tr["t"])
        keep = visible(tr, k, rng)
        X[b, :, :n] = ((tr["ll"] - tr["ll"][0] - MEAN) / STD).T
        IV[b, 1:n] = np.diff(tr["t"])
        W[b, :n] = ~keep
        keeps.append(keep)
    n_mask = max(1, max(int((~kp).sum()) for kp in keeps))
    idx = np.zeros((B, n_mask), np.int64)
    for b, kp in enumerate(keeps):
        n = len(kp)
        real = np.flatnonzero(~kp)
        free = np.arange(n, L)
        need = n_mask - len(real)
        if need > len(free):
            raise ValueError(f"trip of {n} fixes leaves too few padding slots; cut trips to {MAX_TRIP} fixes")
        pad = rng.choice(free, need, replace=False) if rng is not None else free[:need]
        idx[b] = np.sort(np.r_[real, pad])
    return torch.from_numpy(X), torch.from_numpy(IV), torch.from_numpy(idx), torch.from_numpy(W), keeps


def to_lonlat(pred, trip):
    """Model output [2, L] (normalised offsets) -> (lon, lat) of the trip's fixes, shape [n, 2]."""
    n = len(trip["t"])
    return pred[:, :n].T * STD + MEAN + trip["ll"][0]


def meters(a, b):
    """Approximate ground distance (m) between (lon, lat) arrays (equirectangular; fine at city scale)."""
    k = np.cos(np.radians(b[:, 1]))
    return np.hypot((a[:, 0] - b[:, 0]) * 111320 * k, (a[:, 1] - b[:, 1]) * 110540)


@torch.no_grad()
def predict(model, trips, k, device, batch=256, seed=0):
    """Reconstruct the masked fixes of `trips` at sparsity k (HW1's masking). Returns one (lon, lat) array
    [n, 2] per trip; the encoder shuffles visible tokens with numpy's global RNG, so it is seeded here."""
    model.eval()
    out = []
    for i in range(0, len(trips), batch):
        chunk = trips[i:i + batch]
        X, IV, IDX, _, _ = make_batch(chunk, k)
        np.random.seed(seed)
        pred, _ = model(X.to(device), IV.to(device), IDX)
        pred = pred.float().cpu().numpy()
        out += [to_lonlat(p, tr) for p, tr in zip(pred, chunk)]
    return out
