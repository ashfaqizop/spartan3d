"""GPU job: describe street photos with a VLM -> photos.jsonl (one JSON answer per photo).

  python -m spartan3d.grounding.vlm_photos --images <dir with *.jpg + meta.json> [--model ...] [--limit N]

Runs on Kaggle 2x T4 (fp16, device_map=auto). Writes to $SPARTAN_OUT.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import time
from pathlib import Path

PROMPT = """You are a surveyor documenting the buildings in this street photo for a 3D reconstruction.
Look only at what is clearly visible. Answer with ONE JSON object and nothing else, using exactly these keys:

{
  "buildings_visible": <integer, number of distinct building facades you can see>,
  "storeys_typical": <integer, most common number of above-ground storeys of the visible buildings, counting the ground floor>,
  "storeys_min": <integer>,
  "storeys_max": <integer>,
  "roof_shapes": <list from ["gable", "hip", "flat", "mansard", "shed", "not_visible"]>,
  "roof_pitch": <one of "steep", "medium", "low", "flat", "not_visible">,
  "gable_types": <list from ["triangular", "bell", "neck", "step", "spout", "cornice", "none"]>,
  "facade_materials": <list from ["brick", "plaster", "stone", "wood", "glass", "concrete", "metal"]>,
  "facade_colours": <list of up to 4 simple colour words>,
  "window_style": <one of "sash_tall", "casement", "modern_large", "shopfront", "mixed">,
  "windows_per_floor_per_facade": <integer, typical>,
  "ground_floor_use": <one of "shops", "residential", "mixed", "other">,
  "street_furniture": <list of objects seen, e.g. "street_lamp", "bicycle", "bench", "bollard", "tree", "bin", "sign", "bike_rack", "parked_car", "canal_railing">,
  "street_surface": <one of "brick", "asphalt", "cobble", "concrete", "other">,
  "confidence": <number 0-1>
}"""


def parse_json(text: str):
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--images", required=True)
    ap.add_argument("--model", default="Qwen/Qwen2.5-VL-7B-Instruct")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--max-side", type=int, default=896)
    a = ap.parse_args()

    import torch
    from PIL import Image
    from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration

    out_dir = Path(os.environ.get("SPARTAN_OUT", "."))
    out_dir.mkdir(parents=True, exist_ok=True)
    src = Path(a.images)
    meta_p = next(src.rglob("meta.json"))
    meta = json.loads(meta_p.read_text(encoding="utf-8"))["images"]
    if a.limit:
        meta = meta[: a.limit]

    t0 = time.time()
    model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
        a.model, torch_dtype=torch.float16, device_map="auto", attn_implementation="sdpa"
    )
    proc = AutoProcessor.from_pretrained(a.model, min_pixels=256 * 28 * 28, max_pixels=a.max_side * a.max_side)
    print(f"loaded {a.model} in {time.time() - t0:.0f}s", flush=True)

    ok = 0
    with (out_dir / "photos.jsonl").open("w", encoding="utf-8") as f:
        for k, m in enumerate(meta):
            img_p = next(src.rglob(f"{m['id']}.jpg"))
            img = Image.open(img_p).convert("RGB")
            msgs = [{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": PROMPT}]}]
            text = proc.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
            inputs = proc(text=[text], images=[img], return_tensors="pt").to(model.device)
            with torch.inference_mode():
                ids = model.generate(**inputs, max_new_tokens=400, do_sample=False)
            ans = proc.batch_decode(ids[:, inputs["input_ids"].shape[1]:], skip_special_tokens=True)[0]
            js = parse_json(ans)
            ok += js is not None
            f.write(json.dumps({"id": m["id"], "x": m["x"], "y": m["y"], "heading": m["heading"], "answer": js, "raw": None if js else ans}) + "\n")
            f.flush()
            print(f"{k + 1}/{len(meta)} parsed={js is not None} ({time.time() - t0:.0f}s)", flush=True)
    json.dump({"model": a.model, "photos": len(meta), "parsed": ok, "wall_s": time.time() - t0},
              open(out_dir / "vlm_summary.json", "w"), indent=1)


if __name__ == "__main__":
    main()
