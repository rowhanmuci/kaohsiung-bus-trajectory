"""Sampling-density experiment (agreed with the user, 2026-12-16): the same trips at two sampling densities.

The new Kaohsiung data were polled every 20 s; the source updates about every 30 s, so a bus has a fix every
~30 s ("native"). The date split (prepare_dates.py) thins it to October's 60 s (clean_new_data.py --poll 60), and
99% of those 60 s fixes are also native fixes. Here every 60 s tuning / test trip is paired with the native fixes
of the same bus over the same time span, so the two versions differ only in sampling density.

  train  as trips_dates.pkl: October (60 s, HW1's criteria) + 11-30 native (~30 s)
  tune   the 11-30 tuning trips of trips_dates.pkl at both densities (only those that pair)
  test   the 12-01 test trips of trips_dates.pkl at both densities (only those that pair), in two files so that
         evaluate.py / eval_baselines.py run on each unchanged: trips_dense60.pkl and trips_dense30.pkl

A pair needs exactly one native cleaned trip of the same bus within the 60 s trip's first / last fix, with at most
MAX_TRIP fixes (the model's length). Native versions get trip_id = 60 s trip_id + 1,000,000 (3,000,000 + the cleaned
trip id); `pair` holds the 60 s trip_id in both versions. Every trip carries `dt_nominal` (30 or 60 s), which
train.py --gap-mask uses to draw masks by gap length in minutes.

Output: data/processed/trips_dense.pkl (train + tune), trips_dense60.pkl, trips_dense30.pkl (test only)
Run: python prepare_dense.py   (after prepare_dates.py)
"""
import pickle

import pandas as pd

from common import DATA, MAX_TRIP, PROJECT
from prepare_trips import to_dict

NEW = PROJECT / "data" / "processed"
P60_OFFSET, NATIVE_OFFSET = 2_000_000, 3_000_000


def pair(trips60, p60, nat):
    """(60 s trip, native trip) pairs; prints why the others are left out."""
    raw = {t["trip_id"] - P60_OFFSET for t in trips60}
    span = p60[p60.trip_id.isin(raw)].groupby("trip_id").agg(
        plate=("plate", "first"), t0=("gps_time", "min"), t1=("gps_time", "max"))
    by_plate = {p: g for p, g in nat[nat.plate.isin(span.plate)].groupby("plate")}
    out, skip = [], {"no native fixes": 0, "two native trips": 0, f"> {MAX_TRIP} native fixes": 0}
    for t in trips60:
        r = span.loc[t["trip_id"] - P60_OFFSET]
        g = by_plate.get(r.plate, nat.iloc[:0])
        g = g[(g.gps_time >= r.t0) & (g.gps_time <= r.t1)].sort_values("gps_time").reset_index(drop=True)
        if g.empty:
            skip["no native fixes"] += 1
        elif g.trip_id.nunique() > 1:
            skip["two native trips"] += 1
        elif len(g) > MAX_TRIP:
            skip[f"> {MAX_TRIP} native fixes"] += 1
        else:
            n = to_dict(g, t["trip_id"] + NATIVE_OFFSET - P60_OFFSET, 0, t["split"], True)
            out.append(({**t, "pair": t["trip_id"], "dt_nominal": 60},
                        {**n, "source": "native", "pair": t["trip_id"], "dt_nominal": 30}))
    print(f"  {len(out)} of {len(trips60)} paired; left out: {skip}")
    return out


def main():
    trips = pickle.load(open(DATA / "trips_dates.pkl", "rb"))
    p60 = pd.read_parquet(NEW / "gps60" / "gps_clean.parquet")
    nat = pd.read_parquet(NEW / "gps" / "gps_clean.parquet")

    train = [{**t, "dt_nominal": 30 if t["source"] == "nov30" else 60} for t in trips if t["split"] == "train"]
    print("tune (11-30):")
    tune = pair([t for t in trips if t["split"] == "tune"], p60, nat)
    print("test (12-01):")
    test = pair([t for t in trips if t["split"] == "test"], p60, nat)

    files = {"trips_dense.pkl": train + [x for p in tune for x in p],
             "trips_dense60.pkl": [p[0] for p in test], "trips_dense30.pkl": [p[1] for p in test]}
    for name, rows in files.items():
        with open(DATA / name, "wb") as fh:
            pickle.dump(rows, fh)
        d = pd.DataFrame([(t["split"], t["dt_nominal"], len(t["t"])) for t in rows], columns=["split", "dt", "n"])
        print(f"-> {name}\n" + d.groupby(["split", "dt"]).n.agg(["size", "sum", "median", "max"]).to_string())


if __name__ == "__main__":
    main()
