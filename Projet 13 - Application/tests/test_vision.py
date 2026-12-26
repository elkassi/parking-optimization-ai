from collections import Counter
import csv
import io
import json
import math
from pathlib import Path
from types import SimpleNamespace

import ezdxf
import pytest
from shapely.geometry import box

from evaluer_vision import (
    CHAMPS_CSV,
    CHAMPS_MODES_CSV,
    GT_PATH,
    ObjetAnnote,
    _resume_layouts,
    charger_verite_terrain,
    comparer_avec_et_sans_detection,
    predictions_opencv,
    evaluer_detections,
    exporter_resultats,
)
from parking.cad import load_plan, physical_obstacles
from parking.models import Settings
from parking.optimize import analyse
from parking.vision_compare import construire_vues_avant_apres

import hashlib
from parking.vision import load_shape_classifier, predict_shape_features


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



@pytest.fixture(scope="module")
def rapport_demo():
    return comparer_avec_et_sans_detection()


def test_evaluation_plan_vision_ground_truth(rapport_demo):
    rapport = rapport_demo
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


def _copier_plan_et_gt_poteau(tmp_path: Path, diametre: float) -> tuple[Path, Path]:
    """Copie plan_vision.dxf et sa vérité terrain en modifiant GT_08 dans tmp_path."""
    rayon = diametre / 2.0
    dxf_copy = tmp_path / f"plan_poteau_{diametre:.2f}m.dxf"
    gt_copy = tmp_path / f"gt_poteau_{diametre:.2f}m.json"

    doc = ezdxf.readfile(EXAMPLE)
    modifie = False
    for entity in doc.modelspace():
        if entity.dxftype() == "CIRCLE" and entity.dxf.layer == "S_02":
            cx, cy = entity.dxf.center.x, entity.dxf.center.y
            if math.isclose(cx, 14.75, abs_tol=1e-6) and math.isclose(cy, 6.0, abs_tol=1e-6):
                entity.dxf.radius = rayon
                modifie = True
                break
    assert modifie, "Cercle GT_08 introuvable sur S_02 à (14.75, 6.0)"
    doc.saveas(dxf_copy)

    gt_data = json.loads(GT_PATH.read_text(encoding="utf-8"))
    gt_data["plan"] = dxf_copy.name
    gt_modifie = False
    for obj in gt_data["objets"]:
        if obj["id"] == "GT_08":
            obj["rayon"] = rayon
            gt_modifie = True
            break
    assert gt_modifie, "Objet GT_08 introuvable dans la vérité terrain"
    gt_copy.write_text(json.dumps(gt_data, indent=2, ensure_ascii=False), encoding="utf-8")

    return dxf_copy, gt_copy


