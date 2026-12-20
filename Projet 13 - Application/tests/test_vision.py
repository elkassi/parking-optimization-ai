from collections import Counter
import io
import math
from pathlib import Path

import ezdxf
import pytest

from parking.cad import load_plan, physical_obstacles
from parking.models import Settings
from parking.optimize import analyse


from shapely.geometry import box
from evaluer_vision import (
    ObjetAnnote,
    comparer_avec_et_sans_detection,
    evaluer_detections,
)


EXAMPLE = Path(__file__).resolve().parents[1] / "exemples" / "plan_vision.dxf"


def sample(settings):
    return load_plan(EXAMPLE.name, EXAMPLE.read_bytes(), settings)


def test_vision_is_optional_and_explains_its_suggestions():
    baseline = sample(Settings())
    assert not any(item.inferred for item in baseline.features)
    assert set(baseline.unclassified_layers) == {"S_01", "S_02", "S_03", "S_04"}
    plan = sample(Settings(vision=True))
    assert not plan.unclassified_layers
    assert [f for f in plan.features if not f.inferred] == list(baseline.features)
    assert len(plan.of_kind("rampe")) == 1
    assert Counter(f.kind for f in plan.features if f.inferred) == {
        "mur": 7, "poteau": 3, "porte": 1, "escalier": 1,
    }
    assert plan.of_kind("porte")[0].geometry.area == pytest.approx(math.pi * 0.9**2 / 4, rel=0.015)
    assert any("OpenCV" in message and "12" in message for message in plan.warnings)


def test_explicit_layer_choices_take_priority():
    plan = sample(Settings(vision=True, layer_overrides={"S_02": "exclusion", "S_04": "ignore"}))
    assert not plan.of_kind("poteau", "porte")
    assert len(plan.of_kind("exclusion")) == 3
    assert all(not item.inferred for item in plan.of_kind("exclusion"))


def test_ambiguous_symbols_stay_unclassified_and_coordinates_scale_to_metres():
    doc = ezdxf.new("R2010", units=ezdxf.units.CM)
    model = doc.modelspace()
    for layer in ("A_EMPRISE", "L_1", "L_2", "L_3", "L_4"):
        doc.layers.add(layer)
    model.add_lwpolyline([(0, 0), (3000, 0), (3000, 2000), (0, 2000)], close=True,
                         dxfattribs={"layer": "A_EMPRISE"})
    # No treads, no paired door leaf, and a circle beyond the plot.
    model.add_lwpolyline([(100, 100), (550, 100), (550, 220), (100, 220)], close=True,
                         dxfattribs={"layer": "L_1"})
    model.add_arc((900, 900), 90, 0, 90, dxfattribs={"layer": "L_2"})
    model.add_circle((5000, 4000), 25, dxfattribs={"layer": "L_3"})
    model.add_lwpolyline([(10, 20), (510, 520), (495, 535), (-5, 35)], close=True,
                         dxfattribs={"layer": "L_4"}).translate(1600, 500, 0)
    data = io.StringIO()
    doc.write(data)
    plan = load_plan("formes.dxf", data.getvalue().encode("utf8"), Settings(vision=True))
    assert plan.unclassified_layers == {"L_1": 1, "L_2": 1, "L_3": 1}
    assert [f.kind for f in plan.features if f.inferred] == ["mur"]


def test_suggested_obstacles_are_respected_in_every_variant():
    settings = Settings(vision=True, variants=4, min_pmr=2)
    plan = sample(settings)
    result = analyse(plan, settings)
    assert [layout.profile for layout in result.layouts] == ["A", "B", "C", "D"]
    obstacles = physical_obstacles(plan)
    for layout in result.layouts:
        assert layout.pmr >= 2
        assert layout.road.area.intersection(obstacles).area <= 1e-6
        assert all(space.shape.distance(obstacles) >= settings.clearance - 0.001 for space in layout.spaces)



def test_evaluation_plan_vision_ground_truth():
    rapport = comparer_avec_et_sans_detection()
    assert rapport["comparaison_modes"]["sans_detection"]["objets_inferes"] == 0
    assert rapport["comparaison_modes"]["avec_detection"]["objets_inferes"] == 12
    eval_res = rapport["evaluation"]
    assert eval_res["total"]["correctes"] == 12
    assert eval_res["total"]["erronees"] == 0
    assert eval_res["total"]["manquees"] == 0
    assert eval_res["par_classe"]["mur"]["correctes"] == 7
    assert eval_res["par_classe"]["poteau"]["correctes"] == 3
    assert eval_res["par_classe"]["escalier"]["correctes"] == 1
    assert eval_res["par_classe"]["porte"]["correctes"] == 1


def test_evaluation_doublon_et_omission():
    verite = [
        ObjetAnnote(id="GT_P1", classe="poteau", geometry=box(0.0, 0.0, 0.6, 0.6)),
        ObjetAnnote(id="GT_P2", classe="poteau", geometry=box(5.0, 5.0, 5.6, 5.6)),
    ]
    # Deux prédictions superposées sur GT_P1 (doublon) et aucune sur GT_P2 (omission)
    predictions = [
        ObjetAnnote(id="PRED_1", classe="poteau", geometry=box(0.0, 0.0, 0.6, 0.6)),
        ObjetAnnote(id="PRED_2", classe="poteau", geometry=box(0.05, 0.05, 0.65, 0.65)),
    ]
    res = evaluer_detections(predictions, verite, seuil_iou=0.50, classes=("poteau",))
    stats = res["par_classe"]["poteau"]
    assert stats["correctes"] == 1
    assert stats["erronees"] == 1
    assert stats["manquees"] == 1