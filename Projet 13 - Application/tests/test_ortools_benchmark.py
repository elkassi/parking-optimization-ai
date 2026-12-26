import csv
import hashlib
import json
from pathlib import Path

import pytest

from comparer_ortools import (
    CSV_COLUMNS,
    comparer_angles,
    comparer_v2_vs_ameliore,
    export_report,
    rank_trials,
)
from parking.cad import load_plan
from parking.comparison_chart import build_comparison_figure, export_comparison_chart
from parking.mixed import evaluate_mixed_pair, study_mixed_orientations
from parking.models import Settings
from parking.optimize import DEFAULT_GRID_STEP, V2_GRID_STEP, analyse

EXAMPLES = Path(__file__).resolve().parents[1] / "exemples"
DEMO = EXAMPLES / "01_plan_test_m.dxf"
VISION = EXAMPLES / "plan_vision.dxf"


@pytest.fixture(scope="module")
def benchmark():
    return comparer_angles(DEMO, angles=(45, 60, 90), min_pmr=2, solve_seconds=3.0)


@pytest.fixture(scope="module")
def vision_comparison():
    return comparer_v2_vs_ameliore(
        VISION,
        angles=(45, 60, 90),
        min_pmr=2,
        solve_seconds=3.0,
        base_settings={"vision": True},
        include_mixed=False,
    )


def test_benchmark_parameters_and_hash(benchmark):
    expected_hash = hashlib.sha256(DEMO.read_bytes()).hexdigest()
    assert benchmark["plan_sha256"] == expected_hash
    assert benchmark["grid_step_m"] == DEFAULT_GRID_STEP
    assert [trial["angle_deg"] for trial in benchmark["essais"]] == [45, 60, 90]
    for trial in benchmark["essais"]:
        assert trial["plan_sha256"] == expected_hash
        assert trial["parametres"]["min_pmr"] == 2
        assert trial["parametres"]["solve_seconds"] == 3.0
        assert trial["parametres"]["angle"] == trial["angle_deg"]
        assert trial["temps_calcul_s"] >= 0
        assert trial["meilleure_capacite_profils"]
        assert trial["meilleur_score_profils"]


def test_benchmark_metrics_match_engine(benchmark):
    raw = DEMO.read_bytes()
    for trial in benchmark["essais"]:
        settings = Settings(**trial["parametres"])
        engine = analyse(load_plan(DEMO.name, raw, settings), settings, grid_step=trial["grid_step_m"])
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


def test_winner_profiles_distinguish_capacity_and_score_with_ties(benchmark):
    for trial in benchmark["essais"]:
        if not trial["faisable"]:
            continue
        max_cap = max(v["capacite"] for v in trial["variantes"])
        max_score = max(v["score_sur_100"] for v in trial["variantes"])
        assert trial["meilleure_capacite"] == max_cap
        assert trial["meilleur_score_sur_100"] == max_score
        assert trial["meilleure_capacite_profils"] == [
            v["profil"] for v in trial["variantes"] if v["capacite"] == max_cap
        ]
        assert trial["meilleur_score_profils"] == [
            v["profil"] for v in trial["variantes"] if v["score_sur_100"] == max_score
        ]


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
        assert trial["meilleure_capacite_profils"] == []
        assert trial["meilleur_score_profils"] == []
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


def test_improved_engine_beats_v2_on_vision_plan_without_capacity_regression(vision_comparison):
    assert vision_comparison["v2"]["grid_step_m"] == V2_GRID_STEP
    assert vision_comparison["ameliore"]["grid_step_m"] == DEFAULT_GRID_STEP
    deltas = {d["angle_deg"]: d for d in vision_comparison["deltas"]}
    for angle in (45, 60, 90):
        assert deltas[angle]["delta_capacite"] >= 0
    assert deltas[60]["delta_capacite"] >= 1
    assert deltas[45]["delta_capacite"] >= 1


def test_mixed_orientation_prototype_respects_constraints():
    settings = Settings(min_pmr=2, solve_seconds=3.0)
    plan = load_plan(DEMO.name, DEMO.read_bytes(), settings)
    results = study_mixed_orientations(plan, settings, pairs=((90, 60),), reference_best_capacity=24)
    assert len(results) == 2
    for record in results:
        assert record["valide"] is True
        assert record["erreurs"] == []
        assert record["pmr"] >= 2
        assert record["capacite"] > 0
        assert all(space["angle_deg"] == 90 for space in record["orientations_par_place"] if space["pmr"])
        assert record["orientations_par_rangee"]


def test_mixed_orientation_infeasible_case_is_flagged():
    settings = Settings(min_pmr=2, solve_seconds=3.0, aisle_width=8.0)
    plan = load_plan(DEMO.name, DEMO.read_bytes(), settings)
    record = evaluate_mixed_pair(plan, settings, 90, 60)
    assert record["valide"] is False
    assert record["statut"] == "Sans solution"
    assert record["capacite"] == 0
    assert record["erreurs"]


def test_comparison_chart_exports_valid_plotly_figure(vision_comparison, tmp_path):
    fig = build_comparison_figure(vision_comparison)
    assert len(fig.data) == 8  # 4 panels x 2 versions (V2 / Amélioré)
    names = {trace.name for trace in fig.data}
    assert names == {"V2 (pas 0,50 m)", "Amélioré (pas 0,25 m)"}

    html_path, json_path = export_comparison_chart(vision_comparison, tmp_path, stem="test_comp")
    assert html_path.exists() and html_path.stat().st_size > 100
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert "plotly_figure" in payload
    assert payload["deltas"] == vision_comparison["deltas"]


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
    assert all(float(row["grid_step"]) == DEFAULT_GRID_STEP for row in rows)
