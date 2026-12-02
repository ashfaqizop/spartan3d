"""Minimal OSM (Overpass JSON with `out geom`) reader -> local metric geometry."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import LineString, Polygon
from shapely.ops import polygonize, unary_union


@dataclass
class Feature:
    osm_id: str
    tags: dict
    geom: object  # shapely geometry in local (east, north) metres
    extra: dict = field(default_factory=dict)


def parse_length_m(v: str | None) -> float | None:
    if not v:
        return None
    m = re.match(r"^\s*([0-9]+(?:[.,][0-9]+)?)\s*(m|ft|')?\s*$", v)
    if not m:
        return None
    x = float(m.group(1).replace(",", "."))
    return x * 0.3048 if m.group(2) in ("ft", "'") else x


class OSM:
    def __init__(self, path: Path, local_crs: str):
        self.elements = json.loads(Path(path).read_text(encoding="utf-8"))["elements"]
        self._t = Transformer.from_crs(4326, local_crs, always_xy=True)

    def _pts(self, geometry: list[dict]) -> list[tuple[float, float]]:
        xs, ys = self._t.transform([g["lon"] for g in geometry], [g["lat"] for g in geometry])
        return list(zip(xs, ys))

    def areas(self, pred) -> list[Feature]:
        """Closed ways + multipolygon relations whose tags satisfy pred(tags)."""
        out = []
        for e in self.elements:
            tags = e.get("tags", {})
            if not pred(tags):
                continue
            if e["type"] == "way" and e.get("geometry") and e["nodes"][0] == e["nodes"][-1] and len(e["nodes"]) >= 4:
                poly = Polygon(self._pts(e["geometry"])).buffer(0)
                if not poly.is_empty:
                    out.append(Feature(f"w{e['id']}", tags, poly))
            elif e["type"] == "relation" and tags.get("type") == "multipolygon":
                outer, inner = [], []
                for m in e.get("members", []):
                    if m["type"] == "way" and m.get("geometry"):
                        line = LineString(self._pts(m["geometry"]))
                        (inner if m.get("role") == "inner" else outer).append(line)
                if not outer:
                    continue
                shell = unary_union(list(polygonize(unary_union(outer))))
                holes = unary_union(list(polygonize(unary_union(inner)))) if inner else None
                geom = shell.difference(holes) if holes is not None else shell
                if not geom.is_empty:
                    out.append(Feature(f"r{e['id']}", tags, geom.buffer(0)))
        return out

    def buildings(self) -> list[Feature]:
        return self.areas(lambda t: t.get("building") not in (None, "no"))

    def lines(self, pred) -> list[Feature]:
        out = []
        for e in self.elements:
            tags = e.get("tags", {})
            if e["type"] == "way" and e.get("geometry") and pred(tags):
                out.append(Feature(f"w{e['id']}", tags, LineString(self._pts(e["geometry"]))))
        return out

    def nodes(self, pred) -> list[Feature]:
        from shapely.geometry import Point

        out = []
        for e in self.elements:
            tags = e.get("tags", {})
            if e["type"] == "node" and tags and pred(tags):
                x, y = self._t.transform(e["lon"], e["lat"])
                out.append(Feature(f"n{e['id']}", tags, Point(x, y)))
        return out
