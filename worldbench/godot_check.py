"""Hard check: does the pack import and instantiate in Godot 4 (headless)?

Creates a throwaway Godot project, copies pack.glb in, runs the importer, then
loads the scene with a tiny GDScript that reports mesh/node counts as JSON.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from . import ROOT

CHECK_GD = """extends SceneTree
func _init():
\tvar res = load("res://pack.glb")
\tif res == null:
\t\tprint("S3D_RESULT " + JSON.stringify({"ok": false, "why": "load failed"}))
\t\tquit(1)
\t\treturn
\tvar root = res.instantiate()
\tvar meshes = 0
\tvar tris = 0
\tvar stack = [root]
\twhile stack.size() > 0:
\t\tvar n = stack.pop_back()
\t\tif n is MeshInstance3D and n.mesh != null:
\t\t\tmeshes += 1
\t\t\tfor s in n.mesh.get_surface_count():
\t\t\t\tvar arr = n.mesh.surface_get_arrays(s)
\t\t\t\tvar idx = arr[Mesh.ARRAY_INDEX]
\t\t\t\ttris += (idx.size() if idx != null else arr[Mesh.ARRAY_VERTEX].size()) / 3
\t\tfor c in n.get_children():
\t\t\tstack.append(c)
\tprint("S3D_RESULT " + JSON.stringify({"ok": true, "meshes": meshes, "tris": tris}))
\troot.free()
\tquit(0)
"""


def godot_exe() -> Path:
    env = os.environ.get("SPARTAN_GODOT")
    if env:
        return Path(env)
    for p in sorted((ROOT / ".tools").glob("godot-4*"), reverse=True):
        for exe in p.glob("*console.exe"):
            return exe
        for exe in p.glob("Godot*"):
            if exe.is_file():
                return exe
    raise FileNotFoundError("Godot 4 not found: set SPARTAN_GODOT or unpack into .tools/godot-4.x/")


def check_pack(glb: Path, timeout: int = 600) -> dict:
    exe = godot_exe()
    with tempfile.TemporaryDirectory(prefix="s3d_godot_") as tmp:
        proj = Path(tmp)
        (proj / "project.godot").write_text('config_version=5\n[application]\nconfig/name="s3d_check"\n', encoding="utf-8")
        shutil.copy(glb, proj / "pack.glb")
        (proj / "check.gd").write_text(CHECK_GD, encoding="utf-8")
        base = [str(exe), "--headless", "--path", str(proj)]
        imp = subprocess.run(base + ["--import"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
        run = subprocess.run(base + ["--script", "res://check.gd"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    log = imp.stdout + imp.stderr + run.stdout + run.stderr
    m = re.search(r"S3D_RESULT (\{.*\})", log)
    res = json.loads(m.group(1)) if m else {"ok": False, "why": "no result line"}
    errors = [l.strip() for l in log.splitlines() if l.strip().startswith(("ERROR", "SCRIPT ERROR"))]
    res["errors"] = errors[:20]
    res["ok"] = bool(res.get("ok")) and run.returncode == 0 and not errors
    res["godot"] = exe.parent.name
    return res


if __name__ == "__main__":
    import sys

    print(json.dumps(check_pack(Path(sys.argv[1])), indent=1))
