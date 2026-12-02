"""Pipelines turn task inputs into a world pack.

Contract: a pipeline module exposes `run(inputs: PipelineInputs, out_dir: Path) -> None`
and writes `out_dir/pack.glb` + `out_dir/manifest.json`.

pack.glb rules (glTF frame: x=east, y=up, z=-north, metres, local task origin):
  - one node per asset, named `<kind>:<id>` (e.g. `building:w123`, `prop:bench-7`)
  - building nodes are scored against ground truth by geometry, not by id

Pipelines get ONLY the inputs below. Reading ground-truth files is forbidden.
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PipelineInputs:
    task_id: str
    prompt: str
    osm_path: Path
    local_crs: str
    local_bounds: tuple[float, float, float, float]
    budgets: dict
    photos_path: Path | None = None  # mapillary.input.json: x/y/heading in the local frame + image path


def get(name: str):
    return importlib.import_module(f"spartan3d.pipelines.{name}")