def _creer_plan_synthetique_annote(tmp_path: Path) -> tuple[Path, Path]:
    """Crée un second plan DXF synthétique annoté et son JSON de vérité terrain."""
    dxf_path = tmp_path / "plan_synthetique_2.dxf"
    gt_path = tmp_path / "plan_synthetique_2_gt.json"

    doc = ezdxf.new("R2010", units=ezdxf.units.M)
    model = doc.modelspace()
    for layer in ("A_EMPRISE", "A_ACCES_VEHICULE", "A_ACCES_PIETON", "X_01", "X_02"):
        doc.layers.add(layer)

    model.add_lwpolyline([(0, 0), (40, 0), (40, 26), (0, 26)], close=True,
                         dxfattribs={"layer": "A_EMPRISE"})
    model.add_line((0, 9.5), (0, 16.5), dxfattribs={"layer": "A_ACCES_VEHICULE"})
    model.add_line((40, 9.5), (40, 16.5), dxfattribs={"layer": "A_ACCES_VEHICULE"})
    model.add_line((19, 26), (21, 26), dxfattribs={"layer": "A_ACCES_PIETON"})

    mur_1 = [(2.0, 2.0), (14.0, 2.0), (14.0, 2.25), (2.0, 2.25)]
    mur_2 = [(24.0, 23.5), (32.0, 23.5), (32.0, 23.8), (24.0, 23.8)]
    poteau_carre = [(15.0, 12.75), (15.5, 12.75), (15.5, 13.25), (15.0, 13.25)]
    model.add_lwpolyline(mur_1, close=True, dxfattribs={"layer": "X_01"})
    model.add_lwpolyline(mur_2, close=True, dxfattribs={"layer": "X_01"})
    model.add_circle((25.0, 13.0), 0.35, dxfattribs={"layer": "X_02"})
    model.add_lwpolyline(poteau_carre, close=True, dxfattribs={"layer": "X_02"})
    doc.saveas(dxf_path)

    gt_data = {
        "plan": dxf_path.name,
        "unite": "m",
        "calques_exclus": ["A_EMPRISE", "A_ACCES_VEHICULE", "A_ACCES_PIETON"],
        "seuil_iou_recommande": 0.5,
        "objets": [
            {"id": "S2_M1", "calque": "X_01", "classe": "mur", "forme": "polygon", "coords": mur_1},
            {"id": "S2_M2", "calque": "X_01", "classe": "mur", "forme": "polygon", "coords": mur_2},
            {"id": "S2_P1", "calque": "X_02", "classe": "poteau", "forme": "circle",
             "centre": [25.0, 13.0], "rayon": 0.35},
            {"id": "S2_P2", "calque": "X_02", "classe": "poteau", "forme": "polygon",
             "coords": poteau_carre},
        ],
    }
    gt_path.write_text(json.dumps(gt_data, indent=2, ensure_ascii=False), encoding="utf-8")
    return dxf_path, gt_path


def _val_csv(val) -> str:
    return "" if val is None else str(val)


@pytest.mark.parametrize(
    "diametre,attendu_detecte",
    [
        (0.60, True),
        (0.80, True),
        (1.20, True),
        (1.25, False),
    ],
)
def test_diametres_poteau_gt08_frontiere(tmp_path: Path, diametre: float, attendu_detecte: bool):
    dxf_copy, gt_copy = _copier_plan_et_gt_poteau(tmp_path, diametre)
    plan = load_plan(dxf_copy.name, dxf_copy.read_bytes(), Settings(vision=True))
    evaluation = evaluer_detections(predictions_opencv(plan), charger_verite_terrain(gt_copy))
    poteaux_stats = evaluation["par_classe"]["poteau"]
    total_stats = evaluation["total"]

    if attendu_detecte:
        assert plan.unclassified_layers == {}
        assert len(plan.of_kind("poteau")) == 3
        assert poteaux_stats["attendus"] == 3
        assert poteaux_stats["detectes"] == 3
        assert poteaux_stats["correctes"] == 3
        assert poteaux_stats["erronees"] == 0
        assert poteaux_stats["manquees"] == 0
        assert total_stats["correctes"] == 12
        assert total_stats["f1"] == 1.0
    else:
        assert plan.unclassified_layers == {"S_02": 1}
        assert len(plan.of_kind("poteau")) == 2
        assert poteaux_stats["attendus"] == 3
        assert poteaux_stats["detectes"] == 2
        assert poteaux_stats["correctes"] == 2
        assert poteaux_stats["erronees"] == 0
        assert poteaux_stats["manquees"] == 1
        assert total_stats["correctes"] == 11
        assert total_stats["manquees"] == 1


