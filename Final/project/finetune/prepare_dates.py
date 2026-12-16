"""Date split for fine-tuning: train on earlier days, test on a later day (agreed with the user, 2026-12-03).

  train  October (HW1, 60 s polling): every trip meeting HW1's evaluation criteria, HW1's 280 tuning / test trips
         included; plus 11-30 at its native ~30 s sampling (20 s polling): the user's rules for the new data,
         >= 60 fixes and no gap > 50 s (no missing fix), inside the study area, city route
  tune   11-30 under 60 s polling (clean_new_data.py --poll 60), HW1's criteria; N_TUNE trips drawn at random.
         Native 11-30 trips of the same bus overlapping a tuning trip in time are removed from training (they are
         the same journey sampled more densely)
  test   12-01 under 60 s polling, HW1's criteria; N_TEST trips drawn at random. 12-01 is not used for training.

The tuning and test trips thus have October's sampling, so k = 2, 4, 8 keeps one fix per 2 / 4 / 8 minutes as in HW1.
Trips longer than MAX_TRIP fixes: training trips are cut into chunks; tuning / test trips are left out of the draw.

Output: data/processed/trips_dates.pkl (same dict layout as trips_hw1.pkl, plus `source`); trip ids are offset by
source (October as is, 11-30 native + 1,000,000, 60 s emulation + 2,000,000) so they stay unique.
Run: python prepare_dates.py   (after HW1's gps_clean and clean_new_data.py, both polls)
"""
import pickle
import sys

import numpy as np
import pandas as pd

from common import DATA, HW1_SCRIPTS, MAX_TRIP, PROJECT
from prepare_trips import to_dict

sys.path.insert(0, str(HW1_SCRIPTS))
import repair_eval  # noqa: E402

N_TUNE, N_TEST, SEED = 100, 500, 7
NEW = PROJECT / "data" / "processed"
OFFSET = {"oct": 0, "nov30": 1_000_000, "poll60": 2_000_000}


def eligible(f, min_fixes, max_gap):
    """Trip ids fully inside the study area, with >= min_fixes fixes, no gap > max_gap s, city route."""
    w, s, e, n = repair_eval.STUDY_BBOX
    g = f.groupby("trip_id")
    ok = pd.DataFrame({
        "inside": g.apply(lambda d: (d.lon.between(w, e) & d.lat.between(s, n)).all(), include_groups=False),
        "n": g.size(), "max_gap": g.dt_s.max(), "express": g.express.first()})
    return ok.index[ok.inside & (ok.n >= min_fixes) & (ok.max_gap.fillna(0) <= max_gap) & ~ok.express]


def trips_of(f, ids, source, split, chunk):
    out = []
    for tid, g in f[f.trip_id.isin(ids)].sort_values(["trip_id", "gps_time"]).groupby("trip_id", sort=False):
        g = g.reset_index(drop=True)
        parts = np.array_split(np.arange(len(g)), int(np.ceil(len(g) / MAX_TRIP))) if chunk else [np.arange(len(g))]
        for part, idx in enumerate(parts):
            d = to_dict(g.iloc[idx].reset_index(drop=True), tid + OFFSET[source], part, split, True)
            d["source"] = source
            out.append(d)
    return out


def draw(f, ids, n, rng):
    """n random trip ids among ids that fit in the model (<= MAX_TRIP fixes)."""
    size = f[f.trip_id.isin(ids)].groupby("trip_id").size()
    fit = np.sort(size.index[size <= MAX_TRIP].to_numpy())
    print(f"  {len(ids):,} eligible, {len(ids) - len(fit)} longer than {MAX_TRIP} fixes left out, drawing {n}")
    return set(rng.choice(fit, n, replace=False).tolist())


def main():
    rng = np.random.default_rng(SEED)
    oct_ = pd.read_parquet(repair_eval.GPS)
    nat = pd.read_parquet(NEW / "gps" / "gps_clean.parquet")
    p60 = pd.read_parquet(NEW / "gps60" / "gps_clean.parquet")
    day = lambda f: f.groupby("trip_id").gps_time.first().dt.strftime("%Y-%m-%d")  # noqa: E731
    nat_day, p60_day = day(nat), day(p60)

    print("tune: 11-30, 60 s polling, HW1's criteria")
    ok60 = eligible(p60, repair_eval.MIN_FIXES, 90)
    tune_ids = draw(p60, [t for t in ok60 if p60_day[t] == "2026-11-30"], N_TUNE, rng)
    print("test: 12-01, 60 s polling, HW1's criteria")
    test_ids = draw(p60, [t for t in ok60 if p60_day[t] == "2026-12-01"], N_TEST, rng)

    # native 11-30 training trips, minus those overlapping a tuning trip (same bus, overlapping time)
    okn = [t for t in eligible(nat, 60, 50) if nat_day[t] == "2026-11-30"]
    span = lambda f, ids: f[f.trip_id.isin(ids)].groupby("trip_id").agg(  # noqa: E731
        plate=("plate", "first"), t0=("gps_time", "min"), t1=("gps_time", "max"))
    tn, tt = span(nat, okn), span(p60, tune_ids)
    m = tn.reset_index().merge(tt, on="plate", suffixes=("", "_tune"))
    clash = set(m.trip_id[(m.t0 < m.t1_tune) & (m.t1 > m.t0_tune)])
    nov_ids = [t for t in okn if t not in clash]
    print(f"train 11-30 native (>= 60 fixes, no gap > 50 s): {len(okn):,} eligible, {len(clash)} overlap a tuning "
          f"trip and are removed, {len(nov_ids):,} kept")
    oct_ids = eligible(oct_, repair_eval.MIN_FIXES, 90)
    print(f"train October (HW1's criteria): {len(oct_ids):,}")

    trips = (trips_of(oct_, oct_ids, "oct", "train", True) + trips_of(nat, nov_ids, "nov30", "train", True)
             + trips_of(p60, tune_ids, "poll60", "tune", False) + trips_of(p60, test_ids, "poll60", "test", False))
    out = DATA / "trips_dates.pkl"
    with open(out, "wb") as fh:
        pickle.dump(trips, fh)
    d = pd.DataFrame([(t["split"], t["source"], t["day"], len(t["t"])) for t in trips],
                     columns=["split", "source", "day", "n"])
    print(d.groupby(["split", "source"]).n.agg(["size", "sum", "median", "max"]).to_string())
    print(f"-> {out}")


if __name__ == "__main__":
    main()
