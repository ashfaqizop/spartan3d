"""Runs INSIDE Blender:  blender -b --factory-startup --python blender_views.py -- <glb> <out_dir> [res]

Renders fixed clay views of a glTF pack (Workbench engine, CPU-friendly):
  top (orthographic), and 4 aerial obliques (NE, SE, SW, NW) at 35 deg.
Camera framing is computed from the scene bounds so packs are comparable.
"""

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1 :]
glb, out_dir = Path(argv[0]), Path(argv[1])
res = int(argv[2]) if len(argv) > 2 else 768
out_dir.mkdir(parents=True, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(glb))
clay = bpy.data.materials.new("clay")
clay.diffuse_color = (0.82, 0.79, 0.74, 1)
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
if not meshes:
    raise SystemExit("no meshes")
for o in meshes:  # clay override: views compare form, not texture
    o.data.materials.clear()
    o.data.materials.append(clay)

lo = Vector((1e18, 1e18, 1e18))
hi = -lo
for o in meshes:
    for c in o.bound_box:
        w = o.matrix_world @ Vector(c)
        lo = Vector(map(min, lo, w))
        hi = Vector(map(max, hi, w))
centre = (lo + hi) / 2
size = max(hi.x - lo.x, hi.y - lo.y)

# ground plane
bpy.ops.mesh.primitive_plane_add(size=size * 1.6, location=(centre.x, centre.y, lo.z - 0.02))

sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sc.render.resolution_x = sc.render.resolution_y = res
sc.render.film_transparent = False
sh = sc.display.shading
sh.light = "STUDIO"
sh.show_cavity = True
sh.cavity_type = "BOTH"
sh.show_shadows = True
sh.shadow_intensity = 0.55
sc.display.shadow_focus = 0.2
world = bpy.data.worlds.new("w")
world.color = (0.045, 0.05, 0.065)
sc.world = world
plane = bpy.context.active_object
pmat = bpy.data.materials.new("ground")
pmat.diffuse_color = (0.16, 0.17, 0.19, 1)
plane.data.materials.append(pmat)
sh.color_type = "MATERIAL"
sc.render.image_settings.file_format = "PNG"

cam_data = bpy.data.cameras.new("cam")
cam = bpy.data.objects.new("cam", cam_data)
sc.collection.objects.link(cam)
sc.camera = cam


def look_at(obj, target):
    d = target - obj.location
    obj.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


views = {"top": None, "ne": 45, "se": 135, "sw": 225, "nw": 315}
for name, az in views.items():
    if az is None:
        cam_data.type = "ORTHO"
        cam_data.ortho_scale = size * 1.05
        cam.location = centre + Vector((0, 0, size * 2))
        cam.rotation_euler = (0, 0, 0)
    else:
        cam_data.type = "PERSP"
        cam_data.lens = 50
        el = math.radians(35)
        dist = size * 1.55
        a = math.radians(az)
        cam.location = centre + Vector((math.sin(a) * math.cos(el), math.cos(a) * math.cos(el), math.sin(el))) * dist
        look_at(cam, centre)
    cam_data.clip_end = size * 10
    sc.render.filepath = str(out_dir / f"{name}.png")
    bpy.ops.render.render(write_still=True)
print("RENDERED", len(views), "views ->", out_dir)
