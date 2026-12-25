"""Regression checks for a gated garage with an internal column."""

import io
import json
from pathlib import Path
from zipfile import ZipFile

import ezdxf
import pytest
from shapely.geometry import LineString, box, shape
from shapely.ops import unary_union

from parking.cad import load_plan, physical_obstacles
from parking.exports import results_zip
from parking.models import Feature, Plan, Settings
from parking.optimize import AREA_EPS, LENGTH_EPS, analyse
from parking.samples import MOROCCO


def garage(length=38, gate_width=6, column_x=8):
    gates = tuple(
        Feature(
            f"V{i}",
            "V",
            "acces_vehicule",
            LineString([(16 - gate_width / 2, y), (16 + gate_width / 2, y)]),
        )
        for i, y in enumerate((0, length))
    )
    pedestrian = Feature(
        "P", "P", "acces_pieton", LineString([(25, length), (27, length)])
    )
    column = Feature("O", "O", "poteau", box(column_x, 15, column_x + 1, 17))
    return Plan(
        "garage.dxf", "m", box(0, 0, 32, length), (*gates, pedestrian, column), {}, ()
    )


@pytest.fixture(scope="module")
def connected():
    return analyse(garage(), Settings(angle=90, variants=1))


def test_connected_aisles_improve_capacity_with_same_pmr_requirement(connected):
    settings = connected.settings
    single = analyse(connected.plan, settings.model_copy(update={"multi_aisle": False}))
    before, after = single.layouts[0], connected.layouts[0]
    assert before.road.aisle_count == 1 and not before.road.connectors
    assert before.road.axis.geom_type == "LineString"
    assert after.count > before.count
    assert after.pmr >= settings.min_pmr == 2
    assert after.road.aisle_count == 2
    assert not after.road.inferred
    assert (
        after.walkway.distance(connected.plan.of_kind("acces_pieton")[0].geometry)
        < LENGTH_EPS
    )
    for space in after.spaces:
        if space.accessible:
            assert space.strip.distance(after.walkway) < LENGTH_EPS


def test_full_width_junctions_link_gates_and_serve_bays(connected):
    layout = connected.layouts[0]
    road = layout.road
    half = connected.settings.aisle_width / 2
    obstacles = physical_obstacles(connected.plan)
    (feeder,) = road.connectors
    for gate in connected.plan.of_kind("acces_vehicule"):
        assert feeder.distance(gate.geometry.centroid) < LENGTH_EPS
    for lane in road.aisles:
        assert lane.crosses(feeder)
        assert any(
            abs(space.aisle_contact.distance(lane) - half) < LENGTH_EPS
            for space in layout.spaces
        )
    strips = unary_union(
        [a.buffer(half, cap_style="flat") for a in (*road.aisles, feeder)]
    )
    assert road.area.symmetric_difference(strips).area < AREA_EPS
    assert road.area.geom_type == "Polygon" and connected.plan.boundary.covers(
        road.area
    )
    assert road.area.disjoint(obstacles)
    for space in layout.spaces:
        assert space.shape.intersection(road.area).area <= AREA_EPS
        assert (
            space.shape.distance(obstacles) >= connected.settings.clearance - LENGTH_EPS
        )


def test_connected_axes_round_trip_in_zip(connected):
    layout = connected.layouts[0]
    with ZipFile(io.BytesIO(results_zip(connected))) as results:
        data = json.loads(results.read("indicateurs.json"))["variantes"][0]
        doc = ezdxf.read(io.StringIO(results.read(f"{layout.id}.dxf").decode("utf-8")))
    assert data["indicateurs"]["nb_allees"] == layout.road.aisle_count
    assert shape(data["axe_voie"]).equals(layout.road.axis)
    for key, layer, axes in (
        ("axes_allees", "R_AXE", layout.road.aisles),
        ("axes_liaison", "R_LIAISON", layout.road.connectors),
    ):
        lines = [
            LineString(e.get_points("xy"))
            for e in doc.modelspace().query("LWPOLYLINE")
            if e.dxf.layer == layer
        ]
        assert len(lines) == len(axes) == len(data[key])
        for axis in axes:
            assert any(shape(item).equals(axis) for item in data[key])
            assert any(axis.hausdorff_distance(line) < LENGTH_EPS for line in lines)


def test_tight_site_keeps_one_aisle():
    result = analyse(garage(length=24), Settings(angle=90, variants=1))
    road = result.layouts[0].road
    assert road.aisle_count == 1 and not road.connectors
    assert not road.inferred


@pytest.mark.parametrize("options", [{"gate_width": 5.5}, {"column_x": 16}])
def test_declared_gates_are_not_bypassed_when_infeasible(options):
    result = analyse(garage(**options), Settings(angle=90, variants=1))
    assert not result.layouts


@pytest.mark.parametrize("name, way", [(name, way) for _, name, way, _ in MOROCCO])
def test_mapped_sites_keep_their_origin_when_renamed(name, way):
    src = Path(__file__).resolve().parents[1] / "exemples" / "maroc" / name
    plan = load_plan("renamed.dxf", src.read_bytes(), Settings())
    assert str(way) in plan.attribution and "OpenStreetMap" in plan.attribution
    assert not plan.of_kind("acces_vehicule", "acces_pieton")
    assert plan.source_units == "m" and plan.boundary.is_valid


def test_missing_profile_retries_at_same_capacity_floor(monkeypatch):
    from parking import optimize

    solve = optimize._solve

    def limited(candidates, conflicts, settings, profile="A", *args, **kwargs):
        if profile != "A":
            return None, "UNKNOWN"
        return solve(candidates, conflicts, settings, profile, *args, **kwargs)

    monkeypatch.setattr(optimize, "_solve", limited)
    result = analyse(garage(), Settings(angle=90))
    assert len(result.layouts) == 4
    footprints = set()
    for layout in result.layouts:
        assert layout.count >= 0.9 * result.layouts[0].count
        assert layout.pmr >= result.settings.min_pmr
        footprints.add(frozenset(x.shape.normalize().wkb for x in layout.spaces))
    assert len(footprints) == 4
