"""DEV ONLY (reads ground truth): how accurate are the VLM storey counts vs 3D BAG `b3_bouwlagen`?

  python tools/eval_facade_counts.py <facades.jsonl>
"""
import json
import sys
from collections import Counter

sys.path.insert(0, ".")
from spartan3d.grounding.buildings import building_evidence  # noqa: E402
from spartan3d.osm import OSM  # noqa: E402
from worldbench.task import Task  # noqa: E402

t = Task.load("eu-ams-jordaan-01")
gt = {b["id"].split(".")[-1]: b for b in json.load(open(t.data_dir / "gt.json"))["buildings"]}
osm = {f.osm_id: f.tags.get("ref:bag") for f in OSM(t.data_dir / "osm.json", t.local_crs).buildings()}
ev = building_evidence(sys.argv[1])
print(ev["stats"])
diffs = []
for b, e in ev["buildings"].items():
    g = gt.get(osm.get(b) or "")
    if g and g.get("levels"):
        diffs.append(e["levels"] - g["levels"])
c = Counter(round(d) for d in diffs)
print("buildings compared:", len(diffs), "| exact:", c[0], "| within 1:", c[0] + c[1] + c[-1], "| diff histogram:", sorted(c.items()))
