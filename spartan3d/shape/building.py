"""Buildings from footprints: walls + flat / gable / shed roofs, exact and watertight.

Gable roofs on arbitrary footprints: the ridge runs along an axis of the footprint's
oriented minimum rectangle. Splitting the footprint along the ridge line makes each
half a single plane (z is linear in the signed distance to the ridge), so roof faces
are exact, walls meet them exactly, and the closed mesh is watertight.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import trimesh
from shapely import affinity
from shapely.geometry import LineString, MultiPolygon, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import split
from trimesh.creation import triangulate_polygon

UV_M = 3.0  # metres per UV unit (one texture tile = 3 m)


@dataclass
class RoofSpec:
    type: str = "flat"  # flat | gable | shed
    pitch_deg: float = 45.0
    ridge: str = "long"  # long | short : ridge along the long or the short axis of the footprint
    max_rise_m: float = 8.0


@dataclass
class BuildingSpec:
    footprint: Polygon
    height_m: float  # top of the building (ridge for pitched roofs), above ground
    roof: RoofSpec = field(default_factory=RoofSpec)
    min_wall_m: float = 2.5  # eave never lower than this


def _frame(poly: Polygon, ridge: str):
    """Ridge line (centre, unit direction) and half-width across the ridge."""
    rect = poly.minimum_rotated_rectangle
    c = np.asarray(rect.exterior.coords)[:4]
    e1, e2 = c[1] - c[0], c[2] - c[1]
    l1, l2 = np.linalg.norm(e1), np.linalg.norm(e2)
    long_e, short_l = (e1, l2) if l1 >= l2 else (e2, l1)
    long_l = max(l1, l2)
    d = long_e / np.linalg.norm(long_e)
    if ridge == "short":
        d = np.array([-d[1], d[0]])
        half = long_l / 2
    else:
        half = short_l / 2
    centre = c.mean(axis=0)
    return centre, d, half


def _signed_dist(xy: np.ndarray, centre: np.ndarray, d: np.ndarray) -> np.ndarray:
    n = np.array([-d[1], d[0]])
    return (xy - centre) @ n


def _roof_z_fn(spec: BuildingSpec):
    poly, r = spec.footprint, spec.roof
    if r.type == "flat":
        H = spec.height_m
        return (lambda xy: np.full(len(xy), H)), None
    centre, d, half = _frame(poly, r.ridge)
    rise = min(math.tan(math.radians(r.pitch_deg)) * half, r.max_rise_m, max(spec.height_m - spec.min_wall_m, 0.0))
    eave = spec.height_m - rise
    if r.type == "gable":
        def z(xy):
            s = np.abs(_signed_dist(xy, centre, d))
            return eave + rise * (1.0 - np.clip(s / half, 0.0, 1.0))

        return z, (centre, d, half)
    if r.type == "shed":  # single slope across the ridge axis
        def z(xy):
            s = _signed_dist(xy, centre, d)
            return eave + rise * (0.5 + 0.5 * np.clip(s / half, -1.0, 1.0))

        return z, None
    raise ValueError(f"unknown roof type {r.type}")


def _ring_with_splits(coords: np.ndarray, centre, d) -> np.ndarray:
    """Insert points where ring edges cross the ridge line (so wall tops follow the roof exactly)."""
    if centre is None:
        return coords
    s = _signed_dist(coords, centre, d)
    out = []
    for i in range(len(coords) - 1):
        p, q, sp, sq = coords[i], coords[i + 1], s[i], s[i + 1]
        out.append(p)
        if sp * sq < 0:
            t = sp / (sp - sq)
            out.append(p + t * (q - p))
    out.append(coords[-1])
    return np.asarray(out)


def _cap(poly: Polygon, zfn, up: bool):
    v2, f = triangulate_polygon(poly, engine="earcut")
    v3 = np.column_stack([v2, zfn(v2)])
    f = np.asarray(f)
    # orient faces
    n = np.cross(v3[f[:, 1]] - v3[f[:, 0]], v3[f[:, 2]] - v3[f[:, 0]])
    flip = (n[:, 2] < 0) if up else (n[:, 2] > 0)
    f[flip] = f[flip][:, ::-1]
    uv = v2 / UV_M
    return v3, f, uv


def make_building(spec: BuildingSpec) -> trimesh.Trimesh:
    poly = orient(spec.footprint.buffer(0), sign=1.0)  # exterior CCW, holes CW
    if isinstance(poly, MultiPolygon) or poly.is_empty:
        raise ValueError("footprint must be a single non-empty polygon")
    zfn, ridge = _roof_z_fn(spec)
    centre, d = (ridge[0], ridge[1]) if ridge else (None, None)

    V, F, UV = [], [], []

    def add(v, f, uv):
        base = sum(len(x) for x in V)
        V.append(v)
        F.append(np.asarray(f) + base)
        UV.append(uv)

    # roof: split along the ridge so each part is planar
    if ridge is not None:
        far = 1e4
        line = LineString([centre - d * far, centre + d * far])
        parts = [g for g in split(poly, line).geoms if g.area > 1e-6]
    else:
        parts = [poly]
    for part in parts:
        add(*_cap(orient(part, sign=1.0), zfn, up=True))
    # bottom: the same ridge-split parts as the roof, so split points are real corners
    # (the triangulator drops collinear points, which would leave T-junctions)
    for part in parts:
        add(*_cap(orient(part, sign=1.0), lambda xy: np.zeros(len(xy)), up=False))
    # walls (exterior + holes; orientation makes outward normals right of the edge)
    for ring in [poly.exterior, *poly.interiors]:
        c = _ring_with_splits(np.asarray(ring.coords)[:, :2], centre, d)
        top = zfn(c)
        u = 0.0
        for i in range(len(c) - 1):
            p, q = c[i], c[i + 1]
            L = float(np.linalg.norm(q - p))
            if L < 1e-6:
                continue
            v = np.array([[*p, 0.0], [*q, 0.0], [*q, top[i + 1]], [*p, top[i]]])
            uv = np.array([[u, 0], [u + L, 0], [u + L, top[i + 1]], [u, top[i]]]) / UV_M
            add(v, [[0, 1, 2], [0, 2, 3]], uv)
            u += L

    m = trimesh.Trimesh(vertices=np.vstack(V), faces=np.vstack(F), process=False)
    m.visual = trimesh.visual.TextureVisuals(uv=np.vstack(UV))
    m.remove_degenerate_faces() if hasattr(m, "remove_degenerate_faces") else None
    return m


def is_closed(m: trimesh.Trimesh) -> bool:
    """Watertight test on positions only (UV seams legitimately split vertices)."""
    g = trimesh.Trimesh(vertices=m.vertices.copy(), faces=m.faces.copy(), process=False)
    g.merge_vertices(merge_tex=True, merge_norm=True, digits_vertex=5)
    return bool(g.is_watertight)
