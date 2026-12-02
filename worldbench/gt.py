"""Ground truth: 3D BAG -> gt.json (per-building footprint, heights, roof type)
and gt_lod22.glb (measured LoD2.2 models in the local frame, for visual diffing).

Pipelines must NEVER read anything produced here; only the scorer does.
"""

from __future__ import annotations

import json
import statistics

import numpy as np
import shapely
import trimesh
from shapely.geometry import MultiPolygon, Polygon, mapping
from shapely.ops import unary_union

from .task import RD_NEW, Task

ROOF_MAP = {"flat": "flat", "multiple horizontal": "flat", "horizontal": "flat", "slanted": "slanted"}


def _ring_xyz(ring, verts):
    return np.asarray([verts[i] for i in ring], dtype=np.float64)


def triangulate_surface(rings_xyz: list[np.ndarray]) -> np.ndarray:
    """Triangulate a planar 3D polygon (exterior + holes). Returns (n,3,3)."""
    ext = rings_xyz[0]
    if len(ext) < 3:
        return np.zeros((0, 3, 3))
    # Newell normal
    n = np.zeros(3)
    for a, b in zip(ext, np.roll(ext, -1, axis=0)):
        n += np.array([(a[1] - b[1]) * (a[2] + b[2]), (a[2] - b[2]) * (a[0] + b[0]), (a[0] - b[0]) * (a[1] + b[1])])
    if np.linalg.norm(n) < 1e-9:
        return np.zeros((0, 3, 3))
    n /= np.linalg.norm(n)
    u = np.cross(n, [0, 0, 1] if abs(n[2]) < 0.9 else [1, 0, 0])
    u /= np.linalg.norm(u)
    v = np.cross(n, u)
    lookup = {}
    rings2d = []
    for r in rings_xyz:
        pts = []
        for p in r:
            q = (round(float(p @ u), 6), round(float(p @ v), 6))
            lookup[q] = p
            pts.append(q)
        rings2d.append(pts)
    try:
        poly = Polygon(rings2d[0], rings2d[1:]).buffer(0)
        tris = shapely.constrained_delaunay_triangles(poly)
    except Exception:
        return np.zeros((0, 3, 3))
    out = []
    for t in shapely.get_parts(tris):
        cs = list(t.exterior.coords)[:3]
        try:
            tri = np.array([lookup[(round(c[0], 6), round(c[1], 6))] for c in cs])
        except KeyError:  # buffer(0) moved a vertex; project back onto plane
            origin = rings_xyz[0][0]
            tri = np.array([origin + (c[0] - origin @ u) * u + (c[1] - origin @ v) * v for c in cs])
        if np.dot(np.cross(tri[1] - tri[0], tri[2] - tri[0]), n) < 0:
            tri = tri[[0, 2, 1]]
        out.append(tri)
    return np.asarray(out).reshape(-1, 3, 3)


def build_gt(task: Task) -> None:
    src = task.data_dir / "3dbag.jsonl"
    if not src.exists():
        raise SystemExit("run `worldbench fetch` first")
    to_local = task.to_local(RD_NEW)
    minx, miny, maxx, maxy = task.local_bounds()
    bbox_poly = Polygon([(minx, miny), (maxx, miny), (maxx, maxy), (minx, maxy)])

    records = []
    for line in src.read_text(encoding="utf-8").splitlines():
        rec = json.loads(line)
        tr, feat = rec["transform"], rec["feature"]
        sc, tl = np.array(tr["scale"]), np.array(tr["translate"])
        raw = np.asarray(feat["vertices"], dtype=np.float64) * sc + tl
        ex, ny = to_local.transform(raw[:, 0], raw[:, 1])
        verts = np.column_stack([ex, ny, raw[:, 2]])  # east, north, NAP
        records.append((feat, verts))

    grounds = [
        co["attributes"]["b3_h_maaiveld"]
        for feat, _ in records
        for co in feat["CityObjects"].values()
        if co["type"] == "Building" and co.get("attributes", {}).get("b3_h_maaiveld") is not None
    ]
    z0 = statistics.median(grounds) if grounds else 0.0

    buildings, tris_all = [], []
    for feat, verts in records:
        cos = feat["CityObjects"]
        for bid, co in cos.items():
            if co["type"] != "Building":
                continue
            at = co.get("attributes", {})
            fp_polys = []
            for g in co.get("geometry", []):
                if g["type"] == "MultiSurface" and str(g["lod"]) == "0":
                    for surf in g["boundaries"]:
                        rings = [[tuple(verts[i][:2]) for i in r] for r in surf]
                        if len(rings[0]) >= 3:
                            fp_polys.append(Polygon(rings[0], rings[1:]).buffer(0))
            if not fp_polys:
                continue
            fp = unary_union(fp_polys)
            if fp.is_empty or not fp.intersects(bbox_poly):
                continue
            ground = at.get("b3_h_maaiveld")
            if ground is None or at.get("b3_h_dak_70p") is None:
                continue
            # LoD2.2 triangles from children
            part_tris = []
            for cid in co.get("children", []):
                for g in cos.get(cid, {}).get("geometry", []):
                    if g["type"] == "Solid" and str(g["lod"]) == "2.2":
                        for shell in g["boundaries"]:
                            for surf in shell:
                                part_tris.append(triangulate_surface([_ring_xyz(r, verts) for r in surf]))
            if part_tris:
                t = np.concatenate(part_tris)
                t = t.copy()
                t[..., 2] -= z0
                tris_all.append(t)
            buildings.append(
                {
                    "id": bid,
                    "footprint": mapping(fp),
                    "area_m2": round(fp.area, 2),
                    "inside_frac": round(fp.intersection(bbox_poly).area / max(fp.area, 1e-9), 3),
                    "ground_m": round(ground - z0, 3),
                    "h_roof70_m": round(at["b3_h_dak_70p"] - ground, 3),
                    "h_max_m": round((at.get("b3_h_dak_max") or at["b3_h_dak_70p"]) - ground, 3),
                    "h_ridge_m": round((at.get("b3_h_nok") or at.get("b3_h_dak_max") or at["b3_h_dak_70p"]) - ground, 3),
                    "roof_type": ROOF_MAP.get(at.get("b3_dak_type"), "other"),
                    "levels": at.get("b3_bouwlagen"),
                    "year": at.get("oorspronkelijkbouwjaar"),
                }
            )

    out = {
        "task": task.id,
        "frame": "local tmerc: x=east, y=north (m); heights relative to building ground",
        "z0_nap": z0,
        "local_bounds": [minx, miny, maxx, maxy],
        "buildings": buildings,
    }
    (task.data_dir / "gt.json").write_text(json.dumps(out), encoding="utf-8")

    if tris_all:
        t = np.concatenate(tris_all)
        # local (east, north, up) -> glTF (x=east, y=up, z=-north)
        v = t.reshape(-1, 3)[:, [0, 2, 1]] * np.array([1, 1, -1])
        mesh = trimesh.Trimesh(vertices=v, faces=np.arange(len(v)).reshape(-1, 3), process=True)
        mesh.export(task.data_dir / "gt_lod22.glb")
        print(f"gt: {len(buildings)} buildings, {len(mesh.faces)} LoD2.2 triangles, z0={z0:.2f} m NAP")
    roofs = {}
    for b in buildings:
        roofs[b["roof_type"]] = roofs.get(b["roof_type"], 0) + 1
    hs = [b["h_roof70_m"] for b in buildings]
    print(f"gt: roof types {roofs}; height median {statistics.median(hs):.1f} m, max {max(hs):.1f} m")
