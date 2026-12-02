"""Build the trip table for fine-tuning from HW1's cleaned bus GPS (HW1/data/processed/gps/gps_clean.parquet).

Split: HW1's evaluation trips are kept apart with HW1's own selection (repair_eval.select_trips, same seed):
56 tuning trips (model selection / early stopping) and 224 test trips (reported numbers, same masked fixes as
HW1, so the results line up with HMM / linear / spline / Kalman). Every other cleaned trip is a training trip.
Caveat: training trips come from the same four days as the test trips (other buses, same days).

Each trip carries `eligible`: HW1's evaluation criteria (fully inside the study area, >= 30 fixes, no internal gap
> 90 s, city route). train.py trains on the eligible training trips by default (the user's choice, 2026-12-02).

Training trips longer than MAX_TRIP fixes are cut into near-equal chunks; each chunk starts its own clock.

Output: data/processed/trips_hw1.pkl, a list of dicts with
  trip_id, part, split (train / tune / test), day, route_uid, direction,
  t (s since the first fix), ll (lon, lat) [n, 2], xy (EPSG:3826, m) [n, 2]
"""
import pickle
import sys

import numpy as np
import pandas as pd

from common import DATA, HW1_SCRIPTS, MAX_TRIP

sys.path.insert(0, str(HW1_SCRIPTS))
import repair_eval  # noqa: E402  (HW1's evaluation: trip selection and keep_mask)


def eligible_trips(f):
    """Trip ids meeting HW1's evaluation criteria (the filter inside repair_eval.select_trips)."""
    w, s, e, n = repair_eval.STUDY_BBOX
    g = f.groupby("trip_id")
    ok = pd.DataFrame({
        "inside": g.apply(lambda d: (d.lon.between(w, e) & d.lat.between(s, n)).all(), include_groups=False),
        "n": g.size(), "max_gap": g.dt_s.max(), "express": g.express.first()})
    return set(ok.index[ok.inside & (ok.n >= repair_eval.MIN_FIXES) & (ok.max_gap <= 90) & ~ok.express])


def to_dict(g, trip_id, part, split, eligible):
    t = (g.gps_time - g.gps_time.iloc[0]).dt.total_seconds().to_numpy()
    return {"trip_id": int(trip_id), "part": part, "split": split, "eligible": eligible,
            "day": str(g.gps_time.iloc[0].date()),
            "route_uid": g.route_uid.iloc[0], "direction": int(g.direction.iloc[0]), "t": t,
            "ll": g[["lon", "lat"]].to_numpy(), "xy": g[["x", "y"]].to_numpy()}


def main():
    f = pd.read_parquet(repair_eval.GPS)
    tune_ids, test_ids, n_eligible = repair_eval.select_trips(f)
    split = {**{t: "tune" for t in tune_ids}, **{t: "test" for t in test_ids}}
    ok = eligible_trips(f)
    assert len(ok) == n_eligible, "eligibility differs from HW1's select_trips"
    trips = []
    for tid, g in f.sort_values(["trip_id", "gps_time"]).groupby("trip_id", sort=False):
        s = split.get(tid, "train")
        g = g.reset_index(drop=True)
        if s == "train" and len(g) > MAX_TRIP:
            for part, idx in enumerate(np.array_split(np.arange(len(g)), int(np.ceil(len(g) / MAX_TRIP)))):
                trips.append(to_dict(g.iloc[idx].reset_index(drop=True), tid, part, s, tid in ok))
        else:
            trips.append(to_dict(g, tid, 0, s, tid in ok))
    DATA.mkdir(parents=True, exist_ok=True)
    out = DATA / "trips_hw1.pkl"
    with open(out, "wb") as fh:
        pickle.dump(trips, fh)
    d = pd.DataFrame([(t["split"], t["eligible"], len(t["t"])) for t in trips], columns=["split", "eligible", "n"])
    print(f"eligible trips {n_eligible:,} (HW1's criteria); written {out}")
    print(d.groupby(["split", "eligible"]).n.agg(["size", "sum", "median", "max"]).to_string())
    assert max(len(t["t"]) for t in trips if t["split"] != "train") <= MAX_TRIP, "an evaluation trip is too long"


if __name__ == "__main__":
    main()
