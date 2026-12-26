"""Tests des cas limites OR-Tools (aucun plan réalisable, quota PMR excessif, dimensions invalides)
et validation unitaire du script de mesure de performance (latence moyenne, P95, taux d'échec).
"""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

import ezdxf
from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest
from shapely.geometry import LineString, box

from mesurer_performances import (
    BenchmarkCase,
    CSV_COLUMNS,
    exporter_performances,
    mesurer_performances,
    percentile,
)
from parking.cad import load_plan
from parking.models import Feature, Plan, PlanError, Settings
from parking.optimize import _candidates, analyse
from parking_api import app as api_app

EXAMPLES = Path(__file__).resolve().parents[1] / "exemples"
DEMO = EXAMPLES / "01_plan_test_m.dxf"


def _dxf_rectangle_bytes(width_m: float, height_m: float) -> bytes:
    """Construit en mémoire un dessin DXF en mètres doté d'un calque A_EMPRISE fermé."""
    doc = ezdxf.new("R2010")
    doc.units = ezdxf.units.M
    doc.header["$MEASUREMENT"] = 1
    doc.layers.new("A_EMPRISE")
    doc.modelspace().add_lwpolyline(
        [(0.0, 0.0), (width_m, 0.0), (width_m, height_m), (0.0, height_m)],
        close=True,
        dxfattribs={"layer": "A_EMPRISE"},
    )
    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")


# ---------------------------------------------------------------------------
# 1. Cas limites : aucun plan réalisable
# ---------------------------------------------------------------------------


def test_aucun_plan_realisable_emprise_saturee_obstacles():
    """Une emprise valide mais saturée d'exclusions ne doit produire aucune variante ni lever d'exception."""
    boundary = box(0, 0, 30, 20)
    features = (
        Feature("E1", "A_EMPRISE", "emprise", boundary),
        Feature("V1", "A_ACCES_VEHICULE", "acces_vehicule", LineString([(0, 7), (0, 13)])),
        Feature("P1", "A_ACCES_PIETON", "acces_pieton", LineString([(14, 20), (16, 20)])),
        Feature("X1", "A_EXCLUSION", "exclusion", box(0.5, 0.5, 29.5, 19.5)),
    )
    plan = Plan("sature.dxf", "m", boundary, features, {}, ())

    result = analyse(plan, Settings())

    assert result.layouts == ()
    assert result.notes
    assert result.trials
    assert all(trial["statut"] == "Sans solution" for trial in result.trials)
    assert all(trial["meilleure_capacite"] == 0 for trial in result.trials)


def test_aucun_plan_realisable_couloir_trop_etroit():
    """Un terrain de plus de 10 m² mais trop étroit pour voie + stationnement renvoie zéro variante."""
    raw = _dxf_rectangle_bytes(24.0, 3.8)  # 91,2 m² >= 10 m², largeur 3,8 m < voie 5,5 m
    settings = Settings(min_pmr=0)
    plan = load_plan("couloir_etroit.dxf", raw, settings)

    result = analyse(plan, settings)

    assert result.layouts == ()
    assert result.notes


def test_aucun_plan_realisable_acces_bloque_en_mode_adaptatif_et_export_api():
    """Même avec accès adaptatif, un mur bloquant immédiatement le seuil empêche toute solution."""
    boundary = box(0, 0, 30, 20)
    features = (
        Feature("E1", "A_EMPRISE", "emprise", boundary),
        Feature("V1", "A_ACCES_VEHICULE", "acces_vehicule", LineString([(0, 8.4), (0, 11.6)])),
        Feature("P1", "A_ACCES_PIETON", "acces_pieton", LineString([(28, 20), (30, 20)])),
        # Mur intérieur barrant complètement l'entrée à 1,2 m derrière le seuil
        Feature("M_BLOC", "A_MUR", "mur", box(1.2, 0.0, 1.6, 20.0)),
    )
    plan = Plan("acces_bloque.dxf", "m", boundary, features, {}, ())

    result = analyse(plan, Settings(adaptive_access=True, aisle_width=6.0, min_pmr=1))

    assert result.layouts == ()
    assert result.access_diagnostics
    assert result.notes

    # L'API d'export doit également refuser proprement (HTTP 422) un plan sans variante réalisable
    client = TestClient(api_app, client=("127.0.0.1", 50000))
    response = client.post(
        "/exporter/pdf",
        files={"fichier": ("01_plan_test_m.dxf", DEMO.read_bytes(), "application/dxf")},
        data={"parametres": json.dumps({"aisle_width": 8.5, "adaptive_access": False})},
    )
    assert response.status_code == 422
    assert "Aucune variante valide" in response.json()["detail"]


