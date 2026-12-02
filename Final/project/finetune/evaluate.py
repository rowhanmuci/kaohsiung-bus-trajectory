"""Evaluate UniTraj on HW1's 224 test trips, in one table with HW1's methods (HMM, linear, spline, Kalman).

The masked fixes of every test trip are reconstructed at k = 2, 4, 8 with HW1's masking (keep every k-th fix plus
the last), so the targets are exactly HW1's. Metrics follow HW1 (repair_eval.py, route_shape_check.py), in
EPSG:3826 metres:
  MAE, RMSE, median, P90 of the error; along-track / cross-track MAE (direction of travel from the neighbouring
  true fixes); share of reconstructed points within 15 m of a road (OSM drive network); share within 30 m of the
  trip's official route shape (TDX).

Usage:
  python evaluate.py E1 E2 E3              # runs/<name>/best.pt
  python evaluate.py E1 --zero-shot 20     # also model.pt without fine-tuning, W_t / 20
Outputs: runs/eval/test_errors.parquet (one row per method, k and masked fix), runs/eval/test_summary.csv
"""
import argparse
import pickle
import sys

import numpy as np
import pandas as pd
import torch
from pyproj import Transformer
from shapely import STRtree, points

from common import DATA, HW1_SCRIPTS, KS, RUNS, build_model, keep_mask, load_trained, predict

sys.path.insert(0, str(HW1_SCRIPTS))
import map_matching as mm  # noqa: E402
import route_shape_check as rsc  # noqa: E402
from repair_eval import REPORT  # noqa: E402

COLS = ["k", "method", "n", "MAE", "RMSE", "median", "P90", "along_MAE", "cross_MAE", "on_road_15m", "within_30m_route"]


def errors(model, name, trips, device, to_xy):
    rows = []
    for k in KS:
        for p, tr in zip(predict(model, trips, k, device), trips):
            drop = np.flatnonzero(~keep_mask(len(tr["t"]), k))
            px, py = to_xy.transform(p[drop, 0], p[drop, 1])
            xy = tr["xy"]
            e = np.column_stack([px, py]) - xy[drop]
            u = xy[drop + 1] - xy[drop - 1]  # true direction of travel (HW1's along / cross split)
            u = u / np.maximum(np.linalg.norm(u, axis=1, keepdims=True), 1e-9)
            for j, i in enumerate(drop):
                rows.append((tr["trip_id"], k, name, int(i), float(np.hypot(*e[j])),
                             float(abs(e[j, 0] * u[j, 0] + e[j, 1] * u[j, 1])),
                             float(abs(e[j, 0] * u[j, 1] - e[j, 1] * u[j, 0])), float(px[j]), float(py[j])))
    return rows


def summarise(errs):
    return errs.groupby(["k", "method"]).agg(
        n=("err_m", "size"), MAE=("err_m", "mean"), RMSE=("err_m", lambda e: float(np.sqrt(np.mean(e ** 2)))),
        median=("err_m", "median"), P90=("err_m", lambda e: e.quantile(.9)), along_MAE=("along_m", "mean"),
        cross_MAE=("cross_m", "mean"), on_road_15m=("road_dist_m", lambda d: (d <= 15).mean()),
        within_30m_route=("d_route", lambda d: (d <= 30).mean())).round(3).reset_index()


def hw1_summary():
    """HW1's test-set numbers for the same trips and masks, with the official-route share."""
    s = pd.read_csv(REPORT / "repair_eval_summary.csv")
    r = pd.read_csv(REPORT / "route_shape_check.csv")
    r = r[r.check.str.startswith("masking")].assign(k=lambda d: d.check.str.extract(r"k=(\d+)")[0].astype(int))
    s = s.merge(r[["k", "set", "within_30m"]].rename(columns={"set": "method", "within_30m": "within_30m_route"}),
                on=["k", "method"], how="left")
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="*", help="run names under runs/")
    ap.add_argument("--zero-shot", type=float, help="also evaluate model.pt (no fine-tuning) with W_t / this")
    args = ap.parse_args()
    trips = [t for t in pickle.load(open(DATA / "trips_hw1.pkl", "rb")) if t["split"] == "test"]
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    to_xy = Transformer.from_crs("EPSG:4326", mm.METRIC_CRS, always_xy=True)

    models = [(f"unitraj_{r}", load_trained(RUNS / r / "best.pt")) for r in args.runs]
    if args.zero_shot:
        models.insert(0, (f"unitraj_zeroshot_dt/{args.zero_shot:g}", build_model("pretrained", args.zero_shot)))
    rows = []
    for name, model in models:
        rows += errors(model.to(device), name, trips, device, to_xy)
    errs = pd.DataFrame(rows, columns=["trip_id", "k", "method", "idx", "err_m", "along_m", "cross_m", "x", "y"])

    net = mm.RoadNetwork()
    _, errs["road_dist_m"] = STRtree(net.geom).query_nearest(points(errs.x, errs.y), return_distance=True,
                                                             all_matches=False)
    key = {t["trip_id"]: (t["route_uid"], t["direction"]) for t in trips}
    errs["d_route"] = rsc.dist_to_shape(errs.x.to_numpy(), errs.y.to_numpy(), errs.trip_id.map(key).to_numpy(),
                                        rsc.load_shapes())
    out = RUNS / "eval"
    out.mkdir(parents=True, exist_ok=True)
    errs.to_parquet(out / "test_errors.parquet", index=False)

    ours, hw1 = summarise(errs), hw1_summary()
    n_hw1 = hw1[hw1.method == "hmm"].set_index("k").n
    assert all(ours[ours.k == k].n.eq(n_hw1[k]).all() for k in KS), "masked fixes differ from HW1's"
    table = pd.concat([hw1, ours])[COLS].sort_values(["k", "MAE"]).reset_index(drop=True)
    table.to_csv(out / "test_summary.csv", index=False)
    print(table.to_string(index=False))


if __name__ == "__main__":
    main()
