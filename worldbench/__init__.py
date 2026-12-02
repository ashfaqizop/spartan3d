"""WorldBench: fixed benchmark for generated game worlds."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TASKS_DIR = Path(__file__).resolve().parent / "tasks"
DATA_DIR = ROOT / "data"
RUNS_DIR = ROOT / "runs"
RESULTS_DIR = Path(__file__).resolve().parent / "results"
USER_AGENT = "spartan3d-worldbench/0.1 (+https://github.com/ashfaqizop/spartan3d)"