@pytest.mark.parametrize("diametre", [1.10, 1.20])
def test_symbole_circulaire_ambigu_declenche_revue_manuelle(tmp_path: Path, diametre: float):
    dxf_path = tmp_path / "symbole_circulaire_ambigu.dxf"
    doc = ezdxf.new("R2010", units=ezdxf.units.M)
    model = doc.modelspace()
    for layer in ("A_EMPRISE", "S_CERCLE_AMBIGU", "S_QUASI_CERCLE"):
        doc.layers.add(layer)

    model.add_lwpolyline([(0, 0), (30, 0), (30, 20), (0, 20)], close=True,
                         dxfattribs={"layer": "A_EMPRISE"})
    # Grand cercle isolé sans autre poteau sur le même calque : revue manuelle.
    model.add_circle((10.0, 10.0), diametre / 2, dxfattribs={"layer": "S_CERCLE_AMBIGU"})
    # Contour circulaire cranté (circularité < 0.96) de diamètre ~0.72 m : revue manuelle.
    rosette = [
        (
            20.0 + (0.36 if i % 2 == 0 else 0.28) * math.cos(2 * math.pi * i / 16),
            10.0 + (0.36 if i % 2 == 0 else 0.28) * math.sin(2 * math.pi * i / 16),
        )
        for i in range(16)
    ]
    model.add_lwpolyline(rosette, close=True, dxfattribs={"layer": "S_QUASI_CERCLE"})
    doc.saveas(dxf_path)

    raw = dxf_path.read_bytes()
    plan = load_plan(dxf_path.name, raw, Settings(vision=True))
    assert not any(f.inferred for f in plan.features)
    assert plan.unclassified_layers == {"S_CERCLE_AMBIGU": 1, "S_QUASI_CERCLE": 1}

    vues = construire_vues_avant_apres(dxf_path.name, raw, Settings())
    assert vues["avec_detection"].alertes_manuelles == 2
    assert vues["avec_detection"].totaux["detections_opencv"] == 0


def test_second_plan_synthetique_annote_et_classes_vides_csv(tmp_path: Path):
    dxf_path, gt_path = _creer_plan_synthetique_annote(tmp_path)
    rapport = comparer_avec_et_sans_detection(dxf_path, gt_path)

    assert rapport["plan"] == dxf_path.name
    assert rapport["comparaison_modes"]["sans_detection"]["objets_inferes"] == 0
    assert rapport["comparaison_modes"]["avec_detection"]["objets_inferes"] == 4

    eval_res = rapport["evaluation"]
    assert eval_res["par_classe"]["mur"]["correctes"] == 2
    assert eval_res["par_classe"]["poteau"]["correctes"] == 2
    for classe_absente in ("escalier", "porte"):
        stats = eval_res["par_classe"][classe_absente]
        assert stats["attendus"] == 0
        assert stats["detectes"] == 0
        assert stats["precision"] is None
        assert stats["rappel"] is None
        assert stats["f1"] is None

    json_path, csv_path, modes_csv_path = exporter_resultats(rapport, tmp_path / "out")
    json_data = json.loads(json_path.read_text(encoding="utf-8"))
    assert json_data == rapport

    with csv_path.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
        assert f.seek(0) == 0
        assert next(csv.reader(f)) == CHAMPS_CSV
    par_classe_csv = {row["classe"]: row for row in rows}
    for classe_absente in ("escalier", "porte"):
        assert par_classe_csv[classe_absente]["precision"] == ""
        assert par_classe_csv[classe_absente]["rappel"] == ""
        assert par_classe_csv[classe_absente]["f1"] == ""

    with modes_csv_path.open("r", encoding="utf-8", newline="") as f:
        mode_rows = list(csv.DictReader(f))
        assert f.seek(0) == 0
        assert next(csv.reader(f)) == CHAMPS_MODES_CSV
    sans_total = next(
        row for row in mode_rows if row["mode"] == "sans_detection" and row["classe"] == "TOTAL"
    )
    assert sans_total["detectes"] == "0"
    assert sans_total["precision"] == ""
    assert sans_total["rappel"] == "0.0"
    assert sans_total["f1"] == ""


