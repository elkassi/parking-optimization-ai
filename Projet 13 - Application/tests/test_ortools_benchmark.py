import csv
import hashlib
import json
from pathlib import Path

import pytest

from comparer_ortools import CSV_COLUMNS, comparer_angles, export_report, rank_trials
from parking.cad import load_plan
from parking.models import Settings
from parking.optimize import analyse

EXAMPLES = Path(__file__).resolve().parents[1] / "exemples"
DEMO = EXAMPLES / "01_plan_test_m.dxf"


@pytest.fixture(scope="module")
def benchmark():
    return comparer_angles(DEMO, angles=(45, 60, 90), min_pmr=2, solve_seconds=3.0)


def test_benchmark_parameters_and_hash(benchmark):
    expected_hash = hashlib.sha256(DEMO.read_bytes()).hexdigest()
    assert benchmark["plan_sha256"] == expected_hash
    assert [trial["angle_deg"] for trial in benchmark["essais"]] == [45, 60, 90]
    for trial in benchmark["essais"]:
        assert trial["plan_sha256"] == expected_hash
        assert trial["parametres"]["min_pmr"] == 2
        assert trial["parametres"]["solve_seconds"] == 3.0
        assert trial["parametres"]["angle"] == trial["angle_deg"]
        assert trial["temps_calcul_s"] >= 0


def test_benchmark_metrics_match_engine(benchmark):
    raw = DEMO.read_bytes()
    for trial in benchmark["essais"]:
        settings = Settings(**trial["parametres"])
        engine = analyse(load_plan(DEMO.name, raw, settings), settings)
        assert trial["faisable"] is bool(engine.layouts)
        assert len(trial["variantes"]) == len(engine.layouts)
        for recorded, layout in zip(trial["variantes"], engine.layouts, strict=True):
            indicators = engine.indicators(layout)
            assert recorded["id"] == layout.id
            assert recorded["profil"] == layout.profile
            assert recorded["capacite"] == indicators["total"]
            assert recorded["pmr"] == indicators["pmr"]
            assert recorded["circulation_sur_100"] == indicators["circulation_sur_100"]
            assert recorded["marche_pmr_m"] == indicators["marche_pmr_m"]
            assert recorded["score_sur_100"] == indicators["score_sur_100"]
            assert recorded["indicateurs"] == indicators
            assert recorded["pmr"] >= 2


def test_ranking_contains_only_feasible_trials_ordered(benchmark):
    feasible_angles = {t["angle_deg"] for t in benchmark["essais"] if t["faisable"]}
    ranked_angles = [r["angle_deg"] for r in benchmark["classement"]]
    assert set(ranked_angles) == feasible_angles
    assert len(ranked_angles) == len(feasible_angles)
    assert [r["rang"] for r in benchmark["classement"]] == list(range(1, len(ranked_angles) + 1))
    capacities = [r["meilleure_capacite"] for r in benchmark["classement"]]
    assert capacities == sorted(capacities, reverse=True)


def test_infeasible_trial_is_flagged_and_excluded_from_ranking():
    report = comparer_angles(
        DEMO,
        angles=(45, 60, 90),
        min_pmr=2,
        solve_seconds=3.0,
        base_settings={"aisle_width": 8.0},
    )
    assert report["classement"] == []
    assert len(report["essais_sans_solution"]) == 3
    for trial in report["essais"]:
        assert trial["faisable"] is False
        assert trial["statut"] == "Sans solution"
        assert trial["variantes"] == []
        assert trial["meilleure_capacite"] == 0
        assert trial["notes"]


def test_rank_trials_excludes_infeasible_among_mixed_results():
    trials = [
        {
            "angle_deg": 45,
            "faisable": False,
            "statut": "Sans solution",
            "meilleure_capacite": 99,
            "meilleur_score_sur_100": 99.0,
            "nb_variantes": 0,
            "temps_calcul_s": 0.2,
            "notes": ["Aucune solution."],
        },
        {
            "angle_deg": 60,
            "faisable": True,
            "statut": "Réalisable",
            "meilleure_capacite": 17,
            "meilleur_score_sur_100": 70.0,
            "nb_variantes": 4,
            "temps_calcul_s": 1.1,
            "notes": [],
        },
        {
            "angle_deg": 90,
            "faisable": True,
            "statut": "Réalisable",
            "meilleure_capacite": 24,
            "meilleur_score_sur_100": 77.0,
            "nb_variantes": 4,
            "temps_calcul_s": 1.5,
            "notes": [],
        },
    ]
    ranking, infeasible = rank_trials(trials)
    assert [row["angle_deg"] for row in ranking] == [90, 60]
    assert [row["angle_deg"] for row in infeasible] == [45]


def test_export_report_writes_json_and_csv(benchmark, tmp_path):
    json_path, csv_path = export_report(benchmark, tmp_path)
    loaded = json.loads(json_path.read_text(encoding="utf-8"))
    assert loaded["plan_sha256"] == benchmark["plan_sha256"]
    assert loaded["classement"] == benchmark["classement"]

    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        assert tuple(reader.fieldnames) == CSV_COLUMNS
        rows = list(reader)
    expected_rows = sum(len(t["variantes"]) or 1 for t in benchmark["essais"])
    assert len(rows) == expected_rows
