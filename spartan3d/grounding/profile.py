"""Aggregate per-photo VLM answers (photos.jsonl) into a Region Profile (profile.json).

Only robust statistics: medians and majority votes over photos with confident,
parseable answers. Every value records how many photos support it.
"""

from __future__ import annotations

import json
import statistics
from collections import Counter
from pathlib import Path

PITCH_DEG = {"steep": 55, "medium": 40, "low": 25}


def build_profile(photos_jsonl: Path, name: str, min_conf: float = 0.3) -> dict:
    rows = [json.loads(l) for l in Path(photos_jsonl).read_text(encoding="utf-8").splitlines() if l.strip()]
    ans = [r["answer"] for r in rows if isinstance(r.get("answer"), dict) and (r["answer"].get("confidence") or 0) >= min_conf]

    def ints(key, lo=1, hi=40):
        out = []
        for a in ans:
            try:
                v = int(a.get(key))
            except (TypeError, ValueError):
                continue
            if lo <= v <= hi:
                out.append(v)
        return out

    def votes(key, skip=("not_visible", "none")):
        c = Counter()
        for a in ans:
            v = a.get(key)
            for x in v if isinstance(v, list) else [v]:
                if isinstance(x, str) and x not in skip:
                    c[x] += 1
        return c

    storeys = ints("storeys_typical")
    roof_shapes, pitch = votes("roof_shapes"), votes("roof_pitch", skip=("not_visible", "flat"))
    prof = {"name": name, "source": "vlm_photos", "evidence": {"photos": len(rows), "usable": len(ans)}}
    if storeys:
        prof["default_levels"] = statistics.median(storeys)
        prof["evidence"]["storeys"] = {"n": len(storeys), "median": statistics.median(storeys),
                                       "p25_p75": statistics.quantiles(storeys, n=4)[::2] if len(storeys) > 3 else None}
    pitched = sum(v for k, v in roof_shapes.items() if k != "flat")
    flat = roof_shapes.get("flat", 0)
    roof = {}
    if pitched + flat:
        main = max((k for k in roof_shapes if k != "flat"), key=roof_shapes.get, default="gable")
        rtype = {"gable": "gable", "mansard": "gable", "hip": "gable", "shed": "shed"}.get(main, "gable")
        if flat > pitched:
            rtype = "flat"
        deg = PITCH_DEG.get(pitch.most_common(1)[0][0], 40) if pitch else 40
        roof["default"] = {"type": rtype, "pitch_deg": deg, "ridge": "long"}
        prof["evidence"]["roofs"] = dict(roof_shapes)
        prof["evidence"]["pitch"] = dict(pitch)
    prof["roof"] = roof
    for key in ("gable_types", "facade_materials", "facade_colours", "window_style", "ground_floor_use", "street_furniture", "street_surface"):
        c = votes(key)
        if c:
            prof.setdefault("style", {})[key] = [k for k, _ in c.most_common(6)]
            prof["evidence"][key] = dict(c.most_common(8))
    wpf = ints("windows_per_floor_per_facade", 1, 20)
    if wpf:
        prof.setdefault("style", {})["windows_per_floor"] = statistics.median(wpf)
    return prof


if __name__ == "__main__":
    import sys

    p = build_profile(Path(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else "region")
    out = Path(sys.argv[3]) if len(sys.argv) > 3 else Path("profile.json")
    out.write_text(json.dumps(p, indent=1), encoding="utf-8")
    print(json.dumps(p, indent=1))