# ---------------------------------------------------------------------------
# 2. Cas limites : trop de places PMR demandées
# ---------------------------------------------------------------------------


def test_trop_de_places_pmr_sur_garage_reference():
    """Un quota PMR irréaliste (20 places PMR sur le garage 34x22 m) ne retourne aucune variante partielle."""
    settings = Settings(min_pmr=20, angle=90)
    plan = load_plan(DEMO.name, DEMO.read_bytes(), settings)

    result = analyse(plan, settings)

    assert result.layouts == ()
    assert result.notes
    assert all(trial["meilleure_capacite"] == 0 for trial in result.trials)


def test_trop_de_places_pmr_conflit_chevauchement_resolu_par_cpsat():
    """Quand plusieurs candidats PMR existent sur la grille mais se chevauchent, CP-SAT rejette le quota excessif."""
    # Sur 12 m de façade (largeur utile 11,6 m) et 21 m de hauteur (dégagement piéton 1,5 m inclus),
    # le pas de 0,25 m génère > 20 positions PMR candidates (largeur 3,30 m), mais au plus 3 places
    # PMR par côté (6 au total) peuvent coexister sans chevauchement.
    boundary = box(0, 0, 12.0, 21.0)
    road_gate_left = Feature("V1", "A_ACCES_VEHICULE", "acces_vehicule", LineString([(0, 7.5), (0, 13.5)]))
    road_gate_right = Feature("V2", "A_ACCES_VEHICULE", "acces_vehicule", LineString([(12.0, 7.5), (12.0, 13.5)]))
    ped_gate = Feature("P1", "A_ACCES_PIETON", "acces_pieton", LineString([(4.5, 21.0), (7.5, 21.0)]))
    plan = Plan("petit_pmr.dxf", "m", boundary, (road_gate_left, road_gate_right, ped_gate), {}, ())

    faisable = analyse(plan, Settings(min_pmr=2, angle=90, multi_aisle=False, variants=1))
    assert faisable.layouts
    assert faisable.layouts[0].pmr >= 2

    # Vérifier qu'il existe bien >= 8 candidats PMR individuels avant résolution des conflits,
    # afin que l'échec provienne bien de la contrainte d'incompatibilité CP-SAT (_solve).
    settings_excessif = Settings(min_pmr=8, angle=90, multi_aisle=False, variants=1)
    road = faisable.layouts[0].road
    candidates = _candidates(
        plan,
        settings_excessif,
        road,
        box(0, 0, 0, 0),
        faisable.usable,
        90,
        True,
        grid_step=0.25,
    )
    assert sum(space.accessible for space in candidates) >= 8

    impossible = analyse(plan, settings_excessif)
    assert impossible.layouts == ()
    assert impossible.notes


