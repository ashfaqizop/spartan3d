# Model stack

Every component is swappable. A model is replaced only when WorldBench shows an improvement. Versions will be re-verified at the start of each phase.

| Role | Default | Alternatives | Trained by us | Licence note |
|---|---|---|---|---|
| Planner / reasoning | Gemma 4 or Qwen3 (quantised) | DeepSeek-R1 distills | Light fine-tune | Gemma terms / Apache |
| **Shape-program writer** | Qwen3-Coder / Qwen2.5-Coder 7–14B | Gemma 4 small | **SFT, then GRPO (core model)** | Apache |
| **Vision critic** | Qwen2.5-VL / Qwen3-VL 7B | — | **Preference fine-tune** | Apache |
| Detection | Florence-2, Grounding DINO | — | — | MIT / Apache |
| Segmentation | SAM 2 | — | — | Apache |
| Metric depth | Depth Anything V2, MoGe | — | — | Apache / MIT (check per size) |
| Embeddings | SigLIP 2, DINOv2 | — | — | Apache |
| Concept images | Qwen-Image (+ Edit) | FLUX.1-dev (**non-commercial**), SDXL | — | Apache |
| PBR materials | Qwen-Image / SDXL + our LoRA, then intrinsic split | MatFuse | **LoRA** | — |
| Image→3D | Hunyuan3D 2.1 (shape + PBR paint) | TRELLIS, Step1X-3D | — | Hunyuan: **excludes EU/UK/KR**, MAU cap |
| Part split | Hunyuan3D-Part / PartCrafter | SAM 2 on renders | — | check |
| Retopology | MeshAnything V2 / BPT | Instant Meshes, QuadriFlow | — | check |
| Upscale | Real-ESRGAN | — | — | BSD |

## Non-AI tools

| Role | Tools |
|---|---|
| Compile and render | Blender 4.x headless |
| UVs | xatlas |
| LODs | meshoptimizer |
| Colliders | CoACD |
| Export | glTF 2.0 + KTX2 |

## Serving and training

| Use | Tools |
|---|---|
| Inference | vLLM on GPU; llama.cpp as CPU fallback |
| GPU training | Unsloth + TRL (QLoRA on T4) |
| RL | verl |
| TPU training | MaxText / JAX |
| Checkpoints | Hugging Face Hub |

## Licence policy

- The **core** (the shape language, the program writer, the critic and WorldBench) uses only Apache- or MIT-licensed bases, so Spartan3D itself stays fully open.
- Models with restrictive terms (Hunyuan3D, FLUX.1-dev) are **optional plugins**. Their terms are recorded in each output pack's manifest.
