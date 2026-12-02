"""Free-compute job queue.

A job is a JSON spec. It is idempotent and safe to retry: it must resume from
its own checkpoints (HF Hub) and write results only to $SPARTAN_OUT.

    {
      "id": "smoke-gpu",                     # unique, [a-z0-9-]
      "cmd": "python -m spartan3d.jobs.smoke",
      "backend": ["kaggle", "local"],        # preference order
      "accelerator": "NvidiaTeslaT4",        # kaggle: NvidiaTeslaT4 | TpuV5E8 | none
      "est_hours": 0.1,                      # used by the budget check
      "max_attempts": 3,
      "git_ref": "HEAD",                     # commit the remote clones (resolved at submit time)
      "pip": [],                             # extra pip packages for the remote
      "datasets": ["user/slug"]              # kaggle datasets mounted read-only at /kaggle/input/<slug>
    }

State lives in queue/{pending,running,done,failed}/<id>.json (git-ignored);
outputs in queue/out/<id>/; GPU-hours in queue/ledger.jsonl.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QDIR = ROOT / "queue"
STATES = ("pending", "running", "done", "failed")

# weekly free quotas in accelerator-hours (conservative; Kaggle shows the live number)
BUDGETS = {"kaggle:gpu": 30.0, "kaggle:tpu": 20.0, "local:cpu": float("inf")}


@dataclass
class Job:
    id: str
    cmd: str
    backend: list[str] = field(default_factory=lambda: ["local"])
    accelerator: str = "none"
    est_hours: float = 0.25
    max_attempts: int = 3
    git_ref: str = "HEAD"
    pip: list[str] = field(default_factory=list)
    datasets: list[str] = field(default_factory=list)  # kaggle dataset refs mounted at /kaggle/input/<slug>/
    attempts: int = 0
    state: str = "pending"
    history: list[dict] = field(default_factory=list)
    remote: dict = field(default_factory=dict)  # backend-specific handle (e.g. kaggle kernel slug)

    def __post_init__(self):
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,40}", self.id):
            raise ValueError(f"bad job id {self.id!r}: use [a-z0-9-], 2-41 chars")

    @property
    def out_dir(self) -> Path:
        d = QDIR / "out" / self.id
        d.mkdir(parents=True, exist_ok=True)
        return d

    def pool(self, backend: str) -> str:
        if backend in ("kaggle", "ssh"):  # an ssh session is a Kaggle session: same quota
            return "kaggle:tpu" if self.accelerator.lower().startswith("tpu") else ("kaggle:gpu" if self.accelerator != "none" else "kaggle:cpu")
        return f"{backend}:cpu"


def _path(state: str, job_id: str) -> Path:
    return QDIR / state / f"{job_id}.json"


def save(job: Job) -> None:
    for s in STATES:
        p = _path(s, job.id)
        if p.exists() and s != job.state:
            p.unlink()
    p = _path(job.state, job.id)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(asdict(job), indent=1), encoding="utf-8")


def load(job_id: str) -> Job:
    for s in STATES:
        p = _path(s, job_id)
        if p.exists():
            return Job(**json.loads(p.read_text(encoding="utf-8")))
    raise KeyError(job_id)


def jobs(state: str | None = None) -> list[Job]:
    out = []
    for s in [state] if state else STATES:
        for p in sorted((QDIR / s).glob("*.json")):
            out.append(Job(**json.loads(p.read_text(encoding="utf-8"))))
    return out


def resolve_ref(ref: str) -> str:
    return subprocess.check_output(["git", "rev-parse", ref], cwd=ROOT, text=True).strip()


def submit(spec: dict) -> Job:
    job = Job(**spec)
    try:
        existing = load(job.id)
        if existing.state in ("pending", "running"):
            raise ValueError(f"job {job.id} is already {existing.state}")
    except KeyError:
        pass
    job.git_ref = resolve_ref(job.git_ref)
    job.state, job.attempts, job.history = "pending", 0, []
    save(job)
    return job


# ------------------------------------------------------------------ budget

def week_key(t: dt.datetime | None = None) -> str:
    y, w, _ = (t or dt.datetime.now(dt.timezone.utc)).isocalendar()
    return f"{y}-W{w:02d}"


def ledger_add(job: Job, backend: str, hours: float) -> None:
    QDIR.mkdir(exist_ok=True)
    with (QDIR / "ledger.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"week": week_key(), "pool": job.pool(backend), "job": job.id, "hours": round(hours, 4)}) + "\n")


def used_hours(pool: str, week: str | None = None) -> float:
    p = QDIR / "ledger.jsonl"
    if not p.exists():
        return 0.0
    week = week or week_key()
    return sum(r["hours"] for r in map(json.loads, p.read_text(encoding="utf-8").splitlines()) if r["week"] == week and r["pool"] == pool)


def can_afford(job: Job, backend: str) -> bool:
    pool = job.pool(backend)
    return used_hours(pool) + job.est_hours <= BUDGETS.get(pool, float("inf"))
