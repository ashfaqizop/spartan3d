from __future__ import annotations

import json
import subprocess
import time

from spartan3d import pipelines
from spartan3d.pipelines import PipelineInputs

from . import ROOT, RESULTS_DIR
from .metrics import load_pack, score
from .task import Task


def run_pipeline(name: str, task: Task) -> None:
    inputs = PipelineInputs(
        task_id=task.id,
        prompt=task.raw["inputs"]["prompt"],
        osm_path=task.osm_input(),
        local_crs=task.local_crs,
        local_bounds=task.local_bounds(),
        budgets=task.raw.get("budgets", {}),
        photos_path=task.photo_input(),
    )
    out = task.run_dir(name)
    t0 = time.time()
    pipelines.get(name).run(inputs, out)
    (out / "timing.json").write_text(json.dumps({"wall_s": round(time.time() - t0, 2)}), encoding="utf-8")


def _git_rev() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:
        return "unknown"


def score_run(name: str, task: Task) -> dict:
    out = task.run_dir(name)
    gt = json.loads((task.data_dir / "gt.json").read_text(encoding="utf-8"))
    from .visual import visual_score

    vis = visual_score(out / "pack.glb", task.data_dir, out)
    res = score(load_pack(out / "pack.glb"), gt, task.raw.get("budgets", {}), visual=vis.get("visual_geom"))
    res["visual_detail"] = {k: v for k, v in vis.items() if k != "per_pose"}
    try:
        from .godot_check import check_pack

        g = check_pack(out / "pack.glb")
    except FileNotFoundError as e:  # Godot not installed: report, don't fail the run
        g = {"ok": None, "why": str(e)}
    res["engine_import"] = g
    if g.get("ok") is False:  # pack-level hard check: a pack that won't import scores 0
        res["hard_pass_rate"] = 0.0
        res["score_partial"] = 0.0
    timing = out / "timing.json"
    res.update({"pipeline": name, "task": task.id, "git": _git_rev(), "time": time.strftime("%Y-%m-%dT%H:%M:%S")})
    if timing.exists():
        res["wall_s"] = json.loads(timing.read_text())["wall_s"]
    (out / "score.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    RESULTS_DIR.mkdir(exist_ok=True)
    with (RESULTS_DIR / "leaderboard.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(res) + "\n")
    d = res["accuracy_detail"]
    print(
        f"score_partial={res['score_partial']:.4f}  hard_pass={res['hard_pass_rate']:.3f}  "
        f"IoU={d['footprint_iou']:.3f}  height={d['height_score']:.3f} (MAE {d['height_mae_m_matched']} m)  "
        f"roof={d['roof_acc']:.3f}  visual={res['components']['visual']}  matched {d['matched']}/{d['gt_buildings']}  godot={res['engine_import'].get('ok')}"
    )
    return res
