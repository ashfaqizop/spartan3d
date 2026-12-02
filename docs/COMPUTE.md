# Free compute plan

Spartan3D is trained and run only on free compute, over a long time. Every job must therefore:
- **survive being stopped at any moment,**
- keep its state in the cloud, never on the machine running it.

## Sources

| Source | Budget | Use |
|---|---|---|
| Kaggle | about 30 GPU-h/week (2× T4 or P100), about 20 TPU-h/week, 12 h sessions | Weekly training cycles, generation runs, WorldBench |
| Google TPU Research Cloud (TRC) | Free TPU v4/v5 pods for about 30 days, renewable, by application | Main SFT and GRPO runs |
| Colab free | Short T4 sessions | Evaluation and debugging |
| Lightning AI free tier | Monthly GPU credits | Overflow |
| Hugging Face ZeroGPU Spaces | Shared GPU, per request | Public demo |
| Local PC (CPU, 8 GB RAM) | Always on | Orchestrator, job queue, Blender compile of small programs, dataset bookkeeping |

## Rules

1. **Checkpoints go to the HF Hub** (private repos), every N steps and on SIGTERM. Every trainer resumes from `latest`.
2. **Datasets are sharded** (WebDataset or Parquet) on the HF Hub and streamed, never copied whole.
3. **Job queue:**
   - Jobs are JSON specs in `queue/`.
   - A backend adapter (`kaggle`, `colab`, `trc`, `local`) claims a job, runs it, and pushes the outputs and a result record.
   - Idempotent: a job that is run twice gives the same result.
4. **Budget tracker** logs GPU-hours used per source each week, so we never hit a limit mid-run.
5. **Secrets come only from environment variables** (`HF_TOKEN`, `KAGGLE_*`, `MAPILLARY_TOKEN`) and are never written to files or notebooks.

## Model sizing on a T4 (16 GB)

| Model | Fits? |
|---|---|
| QLoRA training of a 7–8B model | Yes (Unsloth) |
| QLoRA training of 14B | Tight; use 2× T4 or TPU |
| Inference of a 32B model at 4-bit | Across 2× T4 |
| Hunyuan3D 2.1 shape generation | About 10 GB: yes |
| Hunyuan3D 2.1 PBR paint | About 21 GB: no. Use TRC/other, or the lighter repaint path |

## Using the job queue

```bash
python -m spartan3d.jobs submit jobs/smoke-gpu.json   # pins the current commit (push first!)
python -m spartan3d.jobs tick                         # start pending jobs / poll running ones
python -m spartan3d.jobs status
python -m spartan3d.jobs budget                       # GPU-hours used this ISO week per pool
```

Kaggle jobs:
1. clone the **public** repo at the pinned commit;
2. `pip install -e` it;
3. run `cmd` with `SPARTAN_OUT=/kaggle/working/out`.

`tick` downloads the outputs to `queue/out/<id>/`. No secrets are sent to Kaggle. Set `accelerator` to `NvidiaTeslaT4` (2× T4) or `TpuV5E8`.

