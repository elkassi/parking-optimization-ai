import io
import json
import math
from pathlib import Path
from zipfile import ZipFile

import ezdxf
import pytest
from pypdf import PdfReader
from shapely.geometry import Polygon
from shapely.ops import unary_union
from streamlit.testing.v1 import AppTest

from parking.cad import load_plan
from parking.exports import VALIDATION, results_zip
from parking.models import Settings
from parking.optimize import analyse

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "exemples" / "01_plan_test_m.dxf"


def run(**settings):
    options = Settings(**settings)
    return analyse(load_plan(DEMO.name, DEMO.read_bytes(), options), options)


@pytest.fixture(scope="module")
def garage():
    return run()


def test_automatic_angles_and_objectives(garage):
    assert {x["angle_deg"] for x in garage.trials} == {45, 60, 90}
    assert all(x["meilleure_capacite"] > 0 for x in garage.trials)
    a, b, c, d = garage.layouts
    assert [x.profile for x in garage.layouts] == list("ABCD")
    assert a.count == max(t["meilleure_capacite"] for t in garage.trials)
    assert b.circulation > a.circulation
    assert c.walk < a.walk
    assert d.score >= max(a.score, b.score, c.score)
    for layout in garage.layouts:
        assert layout.count >= math.ceil(.90 * a.count)
        assert 0 <= layout.circulation <= 100
        assert layout.residual.area == pytest.approx(sum(garage.residual_areas(layout).values()))
        spaces = unary_union([x.shape for x in layout.spaces])
        taken = unary_union([spaces, layout.road.area, layout.walkway])
        assert taken.intersection(garage.usable).area + layout.residual.area == pytest.approx(garage.usable.area)
        assert taken.intersection(layout.residual).area < 1e-6
        calculated = (40 * layout.count / a.count + .25 * layout.circulation
                      + 250 / (10 + layout.walk) + 10 * spaces.area / garage.usable.area)
        assert layout.score == pytest.approx(calculated)


@pytest.mark.parametrize("angle", [45, 60])
def test_rectangular_vehicle_fits_angled_stalls(angle):
    result = run(angle=angle, variants=1)
    layout = result.layouts[0]
    assert layout.count > layout.pmr
    for space in layout.spaces:
        if space.accessible:
            assert space.angle == 90
            continue
        assert space.angle == angle
        # The outer corner touches the aisle. The two back corners are a full width apart.
        _, front, back, other_back, _ = list(space.shape.exterior.coords)
        opposite = (front[0]+other_back[0]-back[0], front[1]+other_back[1]-back[1])
        rectangle = Polygon([front, back, other_back, opposite])
        assert math.dist(front, back) == pytest.approx(space.depth)
        assert math.dist(back, other_back) == pytest.approx(space.width)
        assert rectangle.area == pytest.approx(space.width * space.depth)
        assert space.shape.buffer(1e-6).covers(rectangle)


def test_zero_pmr_does_not_invent_an_accessibility_score():
    result = run(min_pmr=0)
    assert {x.profile for x in result.layouts} == {"A", "B", "D"}
    assert all(x.walk is None and not x.pmr and 0 <= x.score <= 100 for x in result.layouts)
    assert any("objectif C" in line for line in result.notes)


def test_bundle_matches_results(garage):
    with ZipFile(io.BytesIO(results_zip(garage))) as archive:
        data = json.loads(archive.read("indicateurs.json"))
        assert data["essais_angles"] == list(garage.trials)
        report = PdfReader(io.BytesIO(archive.read("Resultat attendu - Projet 13.pdf")))
        assert len(report.pages) == 5
        assert all(VALIDATION in page.extract_text() for page in report.pages)
        for layout, variant in zip(garage.layouts, data["variantes"], strict=True):
            assert variant["indicateurs"] == garage.indicators(layout)
            doc = ezdxf.read(io.StringIO(archive.read(layout.id+".dxf").decode()))
            assert not doc.audit().errors
            assert doc.modelspace().query('LWPOLYLINE[layer=="R_RESIDUEL"]')
            assert len(doc.modelspace().query('LWPOLYLINE[layer=="R_PLACE_PMR"]')) == layout.pmr
            assert len(doc.modelspace().query('LWPOLYLINE[layer=="R_PLACE_STD"]')) == layout.count - layout.pmr


def test_assistant_changes_the_actual_study():
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=120).run()
    assert not app.exception
    state = app.session_state
    for prompt, profile in [
        ("Améliorer la circulation des véhicules", "B"),
        ("Maximiser le nombre de places", "A"),
        ("Ajouter 3 places réservées aux PMR", "C"),
    ]:
        app.chat_input[0].set_value(prompt).run()
        assert not app.exception
        assert state["profile"] == profile
    assert state["pmr"] == 5 and state["result"].settings.min_pmr == 5
    assert all(item.pmr >= 5 for item in state["result"].layouts)
    app.chat_input[0].set_value("Comparer les trois meilleures implantations").run()
    assert not app.exception
    assert state["compare_count"] == 3
    assert state["section"] == "Comparaison"
    assert state["profile"] == max(state["result"].layouts, key=lambda x: x.score).profile
    previous = state["last_inputs"]
    app.chat_input[0].set_value("Prévoir 20 places PMR").run()
    assert not app.exception
    assert state["last_inputs"] == previous and state["pmr"] == 5
    assert "Aucun plan" in state["chat_history"][-1][1]


def test_vision_demo_via_interface():
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=120).run()
    app.selectbox[0].select("Démo OpenCV · 38 × 26 m").run()
    assert not app.exception
    study = app.session_state["result"]
    assert study.settings.vision and len(study.layouts) == 4
    assert sum(feature.inferred for feature in study.plan.features) == 12
    assert study.plan.of_kind("rampe")
    with ZipFile(io.BytesIO(app.session_state["bundle"])) as archive:
        exported = json.loads(archive.read("indicateurs.json"))
        assert exported["plan"]["fichier"] == "plan_vision.dxf"
        assert len(exported["plan"]["hypotheses_opencv"]) == 12
