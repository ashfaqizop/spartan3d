"""Visual metric, part A: street-level geometry agreement at held-out photo poses.

For every `eval` Mapillary pose we ray-cast depth (eye height 1.6 m, 70 deg HFOV)
through the predicted pack and through the 3D BAG LoD2.2 ground truth, then score:

  silhouette IoU : building pixels (finite depth) predicted vs ground truth
  depth agreement: pixels where both hit and |d_pred - d_gt| / d_gt < 15%, over the union

  visual_geom = mean over poses of 0.5 * IoU + 0.5 * agreement

Part B (photo-embedding similarity, SigLIP) runs as a GPU job once packs are textured.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from spartan3d.render import render_depth

DEPTH_TOL = 0.15


def eval_poses(data_dir: Path) -> list[dict]:
    p = data_dir / "mapillary.json"
    if not p.exists():
        return []
    return [i for i in json.loads(p.read_text(encoding="utf-8"))["images"] if i["split"] == "eval"]


def gt_depth(data_dir: Path, poses: list[dict]) -> dict:
    cache = data_dir / "gt_depth_eval.npz"
    src = data_dir / "gt_lod22.glb"
    if cache.exists() and cache.stat().st_mtime > max(src.stat().st_mtime, (data_dir / "mapillary.json").stat().st_mtime):
        d = np.load(cache)
        return {k: d[k] for k in d.files}
    return render_depth(src, poses, cache)


def compare(pred: dict, gt: dict) -> dict:
    ious, agrees, per = [], [], {}
    for k, g in gt.items():
        p = pred.get(k)
        if p is None:
            continue
        mg, mp = np.isfinite(g), np.isfinite(p)
        union = (mg | mp).sum()
        if union == 0:
            continue  # nothing to see from this pose in either
        both = mg & mp
        iou = both.sum() / union
        ok = both & (np.abs(np.where(both, p, 0) - np.where(both, g, 1)) / np.where(both, g, 1) < DEPTH_TOL)
        agree = ok.sum() / union
        ious.append(iou)
        agrees.append(agree)
        per[k] = {"iou": round(float(iou), 3), "agree": round(float(agree), 3)}
    if not ious:
        return {"visual_geom": None}
    iou, agree = float(np.mean(ious)), float(np.mean(agrees))
    return {
        "visual_geom": round(0.5 * iou + 0.5 * agree, 4),
        "silhouette_iou": round(iou, 4),
        "depth_agreement": round(agree, 4),
        "poses": len(ious),
        "per_pose": per,
    }


def visual_score(pack: Path, data_dir: Path, out_dir: Path) -> dict:
    poses = eval_poses(data_dir)
    if not poses:
        return {"visual_geom": None, "why": "no eval photos"}
    g = gt_depth(data_dir, poses)
    p = render_depth(pack, poses, out_dir / "depth_eval.npz")
    return compare(p, g)
