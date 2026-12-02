"""`parametric`: OSM footprints -> shape-kernel buildings with real roofs, driven by a
region profile (roof rules, storey height, default levels).

Profile resolution: $SPARTAN_PROFILE (path) > <out_dir>/profile.json (written by the
grounding stage) > spartan3d/profiles/prior_generic.json.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import trimesh
from shapely.geometry import MultiPolygon, box

from ..osm import OSM, parse_length_m
from ..shape import BuildingSpec, RoofSpec, make_building
from . import PipelineInputs

PROFILES = Path(__file__).resolve().parent.parent / "profiles"


def load_profile(out_dir: Path) -> dict:
    base = json.loads((PROFILES / "prior_generic.json").read_text(encoding="utf-8"))
    for p in (os.environ.get("SPARTAN_PROFILE"), out_dir / "profile.json"):
        if p and Path(p).exists():
            over = json.loads(Path(p).read_text(encoding="utf-8"))
            roof = {**base["roof"], **over.get("roof", {})}
            base.update(over)
            base["roof"] = roof
            break
    return base


def height_of(tags: dict, prof: dict, osm_id: str | None = None) -> tuple[float, str, bool]:
    """-> (height, source, is_eave). A `height` tag is the top of the building; a storey
    count gives the eave (storeys are counted on the facade, below the roof).
    Priority: height tag > building:levels tag > per-building evidence (photos) > profile default."""
    h = parse_length_m(tags.get("height"))
    if h:
        return h, "height", False
    lv = tags.get("building:levels")
    ev = prof.get("buildings", {}).get(osm_id or "", {})
    if lv and lv.replace(".", "", 1).isdigit():
        levels, src = float(lv), "levels"
    elif ev.get("levels"):
        levels, src = float(ev["levels"]), "photos"
    else:
        levels, src = prof["default_levels"], "profile"
    return levels * prof["storey_m"] + prof["ground_floor_extra_m"], src, True


def roof_rise(poly, roof: RoofSpec) -> float:
    if roof.type == "flat":
        return 0.0
    import math

    c = np.asarray(poly.minimum_rotated_rectangle.exterior.coords)[:4]
    l1, l2 = np.linalg.norm(c[1] - c[0]), np.linalg.norm(c[2] - c[1])
    across = min(l1, l2) if roof.ridge == "long" else max(l1, l2)
    k = 0.5 if roof.type == "gable" else 1.0
    return min(math.tan(math.radians(roof.pitch_deg)) * across * k, roof.max_rise_m)


def roof_for(poly, tags: dict, prof: dict) -> RoofSpec:
    shape = tags.get("roof:shape")
    r = prof["roof"]
    rect = poly.minimum_rotated_rectangle
    c = np.asarray(rect.exterior.coords)[:4]
    short = min(np.linalg.norm(c[1] - c[0]), np.linalg.norm(c[2] - c[1]))
    rectangularity = poly.area / max(rect.area, 1e-9)
    if shape in ("flat",):
        return RoofSpec("flat")
    if shape in ("gabled", "gable"):
        return RoofSpec("gable", r["default"].get("pitch_deg", 45), r["default"].get("ridge", "long"))
    if (short > r["flat_if_short_side_over_m"] or rectangularity < r["flat_if_rectangularity_under"]
            or poly.area > r["flat_if_area_over_m2"]):
        return RoofSpec("flat")
    d = r["default"]
    return RoofSpec(d["type"], d.get("pitch_deg", 45), d.get("ridge", "long"))


def to_gltf(m: trimesh.Trimesh) -> trimesh.Trimesh:
    v = m.vertices
    g = trimesh.Trimesh(vertices=np.column_stack([v[:, 0], v[:, 2], -v[:, 1]]), faces=m.faces, process=False)
    g.visual = m.visual
    return g


def run(inputs: PipelineInputs, out_dir: Path) -> None:
    prof = load_profile(out_dir)
    osm = OSM(inputs.osm_path, inputs.local_crs)
    clip = box(*inputs.local_bounds).buffer(40)
    scene = trimesh.Scene()
    mats = {
        "wall": trimesh.visual.material.PBRMaterial(name="wall", baseColorFactor=[150, 92, 70, 255], roughnessFactor=0.9),
    }
    assets, stats = [], {"roof": {}, "height_from": {}, "failed": 0}
    for f in osm.buildings():
        if not f.geom.intersects(clip):
            continue
        h, src, is_eave = height_of(f.tags, prof, f.osm_id)
        polys = f.geom.geoms if isinstance(f.geom, MultiPolygon) else [f.geom]
        parts = []
        for p in polys:
            if p.area <= 1.0:
                continue
            roof = roof_for(p, f.tags, prof)
            top = h + roof_rise(p, roof) if is_eave else h
            try:
                parts.append(make_building(BuildingSpec(p, top, roof)))
            except Exception:  # noqa: BLE001 - fall back to a prism, but count it
                stats["failed"] += 1
                parts.append(make_building(BuildingSpec(p, top, RoofSpec("flat"))))
            stats["roof"][roof.type] = stats["roof"].get(roof.type, 0) + 1
        if not parts:
            continue
        stats["height_from"][src] = stats["height_from"].get(src, 0) + 1
        m = to_gltf(trimesh.util.concatenate(parts))
        m.visual = trimesh.visual.TextureVisuals(uv=m.visual.uv, material=mats["wall"])
        name = f"building:{f.osm_id}"
        scene.add_geometry(m, node_name=name, geom_name=name)
        assets.append({"node": name, "kind": "building", "source": f"osm:{f.osm_id}", "height_m": round(h, 2)})
    scene.export(out_dir / "pack.glb")
    (out_dir / "manifest.json").write_text(
        json.dumps({"pipeline": "parametric", "profile": prof.get("name"), "task": inputs.task_id, "stats": stats, "assets": assets}, indent=1),
        encoding="utf-8",
    )
    print(f"parametric[{prof.get('name')}]: {len(assets)} buildings, roofs {stats['roof']}, heights {stats['height_from']}, fallbacks {stats['failed']}")
