<a href="https://github.com/ashfaqizop/spartan3d"><img src="assets/readme/header.svg" width="100%" alt="Spartan3D: prompt or map in, game-ready world out. Open, self-improving, 3D as code."></a>

<p align="center">
<a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-C0172A?style=for-the-badge" alt="License: Apache-2.0"></a>
<a href="docs/ROADMAP.md"><img src="https://img.shields.io/badge/status-phase_1-F4E9CF?style=for-the-badge&amp;labelColor=0B0E14" alt="Status: phase 1"></a>
<img src="https://img.shields.io/badge/output-glTF_%2B_Godot_4-16B57F?style=for-the-badge" alt="Output: glTF + Godot 4">
<img src="https://img.shields.io/badge/compute-100%25_free-FF3B4E?style=for-the-badge" alt="Compute: 100% free">
<a href="https://github.com/ashfaqizop/spartan3d/stargazers"><img src="https://img.shields.io/github/stars/ashfaqizop/spartan3d?style=for-the-badge&amp;logo=github&amp;color=F5B83D" alt="Stars"></a>
</p>

<img src="assets/readme/divider.svg" width="100%" alt="">

## ⚔️ What is Spartan3D?

Give it **one prompt** or a raw **OpenStreetMap `.pbf`**, walk away for a few hours, and come back to a **complete, game-ready world pack**: buildings, roads, props and materials that match the real place, with clean meshes, real UVs, LODs and colliders, ready to drop into your engine.

It researches the place on its own using maps, street photos and the web, then plans, generates, critiques its own work and assembles everything.

<b>Built for game devs and vibe coders</b> who are tired of losing hundreds of hours to hunting free assets, modelling by hand, or burning tokens on fragile prompt pipelines.

<img src="assets/readme/divider.svg" width="100%" alt="">

## 🧱 3D as code

<img src="assets/readme/card-code.svg" width="100%" alt="The model writes a shape program; the compiler builds a clean, game-ready building step by step.">

Most AI 3D tools output dense, lumpy meshes with poor UVs and lighting baked into the textures, which aren't usable in a game. Spartan3D's model **writes programs** in its own shape language instead. Headless Blender compiles them, so every structured asset comes out with:

- clean topology,
- proper UVs,
- LOD0 to LOD3,
- convex colliders,
- real-world dimensions.

Organic and hero assets (trees, statues, odd props) go through the best open image-to-3D models, followed by automatic retopology and re-texturing.

<img src="assets/readme/divider.svg" width="100%" alt="">

## 🔁 The pipeline

<img src="assets/readme/card-pipeline.svg" width="100%" alt="Ground, plan, generate, critic (fail loops back to generate), assemble. Every verdict becomes training data.">

| Stage | What happens |
|---|---|
| **Ground** | Reads OSM, Overture, elevation data, Mapillary street photos and web images. Builds a *region profile*: building types, storey heights, materials, signs and street furniture. |
| **Plan** | A reasoning LLM writes the world plan, a style bible (palette, wear, texel density, polygon budgets) and the asset graph. |
| **Generate** | The shape-program writer, image-to-3D models and a tileable PBR material generator, chosen per asset. |
| **Critic** | Renders 8 views of each asset and checks the hard rules (mesh, UVs, budget, scale). A vision model compares the result to real photos. **FAIL → retry with reasons.** |
| **Assemble** | Places assets on the layout, adds infill, builds LODs and instancing, and exports glTF 2.0 and a Godot 4 pack with full provenance. |

**The flywheel:** every pass and every failure becomes training data. The program writer and the critic are retrained on free compute, so Spartan3D improves over time.

<img src="assets/readme/divider.svg" width="100%" alt="">

## 🧠 The stack

| Role | Models |
|---|---|
| Reasoning and planning | Gemma 4 / Qwen3 |
| **Shape-program writer** *(our model)* | Qwen-Coder base → SFT → GRPO with critic reward |
| **Vision critic** *(our model)* | Qwen-VL base → preference fine-tune |
| Seeing the world | Florence-2 · Grounding DINO · SAM 2 · Depth Anything V2 · MoGe · SigLIP 2 |
| Images and materials | Qwen-Image (+ our PBR LoRA) · SDXL |
| Image-to-3D (hero assets) | Hunyuan3D 2.1 · TRELLIS · Step1X-3D |
| Mesh cleanup | MeshAnything V2 · xatlas · meshoptimizer · CoACD |
| Compiler and renderer | Blender 4.x headless |

Every component can be swapped out. A swap only happens when **WorldBench** shows an improvement. Details: [docs/MODELS.md](docs/MODELS.md)

<img src="assets/readme/divider.svg" width="100%" alt="">

## 📏 WorldBench

**WorldBench** is an open benchmark that scores generated worlds against **measured ground truth**, not against how good they look.

The first task is a canal block in **Amsterdam's Jordaan**. It is scored against **3D BAG**, which has open, measured LoD2.2 models of every Dutch building, and against Mapillary street photos.

```bash
python -m worldbench fetch                 # OSM + 3D BAG ground truth
python -m worldbench gt                    # 320 buildings, 26k LoD2.2 triangles
python -m worldbench run --pipeline extrude   # score the no-AI baseline: 0.681
```

The scores cover:

- **Hard checks:** mesh validity, UVs, polygon budget, scale.
- **Accuracy:** footprint IoU, height error, roof shape.
- **Visual fidelity** and **critic quality**.
- **Style consistency**.

The no-AI `extrude` baseline is the floor that every model has to beat. Full spec: [docs/WORLDBENCH.md](docs/WORLDBENCH.md)

<img src="assets/readme/divider.svg" width="100%" alt="">

## 🗺️ Roadmap

| | Phase | Goal |
|---|---|---|
| ✅ | **0: Foundations** | WorldBench (3D BAG + Mapillary + Godot), Blender tools, free-compute job queue |
| 🔨 | **1: Baseline agent** | Off-the-shelf models with no training, to get the first score |
| ⏳ | **2: Shape language** | DSL, Blender compiler, synthetic data factory |
| ⏳ | **3: Critic** | VLM fine-tuned to judge game assets |
| ⏳ | **4: Program writer** | SFT, then GRPO with critic reward |
| ⏳ | **5: Full packs** | One-shot district pack from a `.pbf` |
| ⏳ | **6+: Flywheel** | Self-improvement loop, more regions, interiors, characters |

Full roadmap: [docs/ROADMAP.md](docs/ROADMAP.md) · Critic: [docs/CRITIC.md](docs/CRITIC.md) · Architecture: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · Free compute: [docs/COMPUTE.md](docs/COMPUTE.md)

<img src="assets/readme/divider.svg" width="100%" alt="">

## 🤝 Contributing

Spartan3D is at a very early stage, which is the best time to join. Useful contributions:

- WorldBench tasks for new regions.
- Shape-language kit parts (windows, doors, roofs).
- Critic labels.
- Free GPU or TPU hours.

Open an issue and say hi.

<sub>The core stays on Apache- and MIT-licensed bases. Optional plugins (Hunyuan3D, FLUX.1-dev) keep their own terms, and those terms are recorded in every pack's manifest. Map data © OpenStreetMap contributors (ODbL). Ground truth: 3D BAG (CC BY 4.0).</sub>

<img src="assets/readme/footer.svg" width="100%" alt="Spartan3D: build worlds, not asset lists. Apache-2.0.">
