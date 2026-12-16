"""How much does the answer (raw cleaned GPS) itself affect the 12/01 comparison?

For every masked answer point of the 12/01 test (500 trips, k = 2, 4, 8): its distance to the nearest drive road
(the HMM's network) and to the trip's official TDX route shape. Then MAE per method on all points and on the points
whose answer lies on the route / near a road. Read-only, prints only.

Run: python check_answer.py   (after evaluate.py --data trips_dates.pkl, which writes runs/eval_dates/test_errors.parquet)
"""
import pickle
import sys

import numpy as np
import pandas as pd
from shapely import STRtree, points

from common import DATA, HW1_SCRIPTS, NETWORK, RUNS

sys.path.insert(0, str(HW1_SCRIPTS))
import map_matching as mm  # noqa: E402
import route_shape_check as rsc  # noqa: E402

trips = {t["trip_id"]: t for t in pickle.load(open(DATA / "trips_dates.pkl", "rb")) if t["split"] == "test"}
errs = pd.read_parquet(RUNS / "eval_dates" / "test_errors.parquet",
                       columns=["trip_id", "k", "method", "idx", "err_m", "cross_m"])
FT = ["unitraj_F150_E1_lr1e-3", "unitraj_F150_E1_lr1e-3_s1", "unitraj_F150_E1_lr1e-3_s2"]
keep = {"hmm": "HMM", "linear": "Linear", "kalman": "Kalman", "unitraj_zeroshot_dt/20": "Zero-shot", **{m: "Fine-tune" for m in FT}}
errs = errs[errs.method.isin(keep)].copy()
errs["name"] = errs.method.map(keep)

ans = errs[["trip_id", "idx"]].drop_duplicates().reset_index(drop=True)
xy = np.array([trips[t]["xy"][i] for t, i in zip(ans.trip_id, ans.idx)])
net = mm.RoadNetwork(NETWORK["kaohsiung"])
_, ans["d_road"] = STRtree(net.geom).query_nearest(points(xy[:, 0], xy[:, 1]), return_distance=True, all_matches=False)
shapes = rsc.load_shapes()
key = ans.trip_id.map(lambda t: (trips[t]["route_uid"], trips[t]["direction"]))
has = key.map(lambda k: k in shapes).to_numpy()
ans["d_route"] = np.nan
ans.loc[has, "d_route"] = rsc.dist_to_shape(xy[has, 0], xy[has, 1], key[has].to_numpy(), shapes)

print(f"answer points {len(ans):,} (unique trip, idx); with route shape {has.mean():.1%}")
print("answer -> nearest drive road (m): median %.1f, P90 %.1f, >15 m %.1f%%, >30 m %.1f%%" % (
    ans.d_road.median(), ans.d_road.quantile(.9), 100 * (ans.d_road > 15).mean(), 100 * (ans.d_road > 30).mean()))
r = ans.d_route.dropna()
print("answer -> official route (m): median %.1f, P90 %.1f, >30 m %.1f%%" % (r.median(), r.quantile(.9), 100 * (r > 30).mean()))
trip_med = ans.groupby("trip_id").d_route.median()
print(f"trips whose answers are mostly off the route (median > 100 m): {(trip_med > 100).sum()} / {trip_med.notna().sum()}")

e = errs.merge(ans, on=["trip_id", "idx"])
subsets = {"all": e,
           "answer <=30 m of route": e[e.d_route <= 30],
           "answer <=15 m of road": e[e.d_road <= 15],
           "answer >30 m of route": e[e.d_route > 30]}
order = ["HMM", "Fine-tune", "Linear", "Kalman", "Zero-shot"]
for label, s in subsets.items():
    # Fine-tune: mean over seeds of each seed's MAE (as in the slides)
    m = s.groupby(["k", "name", "method"]).err_m.mean().groupby(["k", "name"]).mean().unstack("name")[order]
    n = s[s.method == "hmm"].groupby("k").size()
    m["FT-HMM"] = m["Fine-tune"] - m["HMM"]
    m["n_points"] = n
    print(f"\n== {label}")
    print(m.round(1).to_string())
hc = e[e.method == "hmm"]
print("\nHMM cross-track MAE (m), all vs answer <=15 m of road:",
      hc.groupby("k").cross_m.mean().round(1).to_dict(), hc[hc.d_road <= 15].groupby("k").cross_m.mean().round(1).to_dict())
