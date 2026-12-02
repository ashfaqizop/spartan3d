"""Point the `kaggle` SSH alias at a new tunnel and test it.

  python tools/kaggle_connect.py "<pasted cell output or just the host>"

Rewrites only the `Host kaggle` block in ~/.ssh/config (key: ~/.ssh/spartan3d_kaggle,
proxy: cloudflared access ssh), then checks that the GPU answers.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

HOME = Path.home()
CFG = HOME / ".ssh" / "config"
KEY = HOME / ".ssh" / "spartan3d_kaggle"
KNOWN = HOME / ".ssh" / "known_hosts_kaggle"
CLOUDFLARED = HOME / ".deshi" / "bin" / "cloudflared.exe"


def main() -> int:
    text = " ".join(sys.argv[1:])
    hosts = re.findall(r"([a-z0-9-]+\.trycloudflare\.com)", text)
    if not hosts:
        print("no *.trycloudflare.com host found in input")
        return 1
    host = hosts[-1]
    block = (
        "Host kaggle\n"
        f"  HostName {host}\n"
        "  User root\n"
        f'  IdentityFile "{KEY}"\n'
        "  IdentitiesOnly yes\n"
        f'  ProxyCommand "{CLOUDFLARED}" access ssh --hostname %h\n'
        "  StrictHostKeyChecking accept-new\n"
        f'  UserKnownHostsFile "{KNOWN}"\n'
        "  ServerAliveInterval 30\n"
    )
    cfg = CFG.read_text(encoding="utf-8") if CFG.exists() else ""
    cfg = re.sub(r"(?ms)^Host kaggle\n(?:[ \t]+.*\n?)*", "", cfg).rstrip() + "\n\n" + block
    CFG.write_text(cfg, encoding="utf-8")
    print(f"alias kaggle -> {host}")
    r = subprocess.run(
        ["ssh", "-o", "ConnectTimeout=30", "-o", "BatchMode=yes", "kaggle",
         "nvidia-smi --query-gpu=name --format=csv,noheader | tr '\\n' ' '; echo; df -h /kaggle/tmp | tail -1"],
        capture_output=True, text=True, timeout=90,
    )
    print(r.stdout.strip() or r.stderr.strip())
    return 0 if r.returncode == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
