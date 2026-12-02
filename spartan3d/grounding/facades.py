"""Per-building facade crops from street photos (input split only; uses OSM, never ground truth).

For each photo column we compute the true viewing angle from the camera model
(Mapillary/OpenSfM: fisheye r = f*theta*(1+k1 theta^2+k2 theta^4), perspective r = f*tan(theta)*(...)),
cast a 2D ray from the camera through the OSM footprints, and record the first building hit.
Contiguous column runs on the same building -> one facade crop.

  python -m spartan3d.grounding.facades <osm.json> <mapillary.input.json> <local_crs> <out_dir>
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import shapely
from PIL import Image, ImageDraw
from shapely.geometry import LineString, MultiPolygon, Point

from ..osm import OSM

MAX_DIST_M = 25.0
MIN_DIST_M = 10.0  # closer facades are cut off at the top of the frame
MIN_SPAN_FRAC = 0.06
COL_STEP = 4


def column_angles(width: int, height: int, cam_type: str | None, params: list | None) -> np.ndarray:
    """Horizontal angle (rad, + = right) of each pixel column centre on the image's horizontal midline."""
    m = max(width, height)
    xn = (np.arange(width) + 0.5 - width / 2) / m
    f, k1, k2 = (list(params or []) + [None, 0.0, 0.0])[:3]
    if f is None:
        f = 0.85  # ~60 deg HFOV fallback
    k1, k2 = k1 or 0.0, k2 or 0.0
    r = np.abs(xn) / f
    if cam_type == "fisheye":
        th = r.copy()
        for _ in range(20):  # Newton: th*(1+k1 th^2+k2 th^4) = r
            g = th * (1 + k1 * th**2 + k2 * th**4) - r
            dg = 1 + 3 * k1 * th**2 + 5 * k2 * th**4
            th -= g / dg
    else:
        t = r.copy()  # radial distortion on tan
        for _ in range(20):
            g = t * (1 + k1 * t**2 + k2 * t**4) - r
            dg = 1 + 3 * k1 * t**2 + 5 * k2 * t**4
            t -= g / dg
        th = np.arctan(t)
    return np.sign(xn) * th


def facade_crops(osm_path: Path, photos_path: Path, local_crs: str, out_dir: Path) -> list[dict]:
    osm = OSM(osm_path, local_crs)
    blds = []
    for f in osm.buildings():
        for p in f.geom.geoms if isinstance(f.geom, MultiPolygon) else [f.geom]:
            if p.area > 8:
                blds.append((f.osm_id, p))
    tree = shapely.STRtree([p.boundary for _, p in blds])
    photos = json.loads(Path(photos_path).read_text(encoding="utf-8"))["images"]
    out_dir.mkdir(parents=True, exist_ok=True)
    crops = []
    for ph in photos:
        img = Image.open(ph["path"]).convert("RGB")
        W, H = img.size
        cam = Point(ph["x"], ph["y"])
        if any(p.contains(cam) for _, p in blds):
            continue  # pose inside a footprint: bad geolocation
        ang = column_angles(W, H, ph.get("camera_type"), ph.get("camera_parameters"))
        cols = list(range(0, W, COL_STEP))
        hits = []
        for c in cols:
            az = math.radians(ph["heading"]) + ang[c]
            end = (ph["x"] + math.sin(az) * MAX_DIST_M, ph["y"] + math.cos(az) * MAX_DIST_M)
            ray = LineString([(ph["x"], ph["y"]), end])
            best, bd = None, MAX_DIST_M
            for i in tree.query(ray):
                ip = ray.intersection(blds[i][1].boundary)
                if ip.is_empty:
                    continue
                d = cam.distance(ip)
                if d < bd:
                    best, bd = i, d
            hits.append((best, bd))
        # contiguous runs
        runs, start = [], 0
        for k in range(1, len(hits) + 1):
            if k == len(hits) or hits[k][0] != hits[start][0]:
                runs.append((start, k - 1))
                start = k
        for a, b in runs:
            bi = hits[a][0]
            if bi is None:
                continue
            c0, c1 = cols[a], min(cols[b] + COL_STEP, W)
            if (c1 - c0) / W < MIN_SPAN_FRAC:
                continue
            dist = float(np.median([hits[k][1] for k in range(a, b + 1)]))
            if dist < MIN_DIST_M:
                continue
            # context on both sides + red guide lines around the target facade
            pad = max(int(0.6 * (c1 - c0)), int(0.08 * W))
            x0, x1 = max(c0 - pad, 0), min(c1 + pad, W)
            crop = img.crop((x0, 0, x1, H))
            dr = ImageDraw.Draw(crop)
            lw = max(3, W // 300)
            for x in (c0 - x0, c1 - x0):
                dr.line([(x, 0), (x, H)], fill=(255, 0, 0), width=lw)
            cid = f"{ph['id']}_{blds[bi][0]}_{c0}"
            crop.save(out_dir / f"{cid}.jpg", quality=90)
            crops.append({"crop": cid, "photo": ph["id"], "building": blds[bi][0], "dist_m": round(dist, 1),
                          "cols": [c0, c1], "width_frac": round((c1 - c0) / W, 3)})
    (out_dir / "meta.json").write_text(json.dumps({"crops": crops}, indent=1), encoding="utf-8")
    return crops


if __name__ == "__main__":
    cs = facade_crops(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4]))
    print(f"{len(cs)} crops, {len({c['building'] for c in cs})} buildings")
