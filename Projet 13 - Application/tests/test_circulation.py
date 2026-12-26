from itertools import product
from math import ceil

import pytest
from pydantic import ValidationError
from shapely.geometry import LineString, box
from shapely.ops import unary_union

from parking.circulation import Run, _allocate
from parking.models import Feature, Plan, Settings
from parking.optimize import analyse


def test_gap_allocation_agrees_with_exhaustive_search():
    runs = [
        Run((0, 0), (1, 0), (0, 1), 13, lo, hi)
        for lo, hi in ((0, 5), (6, 12.5), (1.4, 12))
    ]

    def rank(ns):
        return (
            min([3.0] + [r.setback(n, 2.5) for r, n in zip(runs, ns) if n]),
            sum(ns),
        )

    for target in range(1, 9):
        options = (
            ns
            for ns in product(*(range(r.capacity(2.5) + 1) for r in runs))
            if target <= sum(ns) <= 8
        )
        assert rank(_allocate(runs, 2.5, target, 8, 3)) == max(map(rank, options))
    assert _allocate(runs, 2.5, 9, 9, 3) == []


@pytest.mark.parametrize("threshold", [89, 101])
def test_capacity_target_range(threshold):
    with pytest.raises(ValidationError):
        Settings(circulation_retention=threshold)


def test_large_garage_keeps_capacity_and_all_access_paths():
    plan = Plan(
        "test.dxf",
        "m",
        box(0, 0, 40, 38),
        tuple(
            Feature(str(i), "V", "acces_vehicule", LineString([(1, i), (7, i)]))
            for i in (0, 38)
        ),
        {},
        (),
    )
    s = Settings(angle=90, circulation_retention=95)
    a, b, *rest = analyse(plan, s).layouts
    assert a.road.aisles and b.road.aisles
    assert ceil(0.95 * a.count) <= b.count <= a.count
    assert b.pmr >= s.min_pmr and b.circulation > a.circulation
    shapes = [x.shape for x in b.spaces]
    spots = unary_union(shapes)
    assert abs(spots.area - sum(p.area for p in shapes)) <= 1e-6
    assert (
        spots.intersection(b.walkway).area < 1e-6
        and spots.intersection(b.road.area).area < 1e-6
    )
    assert all(
        x.shape.distance(plan.boundary.boundary) >= s.clearance - 0.001
        for x in b.spaces
    )
    assert (
        len(
            {
                frozenset(x.shape.normalize().wkb for x in v.spaces)
                for v in (a, b, *rest)
            }
        )
        == len(rest) + 2
    )


def test_narrow_ramp_reports_width_and_preserves_access():
    gate = Feature("v", "V", "acces_vehicule", LineString([(10, 0), (14, 0)]))
    p = Plan("test.dxf", "m", box(0, 0, 50, 40), (gate,), {}, ())
    result = analyse(p, Settings())
    assert not result.layouts
    assert any("4.00 m" in n and "6.00 m" in n for n in result.notes)
