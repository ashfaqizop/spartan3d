"""Backends: `local` (subprocess) and `kaggle` (kernel push -> poll -> pull output).

Kaggle jobs clone the public repo at the job's exact commit, install it, run
`cmd` with SPARTAN_OUT=/kaggle/working/out, and the output folder is pulled
back to queue/out/<id>/ when the kernel finishes. No secrets are sent.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import ROOT, Job, ledger_add

REPO_URL = "https://github.com/ashfaqizop/spartan3d.git"
KAGGLE_USER = os.environ.get("KAGGLE_USERNAME", "ashfaqizop")


def _kaggle() -> list[str]:
    exe = Path(sys.executable).with_name("kaggle.exe" if os.name == "nt" else "kaggle")
    return [str(exe)] if exe.exists() else ["kaggle"]


# ------------------------------------------------------------------ local

def run_local(job: Job) -> tuple[str, str]:
    env = dict(os.environ, SPARTAN_OUT=str(job.out_dir), PYTHONIOENCODING="utf-8")
    t0 = time.time()
    with (job.out_dir / "log.txt").open("w", encoding="utf-8") as log:
        r = subprocess.run(job.cmd, shell=True, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
    ledger_add(job, "local", (time.time() - t0) / 3600)
    return ("done", "") if r.returncode == 0 else ("failed", f"exit {r.returncode}")


# ------------------------------------------------------------------ kaggle

RUNNER = '''import os, subprocess, sys, time, json
t0 = time.time()
OUT = "/kaggle/working/out"
os.makedirs(OUT, exist_ok=True)
def sh(c):
    print("+", c, flush=True)
    subprocess.run(c, shell=True, check=True)
sh("git clone --filter=blob:none {repo} /kaggle/tmp/s3d && cd /kaggle/tmp/s3d && git checkout -q {ref}")
sh("pip install -q -e /kaggle/tmp/s3d {pip}")
env = dict(os.environ, SPARTAN_OUT=OUT, PYTHONIOENCODING="utf-8")
r = subprocess.run({cmd!r}, shell=True, cwd="/kaggle/tmp/s3d", env=env)
json.dump({{"returncode": r.returncode, "wall_s": time.time() - t0}}, open(OUT + "/_job.json", "w"))
sys.exit(r.returncode)
'''


def kaggle_push(job: Job) -> None:
    slug = f"s3d-{job.id}"[:50]
    kdir = job.out_dir.parent / f"_kernel_{job.id}"
    shutil.rmtree(kdir, ignore_errors=True)
    kdir.mkdir(parents=True)
    (kdir / "run.py").write_text(
        RUNNER.format(repo=REPO_URL, ref=job.git_ref, pip=" ".join(job.pip), cmd=job.cmd), encoding="utf-8"
    )
    meta = {
        "id": f"{KAGGLE_USER}/{slug}",
        "title": slug,
        "code_file": "run.py",
        "language": "python",
        "kernel_type": "script",
        "is_private": True,
        "enable_gpu": job.accelerator not in ("none",) and not job.accelerator.lower().startswith("tpu"),
        "enable_tpu": job.accelerator.lower().startswith("tpu"),
        "enable_internet": True,
        "dataset_sources": list(job.datasets),
        "competition_sources": [],
        "kernel_sources": [],
    }
    (kdir / "kernel-metadata.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    cmd = _kaggle() + ["kernels", "push", "-p", str(kdir)]
    if job.accelerator != "none":
        cmd += ["--accelerator", job.accelerator]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or "error" in (r.stdout + r.stderr).lower():
        raise RuntimeError(f"kaggle push failed: {r.stdout}\n{r.stderr}")
    job.remote = {"backend": "kaggle", "kernel": meta["id"], "pushed_at": time.time()}


def kaggle_status(job: Job) -> str:
    r = subprocess.run(_kaggle() + ["kernels", "status", job.remote["kernel"]], capture_output=True, text=True, encoding="utf-8", errors="replace")
    s = (r.stdout + r.stderr).lower()
    for key in ("complete", "error", "cancel", "running", "queued"):
        if key in s:
            return key
    return "unknown"


def kaggle_collect(job: Job, status: str) -> tuple[str, str]:
    dst = job.out_dir
    subprocess.run(_kaggle() + ["kernels", "output", job.remote["kernel"], "-p", str(dst), "-o"],
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
    meta_p = next(iter(dst.rglob("_job.json")), None)
    wall = json.loads(meta_p.read_text())["wall_s"] if meta_p else time.time() - job.remote["pushed_at"]
    ledger_add(job, "kaggle", wall / 3600)
    if status == "complete" and meta_p and json.loads(meta_p.read_text())["returncode"] == 0:
        return "done", ""
    return "failed", f"kaggle status {status}"