def test_evaluation_doublon_omission_mauvaise_classe():
    verite = [
        ObjetAnnote(id="GT_P1", classe="poteau", geometry=box(0.0, 0.0, 0.6, 0.6)),
        ObjetAnnote(id="GT_P2", classe="poteau", geometry=box(5.0, 5.0, 5.6, 5.6)),
        ObjetAnnote(id="GT_M1", classe="mur", geometry=box(10.0, 0.0, 14.0, 0.25)),
    ]
    predictions = [
        ObjetAnnote(id="PRED_P1", classe="poteau", geometry=box(0.0, 0.0, 0.6, 0.6)),
        ObjetAnnote(id="PRED_P1_DUP", classe="poteau", geometry=box(0.05, 0.05, 0.65, 0.65)),
        # Mauvaise classe : géométrie exacte du mur GT_M1 mais étiquetée "poteau".
        ObjetAnnote(id="PRED_MAUVAISE_CLASSE", classe="poteau", geometry=box(10.0, 0.0, 14.0, 0.25)),
    ]
    res = evaluer_detections(predictions, verite, seuil_iou=0.50, classes=("mur", "poteau"))

    poteau = res["par_classe"]["poteau"]
    assert poteau["attendus"] == 2
    assert poteau["detectes"] == 3
    assert poteau["correctes"] == 1
    assert poteau["erronees"] == 2
    assert poteau["manquees"] == 1
    assert poteau["precision"] == pytest.approx(round(1 / 3, 4))
    assert poteau["rappel"] == 0.5
    assert poteau["f1"] == pytest.approx(0.4)

    mur = res["par_classe"]["mur"]
    assert mur["attendus"] == 1
    assert mur["detectes"] == 0
    assert mur["correctes"] == 0
    assert mur["erronees"] == 0
    assert mur["manquees"] == 1
    assert mur["precision"] is None
    assert mur["rappel"] == 0.0
    assert mur["f1"] is None

    total = res["total"]
    assert total["attendus"] == 3
    assert total["detectes"] == 3
    assert total["correctes"] == 1
    assert total["erronees"] == 2
    assert total["manquees"] == 2


def test_zero_predictions_none_et_csv_vide(tmp_path: Path):
    eval_vide = evaluer_detections([], [])
    assert eval_vide["total"]["precision"] is None
    assert eval_vide["total"]["rappel"] is None
    assert eval_vide["total"]["f1"] is None

    rapport = {
        "plan": "plan_vide.dxf",
        "plan_sha256": "0" * 64,
        "seuil_iou": 0.5,
        "comparaison_modes": {"sans_detection": {}, "avec_detection": {}},
        "modes": {
            "sans_detection": {
                "temps_calcul_s": 0.0,
                "metriques": eval_vide["par_classe"],
                "total": eval_vide["total"],
            },
            "avec_detection": {
                "temps_calcul_s": 0.0,
                "metriques": eval_vide["par_classe"],
                "total": eval_vide["total"],
            },
        },
        "evaluation": eval_vide,
    }
    _, csv_path, modes_csv_path = exporter_resultats(rapport, tmp_path / "vide")

    with csv_path.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 5
    for row in rows:
        assert row["precision"] == ""
        assert row["rappel"] == ""
        assert row["f1"] == ""

    with modes_csv_path.open("r", encoding="utf-8", newline="") as f:
        mode_rows = list(csv.DictReader(f))
    assert len(mode_rows) == 10
    for row in mode_rows:
        assert row["precision"] == ""
        assert row["rappel"] == ""
        assert row["f1"] == ""


def test_zero_solutions_sans_crash_max():
    attendu = {
        "nb_variantes": 0,
        "capacite_max": 0,
        "meilleure_variante": None,
        "capacite_meilleur_score": 0,
        "score_sur_100": None,
    }
    assert _resume_layouts(SimpleNamespace(layouts=[])) == attendu
    assert _resume_layouts(SimpleNamespace(layouts=None)) == attendu


def test_divergence_capacite_max_et_meilleur_score():
    layouts = [
        SimpleNamespace(profile="A", spaces=tuple(range(20)), score=72.5),
        SimpleNamespace(profile="B", spaces=tuple(range(14)), score=91.25),
    ]
    resume = _resume_layouts(SimpleNamespace(layouts=layouts))
    assert resume["nb_variantes"] == 2
    assert resume["capacite_max"] == 20
    assert resume["meilleure_variante"] == "B"
    assert resume["capacite_meilleur_score"] == 14
    assert resume["score_sur_100"] == 91.25
    assert resume["capacite_max"] > resume["capacite_meilleur_score"]


