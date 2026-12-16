"""Inference time of UniTraj vs HW1's methods on the same test trips (run on an otherwise idle machine).

Every method reconstructs the masked fixes of the same trips at k = 2, 4, 8 (one "trip-run" = one trip at one k):
  UniTraj  GPU, batches of 256 trips (as evaluate.py) and one trip at a time; CPU, batches of 256, 1 and 8 threads.
           Model loading is excluded; one warm-up pass first; best of 3 repeats.
  HMM      HW1's repair_eval.reconstruct (candidate roads, Viterbi, route interpolation), one process, on the first
           N_HMM trips; road-network loading (once per process) is reported separately.
  linear, cubic spline, Kalman: the same, one process.
Times include building the inputs (make_batch / the DataFrame HW1's code expects), not the error computation.

Usage:  python time_inference.py [--data trips_dense60.pkl] [--run F150_E1_lr1e-3]
Output: runs/eval_<data>/inference_time.csv
"""
import argparse
import pickle
import platform
import subprocess
import sys
import time

import numpy as np
import pandas as pd
import torch

from common import DATA, HW1_SCRIPTS, KS, NETWORK, RUNS, city_of, load_trained, predict
from eval_baselines import as_frame, out_dir

sys.path.insert(0, str(HW1_SCRIPTS))
import map_matching as mm  # noqa: E402
import repair_eval  # noqa: E402

N_HMM = 100


def best_of(fn, repeats=3):
    out = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        fn()
        out.append(time.perf_counter() - t0)
    return min(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="trips_dense60.pkl")
    ap.add_argument("--run", default="F150_E1_lr1e-3")
    args = ap.parse_args()
    trips = [t for t in pickle.load(open(DATA / args.data, "rb")) if t["split"] == "test"]
    rows = []

    def add(method, device, n_trips, seconds):
        runs = n_trips * len(KS)
        rows.append({"method": method, "device": device, "trips": n_trips, "trip_runs": runs,
                     "seconds": round(seconds, 3), "ms_per_trip_run": round(seconds / runs * 1000, 2)})
        print(rows[-1], flush=True)

    model = load_trained(RUNS / args.run / "best.pt")
    gpu = torch.device("cuda")
    model.to(gpu)

    def run_model(device, batch, tr=trips):
        for k in KS:
            predict(model, tr, k, device, batch=batch)
        if device.type == "cuda":
            torch.cuda.synchronize()

    run_model(gpu, 256)  # warm-up
    add("UniTraj", "GPU, batch 256", len(trips), best_of(lambda: run_model(gpu, 256)))
    add("UniTraj", "GPU, batch 1", 100, best_of(lambda: run_model(gpu, 1, trips[:100])))
    cpu = torch.device("cpu")
    model.to(cpu)
    for threads in (1, 8):
        torch.set_num_threads(threads)
        run_model(cpu, 256, trips[:64])  # warm-up
        add("UniTraj", f"CPU {threads} thread{'s' * (threads > 1)}, batch 256", len(trips),
            best_of(lambda: run_model(cpu, 256), 1 if threads == 1 else 3))

    t0 = time.perf_counter()
    repair_eval._net = mm.RoadNetwork(NETWORK[city_of(args.data)])
    rows.append({"method": "HMM road network load", "device": "CPU 1 process", "trips": 0, "trip_runs": 0,
                 "seconds": round(time.perf_counter() - t0, 3), "ms_per_trip_run": np.nan})
    print(rows[-1], flush=True)
    frames = [as_frame(t) for t in trips[:N_HMM]]
    for meth, name in (("hmm", "HMM"), ("kalman", "Kalman"), ("spline", "spline"), ("linear", "linear")):
        def go():
            for f in frames:
                for k in KS:
                    repair_eval.reconstruct(f, k, 50.0, 5.51, 0.1, (meth,))
        add(name, "CPU 1 process", len(frames), best_of(go, 1))

    gpu_name = torch.cuda.get_device_name(0)
    try:
        cpu_name = subprocess.run(["powershell", "-NoProfile", "-Command",
                                   "(Get-CimInstance Win32_Processor).Name"], capture_output=True, text=True,
                                  timeout=30).stdout.strip()
    except Exception:  # noqa: BLE001
        cpu_name = platform.processor()
    d = pd.DataFrame(rows).assign(gpu=gpu_name, cpu=cpu_name)
    out = out_dir(args.data) / "inference_time.csv"
    d.to_csv(out, index=False)
    print(d.to_string(index=False))
    print(f"-> {out}")


if __name__ == "__main__":
    main()
