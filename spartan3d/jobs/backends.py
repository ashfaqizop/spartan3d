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
env = dict(os.environ, SPARTAN_OUT=OUT, SPARTAN_INPUT="/kaggle/input", PYTHONIOENCODING="utf-8")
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


# ------------------------------------------------------------------ ssh (live Kaggle session)
# Uses an already-running interactive session reachable as `ssh $SPARTAN_SSH_HOST`
# (default alias "kaggle"). No queue, warm caches (pip, HF weights in /kaggle/tmp/hf).
# Datasets are copied from queue/datasets/<slug>/ to /kaggle/tmp/input/<slug>/ once.

SSH_HOST = os.environ.get("SPARTAN_SSH_HOST", "kaggle")
R_ROOT = "/kaggle/tmp"
SSH_OPTS = ["-o", "ConnectTimeout=20", "-o", "BatchMode=yes", "-o", "ServerAliveInterval=30"]


def _ssh(cmd: str, timeout: int = 600) -> subprocess.CompletedProcess:
    cmd = f"[ -f /root/.s3d_env ] && . /root/.s3d_env; {cmd}"
    return subprocess.run(["ssh", *SSH_OPTS, SSH_HOST, cmd], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def ssh_alive() -> bool:
    try:
        r = _ssh("nvidia-smi -L >/dev/null 2>&1 && echo S3D_OK", timeout=40)
        return "S3D_OK" in r.stdout
    except (subprocess.TimeoutExpired, OSError):
        return False


def ssh_start(job: Job) -> None:
    out = f"{R_ROOT}/jobs/{job.id}"
    setup = (
        f"set -e; mkdir -p {R_ROOT}/input {R_ROOT}/hf {out}; "
        f"[ -d {R_ROOT}/s3d/.git ] || git clone -q {REPO_URL} {R_ROOT}/s3d; "
        f"cd {R_ROOT}/s3d && git fetch -q origin && git checkout -q {job.git_ref} && "
        f"pip install -q -e . {' '.join(job.pip)}"
    )
    r = _ssh(setup, timeout=1800)
    if r.returncode != 0:
        raise RuntimeError(f"ssh setup failed: {r.stdout[-1500:]}\n{r.stderr[-1500:]}")
    for ref in job.datasets:
        slug = ref.split("/")[-1]
        local = ROOT / "queue" / "datasets" / slug
        if not local.exists():
            raise FileNotFoundError(f"dataset {ref} not staged locally at {local}")
        if "S3D_HAVE" not in _ssh(f"test -d {R_ROOT}/input/{slug} && echo S3D_HAVE", timeout=60).stdout:
            sc = subprocess.run(["scp", "-r", "-q", *SSH_OPTS, str(local), f"{SSH_HOST}:{R_ROOT}/input/{slug}"],
                                capture_output=True, text=True, timeout=3600)
            if sc.returncode != 0:
                raise RuntimeError(f"scp dataset failed: {sc.stderr[-800:]}")
    import shlex

    inner = shlex.quote(f"{job.cmd}; echo $? > {out}/_rc")  # $? / $VARS expand in the job's shell
    run = (
        f"cd {R_ROOT}/s3d && rm -f {out}/_rc; "
        f"setsid nohup env SPARTAN_OUT={out}/out SPARTAN_INPUT={R_ROOT}/input HF_HOME={R_ROOT}/hf PYTHONIOENCODING=utf-8 "
        f"bash -c {inner} > {out}/log.txt 2>&1 < /dev/null & "
        f"echo S3D_STARTED"
    )
    r = _ssh(run, timeout=120)
    if "S3D_STARTED" not in r.stdout:
        raise RuntimeError(f"ssh start failed: {r.stdout}\n{r.stderr}")
    job.remote = {"backend": "ssh", "host": SSH_HOST, "dir": out, "pushed_at": time.time()}


def ssh_status(job: Job) -> str:
    try:
        r = _ssh(f"cat {job.remote['dir']}/_rc 2>/dev/null || echo S3D_RUNNING; tail -n 2 {job.remote['dir']}/log.txt", timeout=60)
    except subprocess.TimeoutExpired:
        return "unreachable"
    if r.returncode != 0 and not r.stdout:
        return "unreachable"
    first = r.stdout.strip().splitlines()[0] if r.stdout.strip() else ""
    return "running" if first == "S3D_RUNNING" else ("complete" if first == "0" else "error")


def ssh_collect(job: Job, status: str) -> tuple[str, str]:
    dst = job.out_dir
    subprocess.run(["scp", "-r", "-q", *SSH_OPTS, f"{SSH_HOST}:{job.remote['dir']}/out", f"{SSH_HOST}:{job.remote['dir']}/log.txt", str(dst)],
                   capture_output=True, text=True, timeout=3600)
    ledger_add(job, "kaggle", (time.time() - job.remote["pushed_at"]) / 3600)  # same GPU quota as batch
    return ("done", "") if status == "complete" else ("failed", f"ssh job {status}")
