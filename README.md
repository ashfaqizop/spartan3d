# Spartan3D

**An open, self-improving 3D world model for game developers.**

Give Spartan3D a prompt or an OpenStreetMap `.pbf`, walk away, and come back to a complete, game-ready world pack: buildings, roads, props and materials that are researched from the real world, generated, critiqued and assembled automatically.

> Status: **Phase 0** (foundations). Nothing usable yet. See [docs/ROADMAP.md](docs/ROADMAP.md).

## Core idea

Most AI 3D generators output dense, messy meshes that are not usable in a game. Spartan3D generates **3D as code** wherever possible:

- **Structured assets** (buildings, street furniture, vehicles, interiors) are written as programs in the Spartan shape language and compiled by headless Blender. The result has clean topology, real UVs, LODs, colliders and real-world dimensions.
- **Organic and hero assets** go through image-to-3D models, then automatic retopology, re-texturing and LOD generation.
- **A trained vision critic** renders every asset, compares it to real reference photos and the world's style bible, and sends failures back for regeneration.
- **Every pass and every failure becomes training data.** The program writer and the critic keep improving on free compute.

## Docs

- [Architecture](docs/ARCHITECTURE.md)
- [Model stack](docs/MODELS.md)
- [WorldBench](docs/WORLDBENCH.md), the benchmark that decides whether a change is an improvement
- [Free compute plan](docs/COMPUTE.md)
- [Roadmap](docs/ROADMAP.md)

## Output

The first target is **glTF 2.0 + Godot 4** packs. Unity and Unreal exporters will come later.

## License

Apache-2.0. Third-party models keep their own licences; see [docs/MODELS.md](docs/MODELS.md). Map data © OpenStreetMap contributors (ODbL).
