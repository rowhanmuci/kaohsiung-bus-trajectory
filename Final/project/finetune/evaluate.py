"""Evaluate UniTraj on the test trips, in one table with HW1's methods (HMM, linear, spline, Kalman).

--data trips_hw1.pkl (default): HW1's 224 test trips; HW1's own numbers are merged from its report.
--data trips_dates.pkl: the 12-01 test trips of the date split; HW1's methods come from eval_baselines.py
  (runs/eval_dates/baseline_errors.parquet), and every metric is computed here for all methods alike.

The masked fixes of every test trip are reconstructed at k = 2, 4, 8 with HW1's masking (keep every k-th fix plus
the last), so the targets are exactly HW1's. Metrics follow HW1 (repair_eval.py, route_shape_check.py), in
EPSG:3826 metres:
  MAE, RMSE, median, P90 of the error; along-track / cross-track MAE (direction of travel from the neighbouring
  true fixes); share of reconstructed points within 15 m of a road (OSM drive network); share within 30 m of the
  trip's official route shape (TDX).

Usage:
  python evaluate.py E1 E2 E3              # runs/<name>/best.pt
  python evaluate.py E1 --zero-shot 20     # also model.pt without fine-tuning, W_t / 20
  python evaluate.py D_E1 --data trips_dates.pkl --zero-shot 20
  python evaluate.py F150_E1_lr1e-3 --data trips_taipei.pkl --zero-shot 20   # Taipei network / route shapes
  python evaluate.py D_E1 --data trips_dates.pkl --mask random50   # paper's random 50% masking (k = "r50")
  python evaluate.py Dense_E1 --data trips_dense30.pkl --ks 2 4 8 16 --zero-shot 20 10   # sampling density
Outputs: runs/eval/ (HW1 split) or runs/eval_dates/ (random50: runs/eval_<name>_r50/, HW1's methods from
         eval_baselines.py --mask random50 for every table): test_errors.parquet (one row per method, k and masked
         fix), test_summary.csv
"""
import argparse
import json
import pickle
import sys

import geopandas as gpd
import numpy as np
import pandas as pd
import torch
from pyproj import Transformer
from shapely import STRtree, points, wkt

from common import (DATA, HW1_SCRIPTS, KS, NETWORK, RANDOM, RUNS, SHAPES, build_model, city_of, load_trained,
                    predict, visible)
from eval_baselines import out_dir

sys.path.insert(0, str(HW1_SCRIPTS))
import map_matching as mm  # noqa: E402
import route_shape_check as rsc  # noqa: E402
from repair_eval import REPORT  # noqa: E402

COLS = ["k", "method", "n", "MAE", "RMSE", "median", "P90", "along_MAE", "cross_MAE", "on_road_15m", "within_30m_route"]


def errors(model, name, trips, device, to_xy, ks=KS):
    rows = []
    for k in ks:
        for p, tr in zip(predict(model, trips, k, device), trips):
            drop = np.flatnonzero(~visible(tr, k))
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


def load_shapes(city):
    """TDX route shapes {(route_uid, direction): line in EPSG:3826} (route_shape_check.load_shapes, any city);
    empty if the file is missing, so within_30m_route is left out."""
    if city == "kaohsiung":
        return rsc.load_shapes()
    if not SHAPES[city].exists():
        print(f"no route shapes for {city} ({SHAPES[city].name}); within_30m_route left out")
        return {}
    d = pd.DataFrame(json.loads(SHAPES[city].read_text(encoding="utf-8")))
    g = gpd.GeoSeries([wkt.loads(s) for s in d.Geometry], crs="EPSG:4326").to_crs(mm.METRIC_CRS)
    return {(u, int(k)): geom for u, k, geom in zip(d.RouteUID, d.Direction, g)}


def summarise(errs):
    return errs.groupby(["k", "method"]).agg(
        n=("err_m", "size"), MAE=("err_m", "mean"), RMSE=("err_m", lambda e: float(np.sqrt(np.mean(e ** 2)))),
        median=("err_m", "median"), P90=("err_m", lambda e: e.quantile(.9)), along_MAE=("along_m", "mean"),
        cross_MAE=("cross_m", "mean"), on_road_15m=("road_dist_m", lambda d: (d <= 15).mean()),
        within_30m_route=("d_route", lambda d: (d.dropna() <= 30).mean())).round(3).reset_index()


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
    ap.add_argument("--zero-shot", type=float, nargs="+", default=[],
                    help="also evaluate model.pt (no fine-tuning) with W_t / each of these")
    ap.add_argument("--ks", type=int, nargs="+", default=list(KS), help="regular masking: keep 1 of every k fixes")
    ap.add_argument("--data", default="trips_hw1.pkl", help="trip table under data/processed/")
    ap.add_argument("--mask", choices=["regular", "random50"], default="regular")
    args = ap.parse_args()
    hw1 = args.data == "trips_hw1.pkl" and args.mask == "regular"
    ks = tuple(args.ks) if args.mask == "regular" else (RANDOM,)
    out = RUNS / "eval" if hw1 else out_dir(args.data, args.mask)
    trips = [t for t in pickle.load(open(DATA / args.data, "rb")) if t["split"] == "test"]
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    to_xy = Transformer.from_crs("EPSG:4326", mm.METRIC_CRS, always_xy=True)

    models = [(f"unitraj_{r}", load_trained(RUNS / r / "best.pt")) for r in args.runs]
    models = [(f"unitraj_zeroshot_dt/{s:g}", build_model("pretrained", s)) for s in args.zero_shot] + models
    rows = []
    for name, model in models:
        rows += errors(model.to(device), name, trips, device, to_xy, ks)
    errs = pd.DataFrame(rows, columns=["trip_id", "k", "method", "idx", "err_m", "along_m", "cross_m", "x", "y"])
    if not hw1:  # HW1's methods on these trips, from eval_baselines.py
        errs = pd.concat([pd.read_parquet(out / "baseline_errors.parquet"), errs], ignore_index=True)

    city = city_of(args.data)
    net = mm.RoadNetwork(NETWORK[city])
    _, errs["road_dist_m"] = STRtree(net.geom).query_nearest(points(errs.x, errs.y), return_distance=True,
                                                             all_matches=False)
    key = {t["trip_id"]: (t["route_uid"], t["direction"]) for t in trips}
    shapes = load_shapes(city)
    has = errs.trip_id.map(key).map(lambda k: k in shapes).to_numpy()  # routes without a TDX shape: NaN
    errs["d_route"] = np.nan
    errs.loc[has, "d_route"] = rsc.dist_to_shape(errs.x[has].to_numpy(), errs.y[has].to_numpy(),
                                                 errs.trip_id[has].map(key).to_numpy(), shapes)
    out.mkdir(parents=True, exist_ok=True)
    errs.to_parquet(out / "test_errors.parquet", index=False)

    ours = summarise(errs)
    if hw1:
        ref = hw1_summary()
        n_hw1 = ref[ref.method == "hmm"].set_index("k").n
        assert all(ours[ours.k == k].n.eq(n_hw1[k]).all() for k in ks), "masked fixes differ from HW1's"
        ours = pd.concat([ref, ours])
    else:
        assert ours.groupby("k").n.nunique().eq(1).all(), "methods were scored on different masked fixes"
    table = ours[COLS].sort_values(["k", "MAE"]).reset_index(drop=True)
    if not hw1:
        print(f"{(~has).mean():.1%} of rows have no TDX route shape (left out of within_30m_route)")
    table.to_csv(out / "test_summary.csv", index=False)
    print(table.to_string(index=False))


if __name__ == "__main__":
    main()
