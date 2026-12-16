"""Collect city-bus positions (TDX A1) for the final project: Kaohsiung every 20 s, Taipei every 15 s.

Why 20 s: Kaohsiung's source publishes a new batch every 30 s (SrcUpdateTime advances by 30 s; one value per
response) and each bus reports about every 20 s, so a fresh fix per bus arrives every 20-40 s (median 30 s).
Polling faster than the 30 s batch cycle misses no batch; 20 s is 3 calls/min, under the basic member's
5 calls/min per key. HW1 polled every 60 s and kept only every second batch.

Taipei (cross-city test, 2026-12-04): a probe on 12-03 (12 polls, 15 s apart) found a new SrcUpdateTime at every
poll (batch cycle <= 15 s) and per-bus fixes mostly every 20 s, some faster; 15 s polling (4 calls/min) keeps
nearly every fix and stays under the limit (tdx.py also enforces >= 12.5 s between calls).

Reuses HW1's TDX client (credentials from the project .env, never printed) and its snapshot / logging helpers.
Each response is saved untouched, as in HW1 (<city> = kaohsiung, taipei):
  Final/project/data/raw/bus_gps_<city>/<YYYYMMDD>/<HHMMSS>.json.gz
  Final/project/data/raw/bus_gps_<city>/logs/crawl_<YYYYMMDD>.log   (one line per poll, with the batch time)

Usage:
  python crawl_bus_gps.py --minutes 2                     # quick test
  python crawl_bus_gps.py --from 06:00 --until 21:00      # daily window (Task Scheduler)
  python crawl_bus_gps.py --city Taipei --interval 15 --from 06:00 --until 21:00
"""
import argparse
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "HW1" / "scripts"))
from crawl_tdx_live import DATASETS, Logger, n_records, save_snapshot, window  # noqa: E402
from keepawake import keep_awake  # noqa: E402
from tdx import TDX  # noqa: E402

ENDPOINT = DATASETS["bus_gps"].rsplit("/", 1)[0] + "/{city}"  # /v2/Bus/RealTimeByFrequency/City/{city}
RAW = HERE / "data" / "raw"


def batch_time(payload):
    """The response's SrcUpdateTime (one value per batch); None if missing."""
    times = {r.get("SrcUpdateTime") for r in payload if isinstance(r, dict)}
    times.discard(None)
    return max(times) if times else None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--minutes", type=float, help="run for this many minutes")
    parser.add_argument("--stop-at", help='stop at this local time, e.g. "2026-12-06 21:00"')
    parser.add_argument("--from", dest="from_", help="HH:MM: if started earlier, wait until then (today)")
    parser.add_argument("--until", help='HH:MM: stop at this time today ("24:00" = midnight)')
    parser.add_argument("--city", default="Kaohsiung", help="TDX city name, e.g. Kaohsiung, Taipei")
    parser.add_argument("--interval", type=float, default=20, help="seconds between polls (under the batch cycle)")
    parser.add_argument("--out", type=Path, help="output folder (default data/raw/bus_gps_<city>)")
    args = parser.parse_args()
    args.out = args.out or RAW / f"bus_gps_{args.city.lower()}"
    endpoint = ENDPOINT.format(city=args.city)
    start, deadline = window(args, parser)
    log = Logger(args.out / "logs")
    if datetime.now() >= deadline:
        log(f"outside window (deadline {deadline:%H:%M} passed), exiting")
        return
    if datetime.now() < start:
        log(f"waiting until {start:%H:%M}")
        time.sleep((start - datetime.now()).total_seconds())

    keep_awake()
    tdx = TDX()
    polls = errors = batches = 0
    last_batch = None
    log(f"start bus_gps {args.city}: polling every {args.interval:.0f}s until {deadline:%Y-%m-%d %H:%M} -> {args.out}")
    while datetime.now() < deadline:
        started = time.time()
        fetched_at = datetime.now()
        try:
            payload = tdx.get(endpoint)
            path = save_snapshot(args.out, payload, fetched_at)
            polls += 1
            batch = batch_time(payload)
            new = batch != last_batch
            batches += new
            last_batch = batch
            log(f"saved {n_records(payload)} records, batch {batch[11:19] if batch else '?'}"
                f"{' (new)' if new else ' (same batch)'} -> {path.parent.name}/{path.name}")
        except Exception as e:  # keep polling through transient network/API errors
            errors += 1
            log(f"error: {type(e).__name__}: {e}")
        time.sleep(max(0.0, min(args.interval - (time.time() - started), (deadline - datetime.now()).total_seconds())))
    log(f"done: {polls} snapshots, {batches} distinct batches, {errors} errors")


if __name__ == "__main__":
    main()
