"""GPU job: per-building facade questions on red-line crops -> facades.jsonl.

  python -m spartan3d.grounding.vlm_facades --crops <dir with *.jpg + meta.json> [--model ...]

No example values in the prompt (they anchor small VLMs); the model must state how it counted.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

from .vlm_photos import parse_json

PROMPT = """This image is a crop of a street photo. Two vertical RED lines mark one TARGET building.
Look only at the facade between the red lines.

Answer with one JSON object with exactly these keys:
- "facade_visible": "full" if the target facade is visible from the street up to its top (roof edge or gable top), "partial" if its top or most of it is cut off or blocked, "none" if there is no building facade between the lines (trees, vehicles, open street, sky).
- "method": one short sentence saying what you counted, e.g. which rows of windows you see from bottom to top.
- "storeys": the number of floors of the target building including the ground floor and not counting windows inside the roof. Use null unless facade_visible is "full".
- "roof_floor": true if there are windows inside the roof or gable above the top floor, false if not, null if not visible.
- "roof": "gable", "flat", "mansard", "other" or "not_visible".
- "ground_floor": "shop", "residential", "other" or "not_visible".
Output only the JSON."""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--crops", required=True)
    ap.add_argument("--model", default="Qwen/Qwen2.5-VL-7B-Instruct")
    ap.add_argument("--max-side", type=int, default=1024)
    a = ap.parse_args()

    import torch
    from PIL import Image
    from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration

    out_dir = Path(os.environ.get("SPARTAN_OUT", "."))
    out_dir.mkdir(parents=True, exist_ok=True)
    src = Path(a.crops)
    meta = json.loads(next(src.rglob("meta.json")).read_text(encoding="utf-8"))["crops"]
    t0 = time.time()
    model = Qwen2_5_VLForConditionalGeneration.from_pretrained(a.model, torch_dtype=torch.float16, device_map="auto", attn_implementation="sdpa")
    proc = AutoProcessor.from_pretrained(a.model, min_pixels=256 * 28 * 28, max_pixels=a.max_side * a.max_side)
    print(f"loaded {a.model} in {time.time() - t0:.0f}s", flush=True)
    ok = 0
    with (out_dir / "facades.jsonl").open("w", encoding="utf-8") as f:
        for k, m in enumerate(meta):
            img = Image.open(next(src.rglob(f"{m['crop']}.jpg"))).convert("RGB")
            msgs = [{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": PROMPT}]}]
            text = proc.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
            inputs = proc(text=[text], images=[img], return_tensors="pt").to(model.device)
            with torch.inference_mode():
                ids = model.generate(**inputs, max_new_tokens=200, do_sample=False)
            ans = proc.batch_decode(ids[:, inputs["input_ids"].shape[1]:], skip_special_tokens=True)[0]
            js = parse_json(ans)
            ok += js is not None
            f.write(json.dumps({**m, "answer": js, "raw": None if js else ans}) + "\n")
            f.flush()
            print(f"{k + 1}/{len(meta)} parsed={js is not None} ({time.time() - t0:.0f}s)", flush=True)
    json.dump({"model": a.model, "crops": len(meta), "parsed": ok, "wall_s": time.time() - t0}, open(out_dir / "vlm_summary.json", "w"), indent=1)


if __name__ == "__main__":
    main()
