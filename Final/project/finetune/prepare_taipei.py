"""Taipei trip table for the cross-city experiments (2026-12-04, 60 s emulation; clean_new_data.py --city taipei).

Eligible trips follow HW1's evaluation criteria with a Taipei study box: fully inside STUDY_BOX, >= 30 fixes, no gap
> 90 s (every Taipei route counts as a city route). There is one day only, so the split is by route instead of by
date: routes are grouped into families by the leading number of their name (208 / 208區 / 208直 -> 208; names
without a number, e.g. 忠孝幹線, are their own family), and whole families go to one side, so no route or variant of
it is in two splits. Families are shuffled and assigned until test holds TEST_SHARE and tune TUNE_SHARE of the
eligible trips; train holds the rest.

  test   N_TEST trips drawn from the test families (<= MAX_TRIP fixes)
  tune   N_TUNE trips drawn from the tune families
  train  every eligible trip of the train families, cut into chunks of <= MAX_TRIP fixes

Output: data/processed/trips_taipei.pkl (same dict layout as trips_dates.pkl, source "taipei", ids + 3,000,000)
Run: python prepare_taipei.py
"""
import pickle
import re

import numpy as np
import pandas as pd

from common import DATA, MAX_TRIP
from prepare_dates import draw, trips_of, OFFSET

N_TUNE, N_TEST, SEED = 100, 500, 7
TEST_SHARE, TUNE_SHARE = 0.2, 0.1
STUDY_BOX = (121.40, 24.94, 121.67, 25.19)  # w, s, e, n: 99.9% of the cleaned fixes
GPS = DATA / "taipei" / "gps60" / "gps_clean.parquet"
OFFSET["taipei"] = 3_000_000


def family(name):
    m = re.match(r"^(\D*\d+)", name or "")
    return m.group(1) if m else name


def main():
    rng = np.random.default_rng(SEED)
    f = pd.read_parquet(GPS)
    w, s, e, n = STUDY_BOX
    g = f.groupby("trip_id")
    ok = pd.DataFrame({"inside": g.apply(lambda d: (d.lon.between(w, e) & d.lat.between(s, n)).all(),
                                         include_groups=False),
                       "n": g.size(), "max_gap": g.dt_s.max().fillna(0), "route": g.route_name.first()})
    ok = ok[ok.inside & (ok.n >= 30) & (ok.max_gap <= 90)].assign(family=lambda d: d.route.map(family))
    size = ok.groupby("family").size()
    order = rng.permutation(np.sort(size.index.to_numpy()))
    share = size[order].cumsum() / len(ok)
    side = pd.Series(np.where(share <= TEST_SHARE, "test", np.where(share <= TEST_SHARE + TUNE_SHARE, "tune", "train")),
                     index=order)
    ok["side"] = ok.family.map(side)
    print(f"{len(ok):,} eligible trips, {ok.route.nunique()} routes in {len(size)} families")
    print(ok.groupby("side").agg(trips=("n", "size"), routes=("route", "nunique"), families=("family", "nunique"))
          .to_string())

    print("test:"); test_ids = draw(f, ok.index[ok.side == "test"], N_TEST, rng)
    print("tune:"); tune_ids = draw(f, ok.index[ok.side == "tune"], N_TUNE, rng)
    train_ids = ok.index[ok.side == "train"]
    trips = (trips_of(f, train_ids, "taipei", "train", True) + trips_of(f, tune_ids, "taipei", "tune", False)
             + trips_of(f, test_ids, "taipei", "test", False))
    out = DATA / "trips_taipei.pkl"
    with open(out, "wb") as fh:
        pickle.dump(trips, fh)
    d = pd.DataFrame([(t["split"], len(t["t"])) for t in trips], columns=["split", "n"])
    print(d.groupby("split").n.agg(["size", "sum", "median", "max"]).to_string())
    print(f"-> {out}")


if __name__ == "__main__":
    main()
