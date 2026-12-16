"""Flatten and clean the final-project bus GPS (20 s polling, 2026-11-30 and 12-01) with HW1's own code.

The rules are exactly HW1's (HW1/scripts/gps_flatten.py and gps_clean.py: de-duplication, invalid coordinates,
trip split at gaps > 300 s or route / direction changes, speed spikes, layovers, short / parked trips); only the
input and output folders differ, so the October data in HW1/ is left untouched.

--poll 60 emulates HW1's 60 s crawler on the same snapshots: from the flattened reports it keeps only the polls at
least 55 s after the previously kept one (every third 20 s poll), then runs HW1's cleaning on those alone. This gives
the 12-01 test day (and the 11-30 tuning trips) the same sampling as October; Kaohsiung's batches are 30 s apart,
so a 60 s poller sees every second batch, as HW1 did.

--city taipei (2026-12-04, 15 s polling; Taipei's batches are <= 15 s apart, most buses report every 20 s): only
the 60 s emulation. The snapshots a 60 s poller would have taken (each >= 55 s after the previously kept one, i.e.
every fourth) are hard-linked into data/processed/taipei/raw60/ and flattened from there, so the 15 s reports are
never loaded. HW1's cleaning rules with two city settings, agreed with the user (2026-12-10):
  - invalid-coordinate box: TAIPEI_BOX (Taipei and New Taipei) instead of HW1's Kaohsiung box
  - no freeway express routes: HW1's regex matches only 內科快線1 / 2 in Taipei, which run on city roads, so the
    city speed limit (100 km/h) applies to every route
FREQUENT_SPIKES stays 5 although Taipei has one day (HW1: 4 days), so fewer buses can reach it.

Input:  data/raw/bus_gps_<city>/<YYYYMMDD>/<HHMMSS>.json.gz
Output: data/processed/gps/   gps_reports_raw.parquet, gps_polls.csv, gps_clean.parquet, gps_trips.csv (all polls)
        data/report/clean_summary.csv
        data/processed/gps60/ the same files for the emulated 60 s polling, summary in gps60/report/ (--poll 60)
        data/processed/taipei/gps60/ the same for Taipei (--city taipei)

Run: python clean_new_data.py            # all polls (run first: it writes the flattened reports)
     python clean_new_data.py --poll 60  # 60 s emulation from those reports
     python clean_new_data.py --city taipei
"""
import argparse
import os
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "HW1" / "scripts"))
import gps_clean  # noqa: E402
import gps_flatten  # noqa: E402

DATA = HERE / "data"
START, END = "2026-11-30 06:00", "2026-12-01 21:00"
TAIPEI_START, TAIPEI_END = "2026-12-04 06:00", "2026-12-04 21:00"
TAIPEI_BOX = (121.28, 24.67, 122.01, 25.30)  # w, s, e, n: Taipei and New Taipei
MIN_POLL_GAP_S = 55  # a 60 s poller, allowing the crawler's second-level jitter


def every_60s(polls):
    """Poll times a 60 s crawler would have made: each at least MIN_POLL_GAP_S after the previously kept one."""
    kept, last = [], None
    for t in sorted(polls):
        if last is None or (t - last).total_seconds() >= MIN_POLL_GAP_S:
            kept.append(t)
            last = t
    return kept


def taipei():
    """60 s emulation of the 12-04 Taipei snapshots, then HW1's flattening and cleaning (city settings above)."""
    base = DATA / "processed" / "taipei"
    raw60, out = base / "raw60", base / "gps60"
    files = {pd.Timestamp(f"{f.parent.name} {f.name[:6]}"): f
             for f in sorted((DATA / "raw" / "bus_gps_taipei").glob("*/*.json.gz"))}
    keep = every_60s(files)
    for t in keep:
        dst = raw60 / files[t].parent.name / files[t].name
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not dst.exists():
            os.link(files[t], dst)
    print(f"60 s emulation: kept {len(keep):,} of {len(files):,} snapshots", flush=True)
    gps_flatten.RAW, gps_flatten.OUT = raw60, out
    sys.argv = [sys.argv[0], "--start", TAIPEI_START, "--end", TAIPEI_END]
    gps_flatten.main()
    gps_clean.KAOHSIUNG = TAIPEI_BOX
    gps_clean.EXPRESS = r"(?!)"  # matches nothing: every Taipei route is a city route
    gps_clean.GPS = gps_clean.HW1 = out
    gps_clean.main()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--poll", type=int, choices=[20, 60], default=20, help="20: all polls; 60: emulate 60 s polling")
    ap.add_argument("--city", choices=["kaohsiung", "taipei"], default="kaohsiung",
                    help="taipei: 60 s emulation of 12-04 only (--poll is ignored)")
    args = ap.parse_args()
    if args.city == "taipei":
        return taipei()
    src = DATA / "processed" / "gps"
    if args.poll == 20:
        gps_flatten.RAW = DATA / "raw" / "bus_gps_kaohsiung"
        gps_flatten.OUT = src
        sys.argv = [sys.argv[0], "--start", START, "--end", END]
        gps_flatten.main()
        out = src
    else:
        out = DATA / "processed" / "gps60"
        out.mkdir(parents=True, exist_ok=True)
        raw = pd.read_parquet(src / "gps_reports_raw.parquet")
        polls = pd.read_csv(src / "gps_polls.csv", parse_dates=["poll_time"])
        keep = set(every_60s(polls.poll_time))
        polls[polls.poll_time.isin(keep)].to_csv(out / "gps_polls.csv", index=False)
        raw[raw.poll_time.isin(keep)].to_parquet(out / "gps_reports_raw.parquet", index=False)
        print(f"60 s emulation: kept {len(keep):,} of {len(polls):,} polls", flush=True)
    gps_clean.GPS = out
    gps_clean.HW1 = DATA if args.poll == 20 else out  # gps_clean writes its step summary to HW1 / "report"
    gps_clean.main()


if __name__ == "__main__":
    main()
