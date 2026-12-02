"""Aggregate per-crop facade answers into per-building evidence for the profile.

Hard-minded: only "full" facades with an integer storey count in a sane range are used;
a building needs agreeing evidence (median of its crops) and contradictory crops
(spread > 1 storey) are dropped.
"""

from __future__ import annotations

import json
import statistics
from collections import defaultdict
from pathlib import Path


def building_evidence(facades_jsonl: Path, lo: int = 1, hi: int = 15) -> dict:
    per = defaultdict(list)
    seen = defaultdict(lambda: {"crops": 0, "full": 0, "roof_floor": []})
    for line in Path(facades_jsonl).read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        a = r.get("answer") or {}
        b = r["building"]
        seen[b]["crops"] += 1
        if a.get("facade_visible") != "full":
            continue
        seen[b]["full"] += 1
        try:
            n = int(a.get("storeys"))
        except (TypeError, ValueError):
            continue
        if lo <= n <= hi:
            per[b].append(n)
            if isinstance(a.get("roof_floor"), bool):
                seen[b]["roof_floor"].append(a["roof_floor"])
    out = {}
    for b, ns in per.items():
        if max(ns) - min(ns) > 1:
            continue  # contradictory evidence
        rf = seen[b]["roof_floor"]
        out[b] = {"levels": statistics.median(ns), "n": len(ns),
                  "roof_floor": (sum(rf) > len(rf) / 2) if rf else None}
    return {"buildings": out, "stats": {"buildings_seen": len(seen), "with_levels": len(out),
                                         "crops": sum(s["crops"] for s in seen.values()),
                                         "full": sum(s["full"] for s in seen.values())}}
