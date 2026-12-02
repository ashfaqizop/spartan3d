"""Baseline `extrude`: OSM footprints -> flat-roofed prisms. No AI.

This is the floor: every learned pipeline must beat it on WorldBench.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import trimesh
from shapely.geometry import MultiPolygon, box

from ..osm import OSM, parse_length_m
from . import PipelineInputs

LEVEL_H = 3.2
DEFAULT_H = 10.0


def building_height(tags: dict) -> tuple[float, str]:
    h = parse_length_m(tags.get("height"))
    if h:
        return h, "height"
    lv = tags.get("building:levels")
    if lv:
        try:
            return float(lv) * LEVEL_H + float(tags.get("roof:levels", 0) or 0) * LEVEL_H * 0.6, "levels"
        except ValueError:
            pass
    return DEFAULT_H, "default"


def to_gltf(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    """local (east, north, up) -> glTF (x=east, y=up, z=-north)."""
    m = mesh.copy()
    v = m.vertices
    m.vertices = np.column_stack([v[:, 0], v[:, 2], -v[:, 1]])
    m.fix_normals()
    return m


def box_uv(mesh: trimesh.Trimesh, metres_per_tile: float = 4.0) -> np.ndarray:
    v = mesh.vertices
    return np.column_stack([(v[:, 0] + v[:, 2]) / metres_per_tile, v[:, 1] / metres_per_tile])


def run(inputs: PipelineInputs, out_dir: Path) -> None:
    osm = OSM(inputs.osm_path, inputs.local_crs)
    clip = box(*inputs.local_bounds).buffer(40)
    scene = trimesh.Scene()
    mat = trimesh.visual.material.PBRMaterial(baseColorFactor=[200, 190, 175, 255], roughnessFactor=0.9)
    assets, sources = [], {"height": 0, "levels": 0, "default": 0}

    for f in osm.buildings():
        if not f.geom.intersects(clip):
            continue
        h, src = building_height(f.tags)
        sources[src] += 1
        polys = f.geom.geoms if isinstance(f.geom, MultiPolygon) else [f.geom]
        parts = [trimesh.creation.extrude_polygon(p, h) for p in polys if p.area > 1.0]
        if not parts:
            continue
        m = to_gltf(trimesh.util.concatenate(parts))
        m.visual = trimesh.visual.TextureVisuals(uv=box_uv(m), material=mat)
        name = f"building:{f.osm_id}"
        scene.add_geometry(m, node_name=name, geom_name=name)
        assets.append({"node": name, "kind": "building", "source": f"osm:{f.osm_id}", "height_m": round(h, 2), "height_from": src})

    scene.export(out_dir / "pack.glb")
    (out_dir / "manifest.json").write_text(
        json.dumps({"pipeline": "extrude", "task": inputs.task_id, "assets": assets, "height_sources": sources}, indent=1),
        encoding="utf-8",
    )
    print(f"extrude: {len(assets)} buildings (height from {sources})")
