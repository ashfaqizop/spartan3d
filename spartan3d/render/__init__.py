"""Headless Blender rendering. Blender path: $SPARTAN_BLENDER or .tools/blender-*/blender(.exe)."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = Path(__file__).resolve().parent / "blender_views.py"


def blender_exe() -> Path:
    env = os.environ.get("SPARTAN_BLENDER")
    if env:
        return Path(env)
    for p in sorted((ROOT / ".tools").glob("blender-*"), reverse=True):
        for name in ("blender.exe", "blender"):
            if (p / name).exists():
                return p / name
    raise FileNotFoundError("Blender not found: set SPARTAN_BLENDER or unpack into .tools/")


def render_views(glb: Path, out_dir: Path, res: int = 768) -> list[Path]:
    glb, out_dir = Path(glb).resolve(), Path(out_dir).resolve()
    cmd = [str(blender_exe()), "-b", "--factory-startup", "--python", str(SCRIPT), "--", str(glb), str(out_dir), str(res)]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or "RENDERED" not in r.stdout:
        raise RuntimeError(f"blender failed ({r.returncode}):\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")
    return sorted(Path(out_dir).glob("*.png"))


if __name__ == "__main__":
    import sys

    for p in render_views(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 768):
        print(p)
