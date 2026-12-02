"""WorldBench CLI.

  python -m worldbench fetch  [--task ID|all] [--force]
  python -m worldbench gt     [--task ID|all]
  python -m worldbench run    --pipeline NAME [--task ID|all]
  python -m worldbench score  --pipeline NAME [--task ID|all]
"""

from __future__ import annotations

import argparse
import sys

from .task import Task


def _tasks(arg: str) -> list[Task]:
    ids = Task.all_ids() if arg == "all" else [arg]
    return [Task.load(i) for i in ids]


def main(argv: list[str] | None = None) -> int:
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="worldbench")
    p.add_argument("cmd", choices=["fetch", "gt", "run", "score"])
    p.add_argument("--task", default="all")
    p.add_argument("--pipeline")
    p.add_argument("--force", action="store_true")
    a = p.parse_args(argv)

    for task in _tasks(a.task):
        print(f"== {task.id}")
        if a.cmd == "fetch":
            from .fetch import fetch_all
            fetch_all(task, a.force)
        elif a.cmd == "gt":
            from .gt import build_gt
            build_gt(task)
        elif a.cmd in ("run", "score"):
            if not a.pipeline:
                p.error("--pipeline is required")
            from .runner import run_pipeline, score_run
            if a.cmd == "run":
                run_pipeline(a.pipeline, task)
            score_run(a.pipeline, task)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
