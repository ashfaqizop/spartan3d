"""Download raw inputs and ground truth for a task. Polite: one query per source,
cached on disk; re-running does nothing unless --force."""

from __future__ import annotations

import json
import time

import requests
from pyproj import Transformer

from . import USER_AGENT
from .task import RD_NEW, Task

OVERPASS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]
BAG_API = "https://api.3dbag.nl/collections/pand/items"
HEADERS = {"User-Agent": USER_AGENT}


def fetch_osm(task: Task, force: bool = False) -> None:
    out = task.data_dir / "osm.json"
    if out.exists() and not force:
        print(f"osm: cached ({out.stat().st_size // 1024} KB)")
        return
    b = task.bbox
    bb = f'{b["south"]},{b["west"]},{b["north"]},{b["east"]}'
    q = f"""[out:json][timeout:120];
(
  node({bb});
  way({bb});
  relation["type"="multipolygon"]({bb});
);
out body geom;"""
    last = None
    for url in OVERPASS:
        try:
            print(f"osm: querying {url}")
            r = requests.post(url, data={"data": q}, headers=HEADERS, timeout=180)
            if r.status_code == 200:
                d = r.json()
                out.write_text(json.dumps(d), encoding="utf-8")
                print(f"osm: {len(d['elements'])} elements")
                return
            last = f"HTTP {r.status_code}"
        except requests.RequestException as e:  # try next mirror
            last = str(e)
        time.sleep(5)
    raise RuntimeError(f"all Overpass mirrors failed: {last}")


def fetch_3dbag(task: Task, force: bool = False) -> None:
    """3D BAG (NL only): LoD0/1.2/1.3/2.2 buildings as CityJSONFeatures, RD New (EPSG:7415)."""
    out = task.data_dir / "3dbag.jsonl"
    if out.exists() and not force:
        print(f"3dbag: cached ({out.stat().st_size // 1024} KB)")
        return
    b = task.bbox
    t = Transformer.from_crs(4326, RD_NEW, always_xy=True)
    xs, ys = zip(*[t.transform(lon, lat) for lon in (b["west"], b["east"]) for lat in (b["south"], b["north"])])
    bb = f"{min(xs)},{min(ys)},{max(xs)},{max(ys)}"
    # `limit` counts CityObjects (Building + parts) and `offset` is 1-based in
    # features; page manually by returned count, dedupe by id, stop when no new ids.
    seen, offset, matched = set(), 1, None  # offset is 1-based; limit counts CityObjects
    with out.open("w", encoding="utf-8") as f:
        while matched is None or offset <= matched:
            r = requests.get(BAG_API, params={"bbox": bb, "limit": 50, "offset": offset}, headers=HEADERS, timeout=120)
            r.raise_for_status()
            d = r.json()
            matched = d.get("numberMatched", 0)
            if not d["features"]:
                break
            transform = d["metadata"]["transform"]
            before = len(seen)
            for feat in d["features"]:
                if feat["id"] in seen:
                    continue
                seen.add(feat["id"])
                f.write(json.dumps({"transform": transform, "feature": feat}) + "\n")
            offset += len(d["features"])
            print(f"3dbag: {len(seen)} buildings")
            if len(seen) == before:
                break
            time.sleep(1.0)
    print(f"3dbag: {len(seen)} buildings ({matched} CityObjects matched)")


def fetch_all(task: Task, force: bool = False) -> None:
    fetch_osm(task, force)
    if task.raw["ground_truth"].get("buildings_3d", "").startswith("3D BAG"):
        fetch_3dbag(task, force)
