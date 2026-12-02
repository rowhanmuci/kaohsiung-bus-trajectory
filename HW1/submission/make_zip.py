"""Package the HW1 submission: <StudentID>_HW1.zip with one top folder <StudentID>_HW1/.

The layout inside mirrors HW1/ (scripts/, data/, report/), so the scripts run unchanged after unzipping.
Only the raw snapshots of the analysed window (2026-10-16 10:30 to 10-19 21:00) are included.
The student's name and ID come from personal.json at the course root (kept out of git); README.md holds
{STUDENT_ID} / {NAME} placeholders that are filled in the copy written into the zip.

Run: python make_zip.py
"""
import json
import zipfile
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
HW1 = HERE.parent
PERSONAL = HW1.parent / "personal.json"
if not PERSONAL.exists():
    raise SystemExit(f'missing {PERSONAL}: create it with {{"name": "...", "student_id": "..."}}')
ME = json.loads(PERSONAL.read_text(encoding="utf-8"))
STUDENT = ME["student_id"]
TOP = f"{STUDENT}_HW1"
OUT = HERE / f"{TOP}.zip"
START, END = pd.Timestamp("2026-10-16 10:30"), pd.Timestamp("2026-10-19 21:00")  # same window as gps_flatten.py

SCRIPTS = ["tdx.py", "keepawake.py", "crawl_tdx_live.py", "gps_flatten.py", "build_osm_network.py", "gps_eda.py",
           "gps_clean.py", "map_matching.py", "repair_eval.py", "gps_repair.py", "route_shape_check.py",
           "repair_figures.py"]
PROCESSED = ["gps_reports_raw.parquet", "gps_polls.csv", "gps_clean.parquet", "gps_trips.csv", "gps_repaired.parquet"]
OSM = ["kaohsiung_drive.graphml", "kaohsiung_drive_edges.parquet", "kaohsiung_drive_nodes.parquet",
       "kaohsiung_drive_summary.json", "kaohsiung_bus_edges.parquet", "kaohsiung_bus_summary.json", "study_area.geojson"]
REPORT = ["clean_summary.csv", "eda_summary.csv", "repair_eval_summary.csv", "repair_params.json",
          "repair_summary.csv", "route_shape_check.csv", "repair_eval_errors.parquet"]
STORED = {".parquet", ".gz", ".png", ".pdf"}  # already compressed


def files():
    """(source path, path inside the zip) for everything that goes in."""
    yield HW1 / "report" / f"{STUDENT}_HW1_report.pdf", f"{STUDENT}_HW1_report.pdf"
    yield HERE / "README.md", "README.md"
    yield HERE / "requirements.txt", "requirements.txt"
    for s in SCRIPTS:
        yield HW1 / "scripts" / s, f"scripts/{s}"
    raw = HW1 / "data" / "raw" / "bus_gps_kaohsiung"
    for day in sorted(p for p in raw.iterdir() if p.is_dir() and p.name.isdigit()):
        for f in sorted(day.glob("*.json.gz")):
            if START <= pd.Timestamp(f"{day.name} {f.name[:6]}") < END:
                yield f, f"data/raw/bus_gps_kaohsiung/{day.name}/{f.name}"
    for d in pd.date_range(START.normalize(), END.normalize()):
        yield raw / "logs" / f"crawl_{d:%Y%m%d}.log", f"data/raw/bus_gps_kaohsiung/logs/crawl_{d:%Y%m%d}.log"
    for f in PROCESSED:
        yield HW1 / "data" / "processed" / "gps" / f, f"data/processed/gps/{f}"
    yield HW1 / "data" / "static" / "tdx_bus_shape_kaohsiung.json", "data/static/tdx_bus_shape_kaohsiung.json"
    for f in OSM:
        yield HW1 / "data" / "static" / "osm" / f, f"data/static/osm/{f}"
    for f in REPORT:  # figures are in the report PDF; the scripts regenerate them into report/figures/
        yield HW1 / "report" / f, f"report/{f}"


def readme_text():
    """README.md with the student's ID and name filled in."""
    text = (HERE / "README.md").read_text(encoding="utf-8")
    return text.replace("{STUDENT_ID}", STUDENT).replace("{NAME}", ME["name"])


def main():
    items = list(files())
    missing = [str(src) for src, _ in items if not src.exists()]
    if missing:
        raise SystemExit("missing:\n" + "\n".join(missing))
    with zipfile.ZipFile(OUT, "w") as z:
        for src, arc in items:
            if arc == "README.md":
                z.writestr(f"{TOP}/{arc}", readme_text(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
                continue
            how = zipfile.ZIP_STORED if "".join(src.suffixes[-1:]) in STORED else zipfile.ZIP_DEFLATED
            z.write(src, f"{TOP}/{arc}", compress_type=how, compresslevel=6 if how == zipfile.ZIP_DEFLATED else None)
    print(f"{len(items)} files, {sum(src.stat().st_size for src, _ in items) / 1e6:.1f} MB -> "
          f"{OUT.name} {OUT.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
