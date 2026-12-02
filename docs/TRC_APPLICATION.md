# Google TPU Research Cloud: application draft

Apply at https://sites.research.google/trc/ using your own Google account. Copy and adapt the text below.

**Project name:** Spartan3D: an open, self-improving 3D world model for game development

**Summary (short):**
Spartan3D is an open-source (Apache-2.0) system that turns a text prompt or OpenStreetMap data into complete, game-ready 3D environments. Instead of generating dense, unusable meshes, a language model writes programs in a procedural shape language that compile to clean, UV-mapped, LOD-ready assets. A vision-language critic renders each asset, compares it to real street-level photos, and drives regeneration. We will use TPUs to:
1. fine-tune an open code model (7–14B) on synthetic and self-generated shape programs, then improve it with reinforcement learning (GRPO) using the critic as the reward;
2. fine-tune an open VLM critic on preference data.

**Why it matters:**
Indie developers and hobbyists spend hundreds of hours finding or modelling 3D assets. Current AI 3D tools produce meshes that are not usable in a game engine. We are also publishing **WorldBench**, an open benchmark that scores generated worlds against measured ground truth (3D BAG building models and Mapillary street photos). It will help the research community evaluate 3D generation for real use.

**Planned TPU usage:**
- JAX/MaxText fine-tuning of Qwen-family code models (SFT, then GRPO).
- VLM critic training.
- Batched evaluation.
- Checkpoints and datasets will be published on Hugging Face under open licences.

**Outputs:**
- Open weights.
- Open dataset of synthetic shape programs.
- WorldBench benchmark and leaderboard.
- Technical write-up.

**Links:**
- GitHub: https://github.com/ashfaqizop/spartan3d *(once created)*