def test_places_pmr_demandees_avec_acces_pieton_isole_par_obstacle():
    """Si min_pmr > 0 mais que le seul accès piéton déclaré est isolé par un mur, aucun plan PMR n'est validé."""
    boundary = box(0, 0, 28, 22)
    veh_gate = Feature("V1", "A_ACCES_VEHICULE", "acces_vehicule", LineString([(0, 8), (0, 14)]))
    ped_gate = Feature("P1", "A_ACCES_PIETON", "acces_pieton", LineString([(13, 22), (15, 22)]))
    # Mur en U enfermant l'accès piéton P1 sans laisser le passage réglementaire de 1,50 m
    wall_enclosure = Feature("M_ISOLE", "A_MUR", "mur", box(11.5, 20.2, 16.5, 20.5))
    wall_left = Feature("M_G", "A_MUR", "mur", box(11.5, 20.2, 11.8, 22.0))
    wall_right = Feature("M_D", "A_MUR", "mur", box(16.2, 20.2, 16.5, 22.0))
    plan = Plan(
        "pieton_isole.dxf",
        "m",
        boundary,
        (veh_gate, ped_gate, wall_enclosure, wall_left, wall_right),
        {},
        (),
    )

    avec_pmr = analyse(plan, Settings(min_pmr=1, angle=90, multi_aisle=False))
    assert avec_pmr.layouts == ()
    assert avec_pmr.notes

    sans_pmr = analyse(plan, Settings(min_pmr=0, angle=90, multi_aisle=False))
    assert sans_pmr.layouts
    assert all(layout.profile != "C" for layout in sans_pmr.layouts)
    assert any("objectif C" in note for note in sans_pmr.notes)


# ---------------------------------------------------------------------------
# 3. Cas limites : dimensions et paramètres invalides
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "invalid_kwargs",
    [
        {"width": 1.5},               # < 1.8 m
        {"width": -2.5},              # négatif
        {"width": 4.5},               # > 4.0 m
        {"depth": 3.0},               # < 3.5 m
        {"depth": 8.5},               # > 8.0 m
        {"pmr_width": 2.5},           # < 2.8 m
        {"pmr_width": 5.5},           # > 5.0 m
        {"transfer_width": 0.3},      # < 0.5 m
        {"transfer_width": 2.0},      # > 1.8 m
        {"pedestrian_width": 0.6},    # < 0.9 m
        {"pedestrian_width": 3.5},    # > 3.0 m
        {"aisle_width": 2.5},         # < 3.0 m
        {"aisle_width": 9.5},         # > 9.0 m
        {"clearance": -0.1},          # < 0.0 m
        {"clearance": 2.5},           # > 2.0 m
        {"min_pmr": -1},              # < 0
        {"min_pmr": 21},              # > 20
        {"variants": 0},              # < 1
        {"variants": 5},              # > 4
        {"solve_seconds": 0.5},       # < 1.0 s
        {"solve_seconds": 35.0},      # > 30.0 s
        {"circulation_retention": 85},   # < 90 %
        {"circulation_retention": 105},  # > 100 %
        {"angle": 30},                # hors {"auto", 0, 45, 60, 90}
        {"units": "km"},              # hors {"auto", "m", "cm", "mm"}
    ],
)
def test_dimensions_settings_invalides_rejetees(invalid_kwargs):
    """Chaque dimension ou quota hors plage réglementaire du modèle Settings lève ValidationError."""
    with pytest.raises(ValidationError):
        Settings(**invalid_kwargs)


def test_incoherence_largeur_pmr_et_bande_transfert_leve_plan_error():
    """Si les bornes Pydantic sont contournées, analyse() vérifie que pmr_width > transfer_width."""
    plan = load_plan(DEMO.name, DEMO.read_bytes(), Settings())
    incoherent = Settings.model_construct(
        units="auto",
        angle=90,
        width=2.5,
        depth=5.0,
        pmr_width=2.8,
        transfer_width=2.8,
        pedestrian_width=1.4,
        aisle_width=5.5,
        clearance=0.25,
        min_pmr=1,
        vision=False,
        multi_aisle=False,
        adaptive_access=False,
        circulation_retention=95,
        variants=1,
        solve_seconds=2.0,
        layer_overrides={},
    )
    with pytest.raises(PlanError, match="bande de transfert"):
        analyse(plan, incoherent)


