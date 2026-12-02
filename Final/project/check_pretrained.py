"""Check UniTraj's released checkpoint (UniTraj/model.pt) and try it zero-shot on HW1 bus trips.

1. Structure: parameter count and encoder / decoder blocks, compared with the paper (2.38M, 8 / 4, d = 128).
2. Zero-shot recovery on 500 HW1 trips with 50% of each trip's points masked at random (never the first point).
   Input format follows the repo's TrajectoryDataset: (lng, lat) minus the first point, normalised with the repo's
   mean / std, time intervals in seconds, padded to 200 points, 100 masked positions (the rest come from padding).
   Compared with an untrained model of the same architecture, "predict the first point", and linear interpolation.
   The intervals are also rescaled to about 3 s (UniTraj was trained on 1-15 s sampling) to test the time embedding.

The checkpoint is loaded with weights_only=True (tensors only, no pickled code).
Run: python check_pretrained.py   (needs torch, timm, einops; UniTraj cloned into ./UniTraj)
"""
import importlib.util
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import torch

HERE = Path(__file__).resolve().parent
REPO = HERE / "UniTraj"
GPS = HERE.parents[1] / "HW1" / "data" / "processed" / "gps" / "gps_clean.parquet"
MEAN = np.array([5.3311563533497974e-05, -7.49477039789781e-05])  # the repo's Normalize defaults (degrees)
STD = np.array([0.049923088401556015, 0.040688566863536835])
L, N_MASK, N_TRIPS = 200, 100, 500

spec = importlib.util.spec_from_file_location("unitraj_model", REPO / "utils" / "unitraj.py")
unitraj = importlib.util.module_from_spec(spec)
spec.loader.exec_module(unitraj)


def build(seed=0):
    """The architecture main.py trains (matches the paper's Table 5)."""
    torch.manual_seed(seed)
    return unitraj.UniTraj(trajectory_length=L, patch_size=1, embedding_dim=128, encoder_layers=8, encoder_heads=4,
                           decoder_layers=4, decoder_heads=4, mask_ratio=0.5).eval()


def meters(lon_a, lat_a, lon_b, lat_b):
    k = np.cos(np.radians(lat_b))
    return np.hypot((lon_a - lon_b) * 111320 * k, (lat_a - lat_b) * 110540)


def structure(sd):
    blocks = lambda part: len({m.group(1) for k in sd for m in [re.search(rf"{part}\.transformer\.layers\.(\d+)\.", k)] if m})
    print(f"model.pt: {sum(v.numel() for v in sd.values()):,} parameters, encoder {blocks('encoder')} / "
          f"decoder {blocks('decoder')} blocks, spatial tokenizer {tuple(sd['encoder.tokenizer.weight'].shape)}")


def make_batch(clean, rng):
    n = clean.groupby("trip_id").size()
    tids = rng.choice(n[(n >= 10) & (n <= L)].index, N_TRIPS, replace=False)
    trajs, ivs, idx, truth, masks, times = [], [], [], [], [], []
    for tid in tids:
        t = clean[clean.trip_id == tid].sort_values("gps_time")
        ll = t[["lon", "lat"]].to_numpy()
        sec = (t.gps_time - t.gps_time.iloc[0]).dt.total_seconds().to_numpy()
        m = len(ll)
        real = np.sort(rng.choice(np.arange(1, m), m // 2, replace=False))
        pad = rng.choice(np.arange(m, L), N_MASK - len(real), replace=False)
        traj = np.zeros((L, 2)); traj[:m] = (ll - ll[0] - MEAN) / STD
        iv = np.zeros(L); iv[1:m] = np.diff(sec)
        trajs.append(traj.T); ivs.append(iv); idx.append(np.sort(np.r_[real, pad]))
        truth.append(ll); masks.append(real); times.append(sec)
    as_t = lambda a, dt: torch.tensor(np.stack(a), dtype=dt)
    return as_t(trajs, torch.float32), as_t(ivs, torch.float32), as_t(idx, torch.long), truth, masks, times


def model_errors(model, X, IV, IDX, truth, masks):
    with torch.no_grad():
        pred = model(X, IV, IDX)[0].numpy()
    return np.concatenate([meters(*(p.T[r] * STD + MEAN + ll[0]).T, ll[r, 0], ll[r, 1])
                           for p, ll, r in zip(pred, truth, masks)])


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sd = torch.load(REPO / "model.pt", map_location="cpu", weights_only=True)
    structure(sd)
    trained = build(); trained.load_state_dict(sd)
    clean = pd.read_parquet(GPS, columns=["trip_id", "gps_time", "lon", "lat"])
    X, IV, IDX, truth, masks, times = make_batch(clean, np.random.default_rng(0))
    rows = {
        "model.pt (intervals as recorded, ~60 s)": model_errors(trained, X, IV, IDX, truth, masks),
        "model.pt (intervals rescaled to ~3 s)": model_errors(trained, X, IV / 20, IDX, truth, masks),
        "untrained model": model_errors(build(), X, IV, IDX, truth, masks),
        "predict the first point": np.concatenate([meters(np.full(len(r), ll[0, 0]), np.full(len(r), ll[0, 1]),
                                                          ll[r, 0], ll[r, 1]) for ll, r in zip(truth, masks)]),
    }
    lin = []
    for ll, r, sec in zip(truth, masks, times):
        keep = np.setdiff1d(np.arange(len(ll)), r)
        lin.append(meters(np.interp(sec[r], sec[keep], ll[keep, 0]), np.interp(sec[r], sec[keep], ll[keep, 1]),
                          ll[r, 0], ll[r, 1]))
    rows["linear interpolation"] = np.concatenate(lin)
    print(f"{N_TRIPS} HW1 trips, {len(rows['linear interpolation']):,} masked points (50% random, 60 s sampling)")
    for name, e in rows.items():
        print(f"  {name:42s} MAE {e.mean():9.1f} m   median {np.median(e):8.1f} m")


if __name__ == "__main__":
    main()
