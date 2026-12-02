"""Job queue CLI.

  python -m spartan3d.jobs submit jobs/smoke-gpu.json
  python -m spartan3d.jobs tick          # start pending jobs, poll running ones (run it repeatedly / on a timer)
  python -m spartan3d.jobs status
  python -m spartan3d.jobs budget
"""

from __future__ import annotations

import argparse
import json
import sys
import time

from . import BUDGETS, jobs, save, submit, used_hours, week_key, can_afford
from . import backends as B


def tick() -> None:
    # 1) poll running remote jobs
    for job in jobs("running"):
        be = job.remote.get("backend")
        if be == "kaggle":
            st = B.kaggle_status(job)
            if st in ("complete", "error", "cancel"):
                _finish(job, "kaggle", *B.kaggle_collect(job, st))
            else:
                print(f"{job.id}: kaggle {st}")
        elif be == "ssh":
            st = B.ssh_status(job)
            if st in ("complete", "error"):
                _finish(job, "ssh", *B.ssh_collect(job, st))
            else:
                print(f"{job.id}: ssh {st}")
    # 2) start pending jobs on the first affordable backend
    for job in jobs("pending"):
        for be in job.backend:
            if be == "ssh" and not B.ssh_alive():
                print(f"{job.id}: no live ssh session, trying next")
                continue
            if not can_afford(job, be):
                print(f"{job.id}: {be} over weekly budget, trying next")
                continue
            job.attempts += 1
            job.state = "running"
            job.history.append({"t": time.time(), "event": "start", "backend": be})
            save(job)
            try:
                if be == "local":
                    state, why = B.run_local(job)
                    _finish(job, "local", state, why)
                elif be == "ssh":
                    if not B.ssh_alive():
                        raise ConnectionError("no live ssh session")
                    B.ssh_start(job)
                    save(job)
                    print(f"{job.id}: started on live session {B.SSH_HOST}")
                elif be == "kaggle":
                    B.kaggle_push(job)
                    save(job)
                    print(f"{job.id}: pushed to kaggle as {job.remote['kernel']}")
                else:
                    raise ValueError(f"unknown backend {be}")
            except Exception as e:  # noqa: BLE001 - recorded and retried
                _finish(job, be, "failed", f"{type(e).__name__}: {e}")
            break
        else:
            print(f"{job.id}: no affordable backend this week")


def _finish(job, backend, state, why):
    job.history.append({"t": time.time(), "event": state, "backend": backend, "why": why})
    if state == "failed" and job.attempts < job.max_attempts:
        state = "pending"  # retry on next tick
    job.state = state
    save(job)
    print(f"{job.id}: {state}{' (' + why + ')' if why else ''} -> queue/out/{job.id}/")


def main(argv=None) -> int:
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="spartan3d.jobs")
    p.add_argument("cmd", choices=["submit", "tick", "status", "budget"])
    p.add_argument("spec", nargs="?")
    a = p.parse_args(argv)
    if a.cmd == "submit":
        job = submit(json.loads(open(a.spec, encoding="utf-8").read()))
        print(f"submitted {job.id} @ {job.git_ref[:8]}")
    elif a.cmd == "tick":
        tick()
    elif a.cmd == "status":
        for j in jobs():
            last = j.history[-1] if j.history else {}
            print(f"{j.state:8} {j.id:28} attempts={j.attempts} {last.get('backend', '')} {last.get('why', '')}")
    elif a.cmd == "budget":
        wk = week_key()
        for pool, cap in BUDGETS.items():
            print(f"{wk} {pool:12} used {used_hours(pool):6.2f} h / {cap if cap != float('inf') else '∞'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
