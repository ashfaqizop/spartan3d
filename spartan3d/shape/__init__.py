"""Spartan shape kernel: exact, watertight, UV-mapped building geometry from footprints.

Pure Python (shapely + trimesh) so it runs anywhere: locally, on Kaggle, inside the scorer.
Frame: local ENU metres (x=east, y=north, z=up); convert to glTF at export.
"""

from .building import BuildingSpec, RoofSpec, make_building

__all__ = ["BuildingSpec", "RoofSpec", "make_building"]
