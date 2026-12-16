"""Static data for the Taipei test (cross-city): OSM road network and TDX route shapes, as HW1 has for Kaohsiung.

  network  osmnx network_type="drive" inside TAIPEI_NET_BOX, with HW1's own download code (build_osm_network.py);
           the network HW1's HMM map matching routes on (map_matching.GRAPHML is kaohsiung_drive.graphml)
  shapes   TDX /v2/Bus/Shape/City/Taipei, the official line of every route and direction (HW1 used the Kaohsiung
           one for the within-30 m-of-route share)

TAIPEI_NET_BOX holds 99.9% of the cleaned 12-04 fixes (60 s emulation) and contains both candidate study boxes.
Outputs: data/static/osm/taipei_drive.graphml, taipei_drive_edges.parquet, taipei_drive_summary.json
         data/static/tdx_bus_shape_taipei.json
Road data (c) OpenStreetMap contributors, ODbL.
Run: python taipei_static.py [--skip-network] [--skip-shapes]
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "HW1" / "scripts"))
import build_osm_network as bon  # noqa: E402

STATIC = HERE / "data" / "static"
TAIPEI_NET_BOX = (121.40, 24.94, 121.67, 25.19)  # w, s, e, n


def network():
    import osmnx as ox
    out = STATIC / "osm"
    out.mkdir(parents=True, exist_ok=True)
    ox.settings.use_cache = True
    ox.settings.cache_folder = str(out / "cache")
    ox.settings.log_console = False
    G = bon.download(TAIPEI_NET_BOX, "drive")
    ox.save_graphml(G, out / "taipei_drive.graphml")
    _, edges = ox.graph_to_gdfs(G)
    bon.flatten_lists(edges.reset_index()).to_parquet(out / "taipei_drive_edges.parquet")
    summary = {"network": "drive", "bbox_wsen": TAIPEI_NET_BOX, "nodes": G.number_of_nodes(),
               "edges_directed": G.number_of_edges(), "edge_length_km": round(edges["length"].sum() / 1000, 1)}
    (out / "taipei_drive_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(summary, flush=True)


def shapes():
    from tdx import TDX
    d = TDX().get("/v2/Bus/Shape/City/Taipei")
    (STATIC / "tdx_bus_shape_taipei.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    print(f"{len(d)} route shapes (route, direction) -> {STATIC / 'tdx_bus_shape_taipei.json'}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-network", action="store_true")
    ap.add_argument("--skip-shapes", action="store_true")
    args = ap.parse_args()
    STATIC.mkdir(parents=True, exist_ok=True)
    if not args.skip_shapes:
        shapes()
    if not args.skip_network:
        network()


if __name__ == "__main__":
    main()
