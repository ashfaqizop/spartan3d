"""Runs INSIDE Blender:
  blender -b --factory-startup --python blender_depth.py -- <glb> <poses.json> <out.npz> [W H HFOV_DEG EYE_M]

Ray-casts a depth image (metres along the ray, inf = sky) for every street-level
pose {id, x, y, heading} (local frame: x=east, y=north; heading = compass deg,
0 = north, clockwise). Uses a BVH over all mesh triangles, so it needs no GPU.
"""

import json
import math
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index("--") + 1 :]
glb, poses_p, out_p = argv[0], argv[1], argv[2]
W = int(argv[3]) if len(argv) > 3 else 160
H = int(argv[4]) if len(argv) > 4 else 120
HFOV = math.radians(float(argv[5]) if len(argv) > 5 else 70.0)
EYE = float(argv[6]) if len(argv) > 6 else 1.6
MAX_D = 250.0

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=glb)
dg = bpy.context.evaluated_depsgraph_get()
verts, polys = [], []
for o in bpy.context.scene.objects:
    if o.type != "MESH":
        continue
    m = o.evaluated_get(dg).to_mesh()
    base = len(verts)
    mw = o.matrix_world
    verts.extend(mw @ v.co for v in m.vertices)
    polys.extend([base + i for i in p.vertices] for p in m.polygons)
    o.evaluated_get(dg).to_mesh_clear()
bvh = BVHTree.FromPolygons(verts, polys, all_triangles=False)
print("BVH", len(verts), "verts", len(polys), "polys")

poses = json.load(open(poses_p, encoding="utf-8"))
fx = (W / 2) / math.tan(HFOV / 2)
us = (np.arange(W) + 0.5 - W / 2) / fx
vs = -(np.arange(H) + 0.5 - H / 2) / fx
out = {}
for p in poses:
    h = math.radians(p["heading"])
    fwd = Vector((math.sin(h), math.cos(h), 0.0))
    right = Vector((math.cos(h), -math.sin(h), 0.0))
    up = Vector((0.0, 0.0, 1.0))
    # eye height above local ground under the camera (fallback z=0)
    o = Vector((p["x"], p["y"], 200.0))
    hit = bvh.ray_cast(o, Vector((0, 0, -1)), 400.0)
    gz = hit[0].z if hit[0] is not None and hit[0].z < 30 else 0.0
    eye = Vector((p["x"], p["y"], max(gz, 0.0) + EYE))
    d = np.full((H, W), np.inf, dtype=np.float32)
    for j, v in enumerate(vs):
        for i, u in enumerate(us):
            ray = (fwd + right * float(u) + up * float(v)).normalized()
            loc, _n, _idx, dist = bvh.ray_cast(eye, ray, MAX_D)
            if loc is not None:
                d[j, i] = dist
    out[str(p["id"])] = d
np.savez_compressed(out_p, **out)
print("DEPTH", len(out), "poses ->", out_p)
