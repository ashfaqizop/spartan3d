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


MLY_API = "https://graph.mapillary.com/images"
MLY_FIELDS = "id,captured_at,compass_angle,computed_compass_angle,geometry,computed_geometry,is_pano,camera_type,thumb_1024_url"


def fetch_mapillary(task: Task, force: bool = False, cell_m: float = 20.0, cap: int = 300) -> None:
    """Street-level photos, spatially stratified (newest non-pano per cell), split
    checkerboard-wise into `input` (pipelines may read) and `eval` (held out for scoring)."""
    import os
    import random

    out = task.data_dir / "mapillary.json"
    if out.exists() and not force:
        print(f"mapillary: cached ({out.stat().st_size // 1024} KB)")
        return
    token = os.environ.get("MAPILLARY_TOKEN")
    if not token:
        print("mapillary: skipped (MAPILLARY_TOKEN not set)")
        return
    b = task.bbox
    # the API caps a query at 2000 results: query in a 2x2 grid of sub-boxes
    rows = {}
    for i in range(2):
        for j in range(2):
            w = b["west"] + (b["east"] - b["west"]) * i / 2
            s = b["south"] + (b["north"] - b["south"]) * j / 2
            e = w + (b["east"] - b["west"]) / 2
            n = s + (b["north"] - b["south"]) / 2
            r = requests.get(
                MLY_API,
                params={"access_token": token, "bbox": f"{w},{s},{e},{n}", "fields": MLY_FIELDS, "limit": 2000},
                headers=HEADERS,
                timeout=120,
            )
            r.raise_for_status()
            for d in r.json().get("data", []):
                rows[d["id"]] = d
            time.sleep(1.0)
    to_local = task.to_local(4326)
    cells: dict[tuple[int, int], dict] = {}
    for d in rows.values():
        if d.get("is_pano") or d.get("camera_type") in ("spherical", "equirectangular"):
            continue
        g = (d.get("computed_geometry") or d.get("geometry") or {}).get("coordinates")
        heading = d.get("computed_compass_angle", d.get("compass_angle"))
        if not g or heading is None or not d.get("thumb_1024_url"):
            continue
        x, y = to_local.transform(g[0], g[1])
        key = (int(x // cell_m), int(y // cell_m))
        if key not in cells or d["captured_at"] > cells[key]["captured_at"]:
            cells[key] = {"id": d["id"], "x": round(x, 2), "y": round(y, 2), "heading": round(heading, 1),
                          "captured_at": d["captured_at"], "url": d["thumb_1024_url"], "cell": key}
    picks = list(cells.values())
    random.Random(0).shuffle(picks)
    picks = picks[:cap]
    img_dir = task.data_dir / "mapillary"
    img_dir.mkdir(exist_ok=True)
    kept = []
    for k, p in enumerate(picks):
        dst = img_dir / f"{p['id']}.jpg"
        if not dst.exists():
            try:
                r = requests.get(p.pop("url"), headers=HEADERS, timeout=60)
                r.raise_for_status()
                dst.write_bytes(r.content)
            except requests.RequestException:
                continue
            time.sleep(0.3)
        else:
            p.pop("url", None)
        cx, cy = p.pop("cell")
        p["split"] = "eval" if (cx + cy) % 2 else "input"
        kept.append(p)
        if (k + 1) % 50 == 0:
            print(f"mapillary: {k + 1}/{len(picks)} images")
    out.write_text(json.dumps({"source": "Mapillary (CC BY-SA 4.0)", "images": kept}, indent=1), encoding="utf-8")
    n_eval = sum(p["split"] == "eval" for p in kept)
    print(f"mapillary: {len(rows)} found, {len(kept)} kept ({len(kept) - n_eval} input / {n_eval} eval)")


def fetch_all(task: Task, force: bool = False) -> None:
    fetch_osm(task, force)
    if task.raw["ground_truth"].get("buildings_3d", "").startswith("3D BAG"):
        fetch_3dbag(task, force)
    if "street_photos" in task.raw.get("ground_truth", {}):
        fetch_mapillary(task, force)