@pytest.mark.parametrize(
    ("width_m", "height_m"),
    [
        (2.0, 3.0),     # 6 m² < 10 m² (surface trop petite)
        (650.0, 20.0),  # envergure 650 m > 600 m (échelle incohérente)
        (25.0, 700.0),  # hauteur 700 m > 600 m
    ],
)
def test_dimensions_emprise_cao_hors_plage_levent_plan_error(width_m, height_m):
    """Une emprise CAO inférieure à 10 m² ou dépassant 600 m d'envergure est rejetée par load_plan."""
    raw = _dxf_rectangle_bytes(width_m, height_m)
    with pytest.raises(PlanError, match="hors plage"):
        load_plan("emprise_invalide.dxf", raw, Settings(units="m"))


def test_api_rejette_dimensions_invalides_en_http_422():
    """L'endpoint POST /analyser traduit les dimensions invalides en erreur HTTP 422."""
    client = TestClient(api_app, client=("127.0.0.1", 50000))
    response = client.post(
        "/analyser",
        files={"fichier": ("01_plan_test_m.dxf", DEMO.read_bytes(), "application/dxf")},
        data={"parametres": json.dumps({"width": -2.0, "aisle_width": 14.0})},
    )
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# 4. Tests unitaires du script de latence, P95 et taux d'échec
# ---------------------------------------------------------------------------


def test_calcul_centile_p95_interpolation_lineaire():
    """Vérifie le calcul exact du P95 et des cas particuliers sur une série connue."""
    assert percentile([0.42], 95) == pytest.approx(0.42)
    sample = [1.0, 2.0, 3.0, 4.0, 10.0]
    # pos = 0.95 * 4 = 3.8 -> 4.0 * 0.2 + 10.0 * 0.8 = 8.8
    assert percentile(sample, 95) == pytest.approx(8.8)
    assert percentile(sample, 50) == pytest.approx(3.0)

    with pytest.raises(ValueError):
        percentile([], 95)
    with pytest.raises(ValueError):
        percentile([1.0, 2.0], 105)


def test_mesurer_performances_et_export_json_csv(tmp_path):
    """Vérifie l'enregistrement de la latence moyenne, du P95 et du taux d'échec sur cas mixtes."""
    cases = (
        BenchmarkCase(
            case_id="garage_rapide",
            label="Garage 90° rapide",
            path=DEMO,
            settings=Settings(angle=90, multi_aisle=False, variants=1, solve_seconds=1.5),
        ),
        BenchmarkCase(
            case_id="garage_impossible",
            label="Garage voie 8,5 m sans solution",
            path=DEMO,
            settings=Settings(angle=90, aisle_width=8.5, multi_aisle=False, variants=1, solve_seconds=1.5),
        ),
    )

    report = mesurer_performances(cases, repetitions=2)
    global_summary = report["resume_global"]

    assert global_summary["nb_executions"] == 4
    assert global_summary["nb_succes"] == 2
    assert global_summary["nb_echecs"] == 2
    assert global_summary["nb_sans_solution"] == 2
    assert global_summary["nb_erreurs"] == 0
    assert global_summary["taux_echec"] == pytest.approx(0.5)
    assert global_summary["taux_echec_pct"] == pytest.approx(50.0)
    assert global_summary["latence_moyenne_s"] > 0
    assert global_summary["latence_min_s"] <= global_summary["latence_moyenne_s"] <= global_summary["latence_max_s"]
    assert global_summary["latence_mediane_s"] <= global_summary["latence_p95_s"] <= global_summary["latence_max_s"]

    json_path, csv_path = exporter_performances(report, output_dir=tmp_path)
    assert json_path.is_file()
    assert csv_path.is_file()

    saved_json = json.loads(json_path.read_text(encoding="utf-8"))
    assert saved_json["resume_global"]["taux_echec"] == pytest.approx(0.5)
    assert len(saved_json["plans"]) == 2

    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 2
    assert tuple(rows[0].keys()) == CSV_COLUMNS
    assert float(rows[0]["taux_echec"]) == pytest.approx(0.0)
    assert float(rows[1]["taux_echec"]) == pytest.approx(1.0)
    assert int(rows[0]["meilleure_capacite"]) == 24
    assert int(rows[1]["meilleure_capacite"]) == 0
