# Spartan3D architecture

```
prompt / .pbf
   │
   ▼
1. GROUNDING ─ OSM · Overture · DEM · Mapillary · SearXNG ─► Region Profile
   │
   ▼
2. PLANNER (reasoning LLM) ─► World Plan + Style Bible + Asset Graph
   │
   ▼
3. GENERATORS (routed per asset)
   ├─ Shape-program writer ─► Spartan shape language ─► Blender compiler
   ├─ Image→3D ─► retopo / UV / LOD
   └─ PBR material generator
   │
   ▼
4. CRITIC ─ 8-view render · reference + style comparison · hard checks
   │   PASS ─► asset library        FAIL + reasons ─► back to 3 (max N)
   ▼
5. ASSEMBLER ─ layout · infill · LOD · colliders ─► glTF / Godot pack + manifest

Every critic verdict ─► preference store ─► training (critic, program writer)
```

## 1. Grounding → Region Profile

Inputs:
- OSM `.pbf`: roads, buildings, landuse, POIs and tags.
- Overture Maps: building footprints and heights.
- Copernicus GLO-30: elevation.
- Mapillary: street-level photos.
- SearXNG: web reference images.

Vision models turn the photos into structured facts:
- Florence-2 and Grounding DINO for detection.
- SAM 2 for segmentation.
- Depth Anything V2 and MoGe for metric depth.

The **Region Profile** records the place's building typologies, storey heights, facade rhythm, roof shapes, materials and colours, signage, street-furniture inventory, vegetation and road markings. Every fact cites its source image or tag.

## 2. Planner

A reasoning LLM turns the request and the Region Profile into three outputs:
- **World Plan**: tiles, districts, the asset inventory with counts, and placement rules.
- **Style Bible**: palette, wear level, texel density, polygon budgets and LOD tiers. These keep the whole pack looking consistent.
- **Asset Graph**: the assets and their dependencies, for example a door kit used by a facade kit used by a building type. Each asset node is routed to a generator.

## 3. Generators

### Shape language (the core)

Shape programs are written in a Python DSL that runs inside Blender (`bpy`) and only uses whitelisted operations:
- footprint extrusion,
- floor and bay splitting (shape-grammar style),
- profiles and sweeps, arrays,
- boolean cut-outs,
- parametric kit parts (windows, doors, cornices, balconies, shop fronts, railings),
- material slots by semantic name.

The compiler guarantees:
- closed manifolds where required,
- UVs via xatlas or procedural box/cylinder mapping at the Style Bible's texel density,
- LOD0–LOD3 via meshoptimizer,
- convex colliders via CoACD,
- real-world metres.

### Image→3D path

Used for assets that programs can't describe well. Steps:
1. Concept image (Qwen-Image).
2. Mesh from image (Hunyuan3D 2.1 / TRELLIS).
3. Part split.
4. Artist-like retopology (MeshAnything V2 / BPT).
5. Re-UV, then PBR repaint.
6. LODs.

### Materials

A tileable PBR generator: a fine-tuned image LoRA, followed by intrinsic decomposition into albedo, normal, roughness and AO maps.

## 4. Critic

The critic is **hard-minded by design**: rejection is the default, there is no top grade, and every verdict lists improvements. See [CRITIC.md](CRITIC.md).

For each asset:
- Render 8 views plus a clay view and a UV-checker view.
- Hard checks:
  - polygon budget,
  - non-manifold edges,
  - UV overlap and stretch,
  - scale against the Region Profile,
  - texel density.
- Soft checks:
  - SigLIP similarity to the reference photos,
  - a fine-tuned VLM verdict with reasons.

The output is `PASS` or `FAIL` plus a structured critique, which becomes the next prompt for the generator.

## 5. Assembler

Steps:
1. Place assets on the OSM layout.
2. Run infill rules (Region Profile density).
3. Merge per tile and build instancing tables.
4. Export glTF 2.0 (KTX2 textures) plus a Godot 4 scene pack with a `manifest.json` (provenance, licences, sources).

## Learning loop

Each run writes `(prompt, program, renders, critic verdict, fixes)` tuples to the preference store. Training then proceeds in this order:

1. **Synthetic SFT:** the procedural data factory generates program↔render pairs to teach the language.
2. **Rejection-sampling SFT** on programs the critic passed.
3. **GRPO** with reward = hard checks × critic score × reference similarity.
4. **Critic refresh** on human-labelled disagreements.

WorldBench must improve before a new checkpoint is promoted.

## Repo layout (planned)

```
spartan3d/        core package: grounding, planner, generators, critic, assembler
spartan3d/shape/  shape language + Blender compiler
worldbench/       benchmark tasks, metrics, runner
train/            SFT / GRPO / critic training (resumable, preemption-safe)
tools/            job queue for free-compute backends
docs/
```
