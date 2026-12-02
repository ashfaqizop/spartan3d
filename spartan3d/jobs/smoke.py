"""Smoke job: reports the machine it ran on (GPU, RAM, Python, torch) into $SPARTAN_OUT/smoke.json."""

import json
import os
import platform
import shutil
import subprocess

info = {"python": platform.python_version(), "machine": platform.machine(), "cpus": os.cpu_count()}
if shutil.which("nvidia-smi"):
    info["gpus"] = subprocess.run(
        ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"], capture_output=True, text=True
    ).stdout.strip().splitlines()
try:
    import torch

    info["torch"] = torch.__version__
    info["cuda"] = torch.cuda.is_available()
    if info["cuda"]:
        x = torch.randn(4096, 4096, device="cuda")
        info["matmul_ok"] = bool(torch.isfinite(x @ x).all())
except ImportError:
    info["torch"] = None
try:
    import psutil

    info["ram_gb"] = round(psutil.virtual_memory().total / 2**30, 1)
except ImportError:
    pass
import spartan3d

info["spartan3d"] = spartan3d.__version__
out = os.environ.get("SPARTAN_OUT", ".")
os.makedirs(out, exist_ok=True)
json.dump(info, open(os.path.join(out, "smoke.json"), "w"), indent=1)
print(json.dumps(info, indent=1))