def test_coherence_csv_et_json_exportes(tmp_path: Path, rapport_demo):
    rapport = rapport_demo
    json_path, csv_path, modes_csv_path = exporter_resultats(rapport, tmp_path / "export")

    json_data = json.loads(json_path.read_text(encoding="utf-8"))
    assert json_data == rapport

    with csv_path.open("r", encoding="utf-8", newline="") as f:
        header = next(csv.reader(f))
        assert header == CHAMPS_CSV
        f.seek(0)
        csv_rows = list(csv.DictReader(f))

    attendues_eval = {**json_data["evaluation"]["par_classe"], "TOTAL": json_data["evaluation"]["total"]}
    assert {r["classe"] for r in csv_rows} == set(attendues_eval.keys())
    for row in csv_rows:
        stats = attendues_eval[row["classe"]]
        assert row["plan"] == json_data["plan"]
        assert row["plan_sha256"] == json_data["plan_sha256"]
        assert row["seuil_iou"] == str(json_data["seuil_iou"])
        for champ in ("attendus", "detectes", "correctes", "erronees", "manquees", "precision", "rappel", "f1"):
            assert row[champ] == _val_csv(stats[champ])

    with modes_csv_path.open("r", encoding="utf-8", newline="") as f:
        header = next(csv.reader(f))
        assert header == CHAMPS_MODES_CSV
        f.seek(0)
        mode_rows = list(csv.DictReader(f))

    assert len(mode_rows) == 10
    for row in mode_rows:
        mode_data = json_data["modes"][row["mode"]]
        stats = mode_data["total"] if row["classe"] == "TOTAL" else mode_data["metriques"][row["classe"]]
        assert row["plan"] == json_data["plan"]
        assert row["plan_sha256"] == json_data["plan_sha256"]
        assert row["seuil_iou"] == str(json_data["seuil_iou"])
        assert row["temps_calcul_s"] == str(mode_data["temps_calcul_s"])
        for champ in ("attendus", "detectes", "correctes", "erronees", "manquees", "precision", "rappel", "f1"):
            assert row[champ] == _val_csv(stats[champ])

def test_comparaison_preserve_calques_et_echelle_et_signale_omissions():
    settings = Settings(vision=True, layer_overrides={"S_02": "ignore"})
    vues = construire_vues_avant_apres(
        EXAMPLE.name, EXAMPLE.read_bytes(), settings, charger_verite_terrain()
    )
    avant, apres = vues["sans_detection"], vues["avec_detection"]
    assert avant.evaluation["total"]["manquees"] == 12
    assert apres.evaluation["total"]["correctes"] == 9
    assert apres.evaluation["total"]["manquees"] == 3
    assert settings.vision and settings.layer_overrides == {"S_02": "ignore"}
    for axis in ("xaxis", "yaxis"):
        a, b = avant.objet_vue.layout[axis], apres.objet_vue.layout[axis]
        assert a.range == b.range and a.fixedrange and b.fixedrange
    assert apres.objet_vue.layout.yaxis.scaleanchor == "x"
    assert len(next(t for t in apres.objet_vue.data if t.name == "Omission").x) == 3


def test_comparaison_signale_prediction_sans_correspondance():
    annotations = charger_verite_terrain()[1:]
    vue = construire_vues_avant_apres(
        EXAMPLE.name, EXAMPLE.read_bytes(), Settings(), annotations
    )["avec_detection"]
    assert vue.evaluation["total"]["erronees"] == 1
    assert len(next(t for t in vue.objet_vue.data if t.name == "Erreur").x) == 1


def test_annotations_limitees_aux_donnees_test_en_metres():
    from parking.detection_view import _annotations

    raw = EXAMPLE.read_bytes()
    assert len(_annotations(raw, "auto")) == 12
    assert _annotations(raw + b" ", "auto") is None
    assert _annotations(raw, "cm") is None
    vue = construire_vues_avant_apres(EXAMPLE.name, raw, Settings())["avec_detection"]
    assert vue.evaluation is None and not vue.annotations_disponibles



