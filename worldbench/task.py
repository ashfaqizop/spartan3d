"""Task loading and the local metric frame.

Local frame (same as glTF): x = east, y = up, z = south (-north), metres,
origin = bbox centre on the ellipsoid (transverse Mercator, k=1).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from pyproj import Transformer

from . import DATA_DIR, RUNS_DIR, TASKS_DIR

# RD New (EPSG:28992) with the explicit Bessel->WGS84 7-parameter shift. pyproj's
# default pipeline can fall back to a ballpark transform (~100 m off) when the
# datum grids are not installed; this definition is accurate to ~1 m.
RD_NEW = (
    "+proj=sterea +lat_0=52.15616055555555 +lon_0=5.38763888888889 +k=0.9999079 "
    "+x_0=155000 +y_0=463000 +ellps=bessel "
    "+towgs84=565.417,50.3319,465.552,-0.398957,0.343988,-1.8774,4.0725 +units=m +no_defs"
)


@dataclass
class Task:
    raw: dict

    @classmethod
    def load(cls, task_id: str) -> "Task":
        return cls(json.loads((TASKS_DIR / f"{task_id}.json").read_text(encoding="utf-8")))

    @staticmethod
    def all_ids() -> list[str]:
        return sorted(p.stem for p in TASKS_DIR.glob("*.json"))

    @property
    def id(self) -> str:
        return self.raw["id"]

    @property
    def bbox(self) -> dict:
        return self.raw["bbox_wgs84"]

    @property
    def centre(self) -> tuple[float, float]:
        b = self.bbox
        return (b["west"] + b["east"]) / 2, (b["south"] + b["north"]) / 2

    @cached_property
    def local_crs(self) -> str:
        lon, lat = self.centre
        return f"+proj=tmerc +lat_0={lat} +lon_0={lon} +k=1 +x_0=0 +y_0=0 +ellps=WGS84 +towgs84=0,0,0 +units=m +no_defs"

    def to_local(self, src) -> Transformer:
        """Transformer from src CRS (EPSG int or proj string) to local (east, north) metres."""
        return Transformer.from_crs(src, self.local_crs, always_xy=True)

    @property
    def data_dir(self) -> Path:
        d = DATA_DIR / self.raw["benchmark"] / self.raw.get("data_from", self.id)
        d.mkdir(parents=True, exist_ok=True)
        return d

    def osm_input(self) -> Path:
        """OSM file the pipeline is allowed to read (variant-aware)."""
        src = self.data_dir / "osm.json"
        strip = self.raw.get("inputs", {}).get("strip_tags")
        if not strip:
            return src
        out = self.data_dir / f"osm.{self.id}.json"
        if not out.exists() or out.stat().st_mtime < src.stat().st_mtime:
            d = json.loads(src.read_text(encoding="utf-8"))
            prefixes = tuple(t[:-1] for t in strip if t.endswith("*"))
            exact = {t for t in strip if not t.endswith("*")}
            for e in d["elements"]:
                tags = e.get("tags")
                if tags:
                    e["tags"] = {k: v for k, v in tags.items() if k not in exact and not k.startswith(prefixes)}
            out.write_text(json.dumps(d), encoding="utf-8")
        return out

    def photo_input(self) -> Path | None:
        """Street photos the pipeline may read: the `input` split only (eval is held out)."""
        src = self.data_dir / "mapillary.json"
        if not src.exists():
            return None
        out = self.data_dir / "mapillary.input.json"
        d = json.loads(src.read_text(encoding="utf-8"))
        imgs = [dict(i, path=str(self.data_dir / "mapillary" / f"{i['id']}.jpg")) for i in d["images"] if i["split"] == "input"]
        out.write_text(json.dumps({"source": d["source"], "images": imgs}, indent=1), encoding="utf-8")
        return out

    def run_dir(self, pipeline: str) -> Path:
        d = RUNS_DIR / pipeline / self.id
        d.mkdir(parents=True, exist_ok=True)
        return d

    def local_bounds(self) -> tuple[float, float, float, float]:
        """(minx, miny, maxx, maxy) of the bbox in local east/north metres."""
        b = self.bbox
        t = self.to_local(4326)
        xs, ys = [], []
        for lon in (b["west"], b["east"]):
            for lat in (b["south"], b["north"]):
                x, y = t.transform(lon, lat)
                xs.append(x)
                ys.append(y)
        return min(xs), min(ys), max(xs), max(ys)
