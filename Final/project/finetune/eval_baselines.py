"""Run HW1's repair methods (linear, spline, Kalman, HMM) on the test trips of a trip table other than HW1's own.

HW1's code (repair_eval.reconstruct, same masking: keep every k-th fix plus the last) with HW1's tuned parameters
(HW1/report/repair_params.json: sigma_z, beta for the HMM, sigma_a for the Kalman smoother), so the methods are
exactly those of the HW1 report, only applied to new trips. For trips_hw1.pkl the HW1 report already has these numbers.

Taipei (trips_taipei*.pkl): HMM on the Taipei OSM drive network (common.NETWORK), still with HW1's Kaohsiung
parameters, so neither the baselines nor the models are tuned on Taipei.

--mask random50: the paper's random masking of 50% of the fixes instead (common.visible, k = "r50"); HW1's
reconstruct is unchanged, it is only handed that keep mask.

Usage:  python eval_baselines.py --data trips_dates.pkl [--mask random50]
        python eval_baselines.py --data trips_dense30.pkl --ks 2 4 8 16
Output: runs/eval_<name>[_r50]/baseline_errors.parquet (one row per method, k and masked fix; same columns as
        evaluate.py)
"""
import argparse
import json
import pickle
import sys
from multiprocessing import Pool

import pandas as pd

import numpy as np

from common import DATA, HW1_SCRIPTS, KS, NETWORK, RANDOM, RUNS, city_of, visible

sys.path.insert(0, str(HW1_SCRIPTS))
import map_matching as mm  # noqa: E402
import repair_eval  # noqa: E402

METHODS = ("linear", "spline", "kalman", "hmm")
HW1_KEEP = repair_eval.keep_mask


def as_frame(tr):
    """A trip dict as the DataFrame repair_eval.reconstruct expects (trip_id, gps_time, x, y)."""
    return pd.DataFrame({"trip_id": tr["trip_id"], "gps_time": pd.Timestamp(0) + pd.to_timedelta(tr["t"], unit="s"),
                         "x": tr["xy"][:, 0], "y": tr["xy"][:, 1]})


def out_dir(data, mask="regular"):
    return RUNS / ("eval_" + data.removesuffix(".pkl").removeprefix("trips_") + ("_r50" if mask == "random50" else ""))


def init_worker(graphml):
    repair_eval._net = mm.RoadNetwork(graphml)


def run_trip(job):
    """repair_eval.run_trip, with the random keep mask of this trip when k == RANDOM (one trip per call per worker)."""
    trip, k = job[0], job[1]
    if k == RANDOM:
        keep = visible({"t": np.arange(len(trip)), "trip_id": int(trip.trip_id.iloc[0])}, k)
        repair_eval.keep_mask = lambda n, _k: keep
    else:
        repair_eval.keep_mask = HW1_KEEP
    return repair_eval.run_trip(job)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="trip table under data/processed/, e.g. trips_dates.pkl")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--mask", choices=["regular", "random50"], default="regular")
    ap.add_argument("--ks", type=int, nargs="+", default=list(KS), help="regular masking: keep 1 of every k fixes")
    args = ap.parse_args()
    prm = json.loads((repair_eval.REPORT / "repair_params.json").read_text(encoding="utf-8"))
    test = [as_frame(t) for t in pickle.load(open(DATA / args.data, "rb")) if t["split"] == "test"]
    city = city_of(args.data)
    print(f"{len(test)} test trips ({city}); sigma_z {prm['sigma_z_m']} m, beta {prm['beta_m']} m, "
          f"sigma_a {prm['sigma_a_ms2']} m/s2 (HW1)", flush=True)
    ks = tuple(args.ks) if args.mask == "regular" else (RANDOM,)
    jobs = [(t, k, prm["beta_m"], prm["sigma_z_m"], prm["sigma_a_ms2"], METHODS) for t in test for k in ks]
    rows, failed = [], []
    with Pool(processes=args.workers, initializer=init_worker, initargs=(NETWORK[city],)) as pool:
        for i, r in enumerate(pool.imap_unordered(run_trip, jobs, chunksize=2), 1):
            (failed if r and r[0][0] == "error" else rows).extend(r)
            if i % 300 == 0:
                print(f"  {i}/{len(jobs)} trip-runs", flush=True)
    errs = pd.DataFrame(rows, columns=["trip_id", "k", "method", "idx", "err_m", "along_m", "cross_m", "x", "y"])
    out = out_dir(args.data, args.mask)
    out.mkdir(parents=True, exist_ok=True)
    errs.to_parquet(out / "baseline_errors.parquet", index=False)
    print(errs.groupby(["k", "method"]).err_m.agg(["size", "mean"]).round(1).to_string())
    if failed:
        print(f"{len(failed)} trip-runs failed, e.g. {failed[:2]}")
    print(f"-> {out / 'baseline_errors.parquet'}")


if __name__ == "__main__":
    main()
