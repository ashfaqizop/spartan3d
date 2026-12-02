"""WorldBench wb-v0 metrics. Geometry-only for now; visual/critic/consistency
are reported as null until implemented (see docs/WORLDBENCH.md)."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import shapely
import trimesh
from shapely.geometry import Polygon, box, shape
from shapely.ops import unary_union

FLAT_NORMAL_UP = 0.985  # cos(~10 deg)
FLAT_AREA_FRAC = 0.9
HEIGHT_TOL_M = 3.0


@dataclass
class Asset:
    name: str
    kind: str
    mesh: trimesh.Trimesh  # local frame: x=east, y=north, z=up


def load_pack(path) -> list[Asset]:
    scene = trimesh.load(path, force="scene")
    out = []
    for node in scene.graph.nodes_geometry:
        tf, gname = scene.graph.get(node)
        g = scene.geometry[gname]
        if not isinstance(g, trimesh.Trimesh):
            continue
        m = g.copy()
        m.apply_transform(tf)
        v = m.vertices
        m.vertices = np.column_stack([v[:, 0], -v[:, 2], v[:, 1]])  # glTF -> local ENU
        kind = node.split(":", 1)[0] if ":" in node else "unknown"
        out.append(Asset(node, kind, m))
    return out


def footprint(m: trimesh.Trimesh) -> shapely.Geometry:
    tri = m.vertices[m.faces][:, :, :2]
    e1, e2 = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    area2 = np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0])
    polys = [Polygon(t) for t, a2 in zip(tri, area2) if a2 > 1e-6]
    return unary_union(polys).buffer(0) if polys else Polygon()


def roof_type(m: trimesh.Trimesh) -> str:
    up = m.face_normals[:, 2]
    a = m.area_faces
    roof = up > 0.2
    if a[roof].sum() <= 0:
        return "other"
    flat = a[roof & (up > FLAT_NORMAL_UP)].sum() / a[roof].sum()
    return "flat" if flat >= FLAT_AREA_FRAC else "slanted"


def _closed(m: trimesh.Trimesh) -> bool:
    """Watertight on positions only: UV seams legitimately split vertices."""
    g = trimesh.Trimesh(vertices=m.vertices.copy(), faces=m.faces.copy(), process=False)
    g.merge_vertices(merge_tex=True, merge_norm=True, digits_vertex=4)
    return bool(g.is_watertight)


def hard_checks(a: Asset, budgets: dict) -> dict:
    m = a.mesh
    degenerate = int((m.area_faces < 1e-8).sum())
    uv = getattr(m.visual, "uv", None)
    h = float(m.vertices[:, 2].max() - m.vertices[:, 2].min()) if len(m.vertices) else 0.0
    checks = {
        "valid_mesh": bool(_closed(m) and degenerate == 0),
        "has_uv": uv is not None and len(uv) == len(m.vertices),
        "budget": len(m.faces) <= budgets.get("lod0_tris_per_building", 20000),
        "scale": a.kind != "building" or (2.0 <= h <= 200.0),
    }
    checks["pass"] = all(checks.values())
    return checks


def score(assets: list[Asset], gt: dict, budgets: dict, visual: float | None = None) -> dict:
    bld = [a for a in assets if a.kind == "building"]
    hard = [hard_checks(a, budgets) for a in assets]
    hard_pass = sum(h["pass"] for h in hard) / max(len(hard), 1)

    area = box(*gt["local_bounds"])
    pred = []
    for a in bld:
        fp = footprint(a.mesh)
        if fp.is_empty:
            continue
        z = a.mesh.vertices[:, 2]
        pred.append({"fp": fp, "h": float(z.max() - z.min()), "roof": roof_type(a.mesh)})
    tree = shapely.STRtree([p["fp"] for p in pred]) if pred else None

    gt_b = [b for b in gt["buildings"] if b["inside_frac"] >= 0.5]
    gt_union = unary_union([shape(b["footprint"]) for b in gt_b]).intersection(area)
    pred_union = unary_union([p["fp"] for p in pred]).intersection(area) if pred else Polygon()
    inter = gt_union.intersection(pred_union).area
    iou = inter / max(gt_union.union(pred_union).area, 1e-9)

    h_scores, h_err, roof_ok, matched = [], [], [], 0
    for b in gt_b:
        g = shape(b["footprint"])
        best, best_a = None, 0.0
        if tree is not None:
            for i in tree.query(g):
                ia = pred[i]["fp"].intersection(g).area
                if ia > best_a:
                    best, best_a = pred[i], ia
        if best is None or best_a < 0.5 * g.area:
            h_scores.append(0.0)
            roof_ok.append(0.0)
            continue
        matched += 1
        e = abs(best["h"] - b["h_max_m"])
        h_err.append(e)
        h_scores.append(math.exp(-e / HEIGHT_TOL_M))
        roof_ok.append(1.0 if best["roof"] == b["roof_type"] else 0.0)

    height_score = float(np.mean(h_scores)) if h_scores else 0.0
    roof_acc = float(np.mean(roof_ok)) if roof_ok else 0.0
    accuracy = (iou + height_score + roof_acc) / 3

    weights = {"accuracy": 0.35, "quality": 0.35, "visual": 0.20, "consistency": 0.10}
    comps = {"accuracy": accuracy, "quality": None, "visual": visual, "consistency": None}
    avail = {k: v for k, v in comps.items() if v is not None}
    wsum = sum(weights[k] for k in avail)
    partial = hard_pass * sum(weights[k] * v for k, v in avail.items()) / wsum

    return {
        "benchmark": "wb-v0",
        "score_partial": round(partial, 4),
        "score_partial_note": f"renormalised over implemented components: {sorted(avail)}",
        "hard_pass_rate": round(hard_pass, 4),
        "hard_fail_counts": {k: sum(not h[k] for h in hard) for k in ("valid_mesh", "has_uv", "budget", "scale")},
        "components": {k: (round(v, 4) if v is not None else None) for k, v in comps.items()},
        "accuracy_detail": {
            "footprint_iou": round(iou, 4),
            "height_score": round(height_score, 4),
            "height_mae_m_matched": round(float(np.mean(h_err)), 3) if h_err else None,
            "roof_acc": round(roof_acc, 4),
            "gt_buildings": len(gt_b),
            "matched": matched,
        },
        "assets": {"total": len(assets), "buildings": len(bld), "tris": int(sum(len(a.mesh.faces) for a in assets))},
    }
