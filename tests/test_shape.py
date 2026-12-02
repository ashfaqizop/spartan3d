import math

import numpy as np
import pytest
from shapely.geometry import Polygon, box

from spartan3d.shape import BuildingSpec, RoofSpec, make_building
from spartan3d.shape.building import is_closed

FOOTPRINTS = {
    "rect": box(0, 0, 6, 15),
    "rotated": Polygon([(0, 0), (5, 3), (-1, 13), (-6, 10)]),
    "L": Polygon([(0, 0), (12, 0), (12, 5), (5, 5), (5, 14), (0, 14)]),
    "courtyard": Polygon(box(0, 0, 20, 20).exterior.coords, [box(6, 6, 14, 14).exterior.coords]),
    "skewed": Polygon([(0, 0), (7, 0.6), (6.4, 16), (-0.5, 15.2), (-0.2, 8)]),
}


@pytest.mark.parametrize("name", FOOTPRINTS)
@pytest.mark.parametrize("roof", ["flat", "gable", "shed"])
def test_closed_and_sized(name, roof):
    fp = FOOTPRINTS[name]
    m = make_building(BuildingSpec(fp, 14.0, RoofSpec(roof, 50)))
    assert is_closed(m), f"{name}/{roof} not watertight"
    assert m.vertices[:, 2].min() == pytest.approx(0.0)
    assert m.vertices[:, 2].max() == pytest.approx(14.0, abs=1e-6)
    assert m.visual.uv.shape == (len(m.vertices), 2)
    assert (m.area_faces > 1e-9).all()


def test_gable_rise_and_planarity():
    m = make_building(BuildingSpec(box(0, 0, 6, 15), 14.0, RoofSpec("gable", 45)))
    up = m.face_normals[:, 2]
    slopes = up[(up > 0.05) & (up < 0.99)]
    assert len(slopes) and np.allclose(slopes, math.cos(math.radians(45)), atol=1e-6)
    # ridge along the long (y) axis at x=3
    top = m.vertices[np.isclose(m.vertices[:, 2], 14.0)]
    assert np.allclose(top[:, 0], 3.0)


def test_low_building_keeps_min_wall():
    m = make_building(BuildingSpec(box(0, 0, 10, 20), 4.0, RoofSpec("gable", 60)))
    walls_top = m.vertices[np.isclose(m.vertices[:, 0], 0.0)][:, 2].max()
    assert walls_top >= 2.5 - 1e-6