def test_shape_classifier_metadata_contract_and_sha256():
    models_dir = Path("models")
    model_path = models_dir / "shape_classifier.joblib"
    meta_path = models_dir / "shape_classifier.json"
    assert model_path.is_file()
    assert meta_path.is_file()

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    for key in (
        "version",
        "date",
        "algorithme",
        "parametres",
        "classes",
        "donnees",
        "metriques",
        "sha256_modele",
    ):
        assert key in meta

    actual_sha = hashlib.sha256(model_path.read_bytes()).hexdigest()
    assert meta["sha256_modele"] == actual_sha
    assert meta["classes"] == ["mur", "poteau", "porte", "escalier", "autre"]


def test_shape_classifier_predicts_with_confidence():
    # Exemple typique de mur : largeur 0.25m, longueur 6.0m, 4 sommets, 0 marche
    w, l = 0.25, 6.0
    area = w * l
    perim = 2.0 * (w + l)
    feats = [w, l, l / w, area, 4.0 * 3.14159265 * area / (perim**2), 1.0, 4.0, 0.0]

    label, confidence = predict_shape_features(feats)
    assert label == "mur"
    assert confidence is not None
    assert 0.0 <= confidence <= 1.0


def test_shape_classifier_fallback_on_missing_model_and_invalid_input(tmp_path):
    missing_model = tmp_path / "absent.joblib"
    assert load_shape_classifier(missing_model) is None
    assert predict_shape_features([0.2, 5.0, 25.0, 1.0, 0.1, 1.0, 4.0, 0.0], missing_model) == (
        None,
        None,
    )

    # Entrées invalides (mauvaise taille, NaN)
    assert predict_shape_features([1.0, 2.0]) == (None, None)
    assert predict_shape_features([float("nan")] * 8) == (None, None)


def test_modele_seuil_080_et_classe_autre(monkeypatch):
    """Une prédiction < 0.80 ou de classe 'autre' ne doit pas être retenue."""
    from shapely.geometry import Polygon
    from parking.models import Feature
    from parking import vision

    # Rectangle simple non reconnu par les règles strictes
    poly = Polygon([(0, 0), (1.0, 0), (1.0, 0.5), (0, 0.5)])
    boundary = Polygon([(-5, -5), (10, -5), (10, 10), (-5, 10)])
    unknown = [Feature("u1", "SYMBOLES", "inconnu", poly)]

    monkeypatch.setattr(vision, "load_shape_classifier", lambda *a, **k: object())

    # 1) Sous le seuil (0.79) -> rejeté
    monkeypatch.setattr(vision, "predict_shape_features", lambda *a, **k: ("poteau", 0.79))
    stats_low = {}
    inferred_low, rest_low = vision.infer_shapes(unknown, boundary, use_model=True, stats=stats_low)
    assert inferred_low == []
    assert len(rest_low) == 1
    assert stats_low.get("appels_modele") == 1
    assert stats_low.get("predictions_retenues") == 0

    # 2) Classe "autre" même avec confiance élevée -> rejeté
    monkeypatch.setattr(vision, "predict_shape_features", lambda *a, **k: ("autre", 0.99))
    stats_autre = {}
    inferred_autre, rest_autre = vision.infer_shapes(unknown, boundary, use_model=True, stats=stats_autre)
    assert inferred_autre == []
    assert len(rest_autre) == 1
    assert stats_autre.get("predictions_retenues") == 0


def test_modele_entrees_invalides_et_repli(monkeypatch):
    """Des entrées invalides ou un modèle absent déclenchent un repli propre (None, None)."""
    from parking import vision

    # Entrées invalides (mauvaise taille, NaN, inf, type incorrect)
    assert vision.predict_shape_features([1.0, 2.0]) == (None, None)
    assert vision.predict_shape_features([float("nan")] * 8) == (None, None)
    assert vision.predict_shape_features([float("inf")] * 8) == (None, None)
    assert vision.predict_shape_features(None) == (None, None)

    # Modèle absent -> repli sans exception
    assert vision.load_shape_classifier("modele_inexistant.joblib") is None
    assert vision.predict_shape_features([1.0] * 8, model_path="modele_inexistant.joblib") == (None, None)