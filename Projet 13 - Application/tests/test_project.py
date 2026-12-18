import io
import json
from pathlib import Path

import ezdxf
from pypdf import PdfReader
import pytest

from parking.cad import converter_path, load_plan, physical_obstacles
from parking.exports import VALIDATION, dxf_export, pdf_export
from parking.models import PlanError, Settings
from parking.optimize import AREA_EPS, analyse


EXAMPLES = Path(__file__).resolve().parents[1] / "exemples"
EXPECTED = json.loads((EXAMPLES / "resultats_attendus.json").read_text(encoding="utf-8"))


def read(filename, settings=Settings()):
    return load_plan(filename, (EXAMPLES / filename).read_bytes(), settings)


def test_unit_encodings_and_classification():
    baseline = read("01_plan_test_m.dxf")
    assert baseline.boundary.area == pytest.approx(748)
    classes = {"mur": 7, "poteau": 3, "porte": 2, "escalier": 1, "acces_vehicule": 2, "acces_pieton": 1}
    assert {kind: len(baseline.of_kind(kind)) for kind in classes} == classes
    door = next(feature for feature in baseline.of_kind("porte") if feature.id == "D01")
    assert door.geometry.bounds == pytest.approx((6.5, 20.7, 6.5, 21.6))
    for filename in ("02_plan_test_cm.dxf", "03_plan_test_mm.dxf"):
        scaled = read(filename)
        assert scaled.boundary.hausdorff_distance(baseline.boundary) < 0.001
        for source, converted in zip(baseline.features, scaled.features, strict=True):
            assert source.id == converted.id and source.kind == converted.kind
            assert source.geometry.hausdorff_distance(converted.geometry) < 0.001


@pytest.fixture(scope="module")
def demonstration():
    return analyse(read("01_plan_test_m.dxf"), Settings())


def test_valid_distinct_variants(demonstration):
    result = demonstration
    assert len(result.layouts) == 4
    assert max(layout.count for layout in result.layouts) >= EXPECTED["implantation_reference"]["total"] * 0.9
    footprints = set()
    obstacles = physical_obstacles(result.plan)
    for layout in result.layouts:
        assert layout.pmr >= 2
        footprints.add(frozenset(item.shape.normalize().wkb for item in layout.spaces))
        for index, space in enumerate(layout.spaces):
            assert result.plan.boundary.buffer(0.001).covers(space.shape)
            assert obstacles.distance(space.shape) >= result.settings.clearance - 0.001
            assert space.shape.intersection(layout.road.area).area <= AREA_EPS
            assert layout.road.area.buffer(0.001).covers(space.aisle_contact)
            assert all(space.shape.intersection(other.shape).area <= AREA_EPS for other in layout.spaces[:index])
            if space.accessible:
                assert space.shape.area == pytest.approx(3.3 * 5)
                assert space.strip.area == pytest.approx(0.8 * 5)
                assert space.walkway.distance(result.plan.of_kind("acces_pieton")[0].geometry) < 0.001
                assert all(space.walkway.intersection(other.shape).area <= AREA_EPS for other in layout.spaces)
    assert len(footprints) == 4


def test_export_counts_and_pdf(demonstration):
    layout = demonstration.layouts[0]
    doc = ezdxf.read(io.StringIO(dxf_export(demonstration, layout).decode("utf-8")))
    assert doc.units == 6
    assert not doc.audit().errors
    assert len(doc.modelspace().query('LWPOLYLINE[layer=="R_PLACE_PMR"]')) == layout.pmr
    assert len(doc.modelspace().query('LWPOLYLINE[layer=="R_PLACE_STD"]')) == layout.count - layout.pmr
    pdf = PdfReader(io.BytesIO(pdf_export(demonstration)))
    assert len(pdf.pages) == len(demonstration.layouts) + 1
    assert all(VALIDATION in page.extract_text() for page in pdf.pages)


def test_no_result_for_aisle_wider_than_access():
    settings = Settings(aisle_width=8)
    result = analyse(read("01_plan_test_m.dxf", settings), settings)
    assert not result.layouts
    assert result.notes


def test_unsupported_upload_is_rejected():
    with pytest.raises(PlanError):
        load_plan("plan.txt", b"not a CAD file", Settings())


@pytest.mark.skipif(not converter_path(), reason="LibreDWG absent")
def test_instructor_dwg_conversion():
    plan = read("terrain-01.dwg", Settings(units="m"))
    assert plan.boundary.area > 100
    assert any("déclarée po" in note for note in plan.warnings)
