# WorldBench

WorldBench is a fixed benchmark. Every pipeline change and every checkpoint is scored with one command:

```
python -m worldbench run --pipeline <name> --tasks all
```

A change is promoted only if the **WorldBench score** improves and no hard metric gets worse.

## Task types

| Type | Input | Ground truth |
|---|---|---|
| `region` | OSM bbox (about 300 × 300 m) | **3D BAG** LoD2 building models (NL), Mapillary photos |
| `asset` | Text prompt + reference photos | Human-curated reference set |
| `style` | Prompt + style bible | Pairwise consistency across the pack |

## First region: Amsterdam

Why Amsterdam:
- Excellent OSM coverage.
- Dense Mapillary coverage.
- **3D BAG** provides open, measured LoD2 models of every Dutch building, so we have real geometric ground truth.

The first task is `eu-ams-jordaan-01`, a block in the Jordaan with canal houses, gables, shop fronts, bridges and street furniture. See `worldbench/tasks/`.

## Metrics

### Hard metrics (pass/fail per asset, reported as rates; Godot import is pack-level)

- **Valid mesh:** non-manifold edges ≤ tolerance; no degenerate faces.
- **UV quality:** no overlap outside mirrored islands; stretch < threshold.
- **Polygon and texture budget:** within the Style Bible's LOD tiers.
- **Scale:** within ±10% of Region Profile or ground-truth dimensions.
- **Engine import:** loads in Godot 4 headless without errors.

### Accuracy (region tasks)

- **Footprint IoU** against OSM and 3D BAG.
- **Height error** (m) against 3D BAG.
- **Roof-shape accuracy** against 3D BAG LoD2 roof types.
- **Visual fidelity, part A (`visual_geom`, implemented):**
  - At each held-out photo pose, depth is ray-cast through the pack and through the 3D BAG ground truth.
  - Eye height is 1.6 m and the horizontal field of view is 70°.
  - Score = 0.5 × silhouette IoU + 0.5 × depth agreement (within 15%).
  - It is geometric only, so texture tricks can't game it.
- **Visual fidelity, part B (planned):** SigLIP / DINOv2 similarity between textured renders and the real photos. It runs as a GPU job once packs carry textures.

### Quality

- **Critic score:** the frozen reference critic. It is versioned and changes only with a new benchmark version.
- **Style consistency:** pairwise embedding variance across the pack.
- **Human Elo:** blind A/B votes on rendered turntables. Run periodically, not on every change.

### Cost

- GPU-hours per pack.
- Wall-clock time.
- Retries per asset.

## Score

```
WorldBench = hard_pass_rate × (0.35·accuracy + 0.35·quality + 0.20·visual + 0.10·consistency)
```

Weights are fixed per benchmark version (`wb-v0`, `wb-v1`, …). Results are never compared across versions.

## Baselines (wb-v0: accuracy + visual_geom implemented)

| Pipeline | Task | score_partial | hard pass | footprint IoU | height (MAE) | roof acc | visual_geom | Godot |
|---|---|---|---|---|---|---|---|---|
| `extrude` (no AI) | eu-ams-jordaan-01 | **0.681** | 1.000 | 0.948 | 0.878 (0.74 m) | 0.034 | 0.787 | ✓ |
| `extrude` (no AI) | eu-ams-jordaan-01-stripped | **0.539** | 1.000 | 0.948 | 0.340 (4.13 m) | 0.034 | 0.711 | ✓ |
| `parametric` + generic prior | eu-ams-jordaan-01 | **0.852** | 1.000 | 0.948 | 0.877 (0.75 m) | 0.862 | 0.775 | ✓ |
| `parametric` + generic prior | eu-ams-jordaan-01-stripped | 0.698 | 1.000 | 0.948 | 0.322 (4.30 m) | 0.866 | 0.673 | ✓ |
| `parametric` + generic prior (eave fix) | eu-ams-jordaan-01-stripped | **0.746** | 1.000 | 0.948 | 0.482 (2.97 m) | 0.866 | 0.713 | ✓ |
| `parametric` + VLM region profile | eu-ams-jordaan-01 | 0.854 | 1.000 | 0.948 | 0.882 (0.71 m) | 0.862 | 0.778 | ✓ |
| `parametric` + VLM region profile | eu-ams-jordaan-01-stripped | 0.733 ✗ | 1.000 | 0.948 | 0.435 (3.36 m) | 0.866 | 0.704 | ✓ |

### Notes

- **Negative result: region-level VLM profile** (Qwen2.5-VL-7B, 69 street photos).
  - The model anchored on the example answers: "3 storeys" 52/69, "5 buildings visible" 42/69, confidence always 0.8–0.9.
  - Roof pitch was not visible in 38/69 photos, so its "low pitch" vote lowered the roofs.
  - Result: noise on the normal task, **−0.013 on stripped**.
  - Next: per-building facade crops (projected from pose + footprint) with counting questions; pitch from world knowledge and web research, not street photos; a larger VLM.

- **wb-v0 roof accuracy is coarse.** It only checks flat vs slanted, so any gable passes. **wb-v1** will add:
  - ridge orientation;
  - eave-height error (3D BAG `b3_h_dak_min`);
  - a per-building roof-surface distance against LoD2.2.

- **Heights in Dutch OSM are mostly imported** from official data (483 of 539 buildings carry a `height` tag), so height is nearly free on this task. The `-stripped` variant removes `height`, `building:levels` and `roof:*` tags, to test whether a model can infer them.
- **Roofs are the main gap.** 507 of 528 ground-truth buildings have slanted roofs; the flat-box baseline scores 3%.

## Implementation notes

- **RD New conversion:** 3D BAG is in RD New. Converting it needs an explicit Bessel datum shift (`worldbench.task.RD_NEW`). pyproj's default can fall back silently to a transform that is about 110 m off.
- **3D BAG paging:** the API's `limit` counts CityObjects and `offset` is 1-based, so `worldbench.fetch` pages manually and deduplicates by id.

## Street photos

`worldbench fetch` keeps the newest non-panorama Mapillary photo in each 20 m cell. The photos are split like a checkerboard:

- **`input`:** pipelines may read these, through `PipelineInputs.photos_path`.
- **`eval`:** held out and used only by the visual metric.

Pipelines never see the photos they are scored against.

## Anti-overfitting

- A **held-out split** of regions and prompts is run only at milestone checkpoints.
- Training data must never include held-out bboxes. The data pipeline checks this.
