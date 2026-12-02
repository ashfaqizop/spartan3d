# Roadmap

| Phase | Goal | Exit criterion |
|---|---|---|
| ✅ **0: Foundations** | Repo, WorldBench `wb-v0` (Amsterdam), free-compute job queue, TRC application, Kaggle/HF setup | `python -m worldbench run` scores a trivial pipeline end to end |
| **1: Baseline agent** | Off-the-shelf models, no training: grounding → plan → image→3D → critic → glTF | First WorldBench score; first 1k critic verdicts stored |
| **2: Shape language** | Spartan DSL, Blender compiler, kit-part library, synthetic data factory | A full Amsterdam block compiled from programs; ≥100k synthetic program↔render pairs |
| **3: Critic** | Fine-tune a VLM on verdicts and human labels | ≥85% agreement with human pairwise judgments on held-out data |
| **4: Program writer** | SFT on synthetic + accepted programs, then GRPO with critic reward | Beats the Phase 1 baseline on WorldBench |
| **5: Full packs** | PBR material LoRA, hero-asset cleanup path, assembler, Godot export | One-shot district pack from a `.pbf` |
| **6+: Flywheel** | Continuous self-improvement, new regions, interiors, characters, Unity/Unreal exporters | WorldBench score keeps rising |

## Phase 0 checklist

- [x] Repo, licence, architecture, model stack, WorldBench spec, compute plan
- [x] WorldBench task `eu-ams-jordaan-01`: OSM extract + 3D BAG ground truth (528 buildings, LoD2.2)
- [x] Mapillary photos: 135 street photos (newest per 20 m cell), checkerboard split 69 input / 66 held-out eval
- [x] `stripped` input variant (no height/levels/roof tags): baseline **0.441**
- [x] `worldbench` runner, hard metrics (mesh validity, UVs, budget, scale) and accuracy (IoU, height, roof)
- [x] `extrude` baseline: **0.620**
- [x] Godot 4.7.2 headless import check (pack-level hard check)
- [x] Visual metric part A: street-level depth/silhouette at held-out photo poses vs 3D BAG
- [ ] Visual metric part B: SigLIP render↔photo similarity (moved to Phase 1, needs textured packs)
- [x] Job queue: `local` + `kaggle` backends (kernel push → poll → pull), retries, weekly GPU-hour ledger; verified on Kaggle 2× T4
- [x] HF Hub private repos: `ashfqizop/spartan3d-checkpoints` (model), `ashfqizop/spartan3d-data` (dataset)
- [x] TRC application submitted
- [x] Blender 4.5.17 LTS headless (portable, `.tools/`) + `spartan3d.render` clay views (top + 4 obliques)
