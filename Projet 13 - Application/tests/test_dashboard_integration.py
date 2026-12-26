"""Vérifier les mesures affichées sans réexécuter le solveur."""
import json

from streamlit.testing.v1 import AppTest

from parking import dashboard
from parking.comparison_chart import build_comparison_figure
from parking.models import Settings


DIGEST = "a" * 64


def _report():
    def series(step):
        return {
            "plan_sha256": DIGEST, "grid_step_m": step, "genere_le": "2026-01-01T08:00:00+00:00",
            "essais": [{
                "plan_sha256": DIGEST, "grid_step_m": step, "angle_deg": 60,
                "parametres": Settings(angle=60).model_dump(mode="json"),
                "faisable": False, "meilleure_capacite": 0, "temps_calcul_s": 1.25,
            }],
        }

    return {
        "plan_sha256": DIGEST, "fichier": "test.dxf",
        "parametres_communs": {"min_pmr": 2, "solve_seconds": 3, "angles": [60]},
        "v2": series(0.50), "ameliore": series(0.25),
        "etude_mixte": [
            {"paire_angles": [60, 90], "valide": False, "statut": "Sans solution", "temps_calcul_s": 0.4},
            {"paire_angles": [90, 60], "valide": True, "capacite": 16, "pmr": 2,
             "score_sur_100": 70, "temps_calcul_s": 1.1},
        ],
    }


def test_match_requires_the_same_plan_and_parameters(tmp_path):
    path = tmp_path / "comparaison_v2_vs_ameliore_test.json"
    assert dashboard._load_benchmark(tmp_path, DIGEST, Settings()) is None
    path.write_text("{", encoding="utf-8")
    assert dashboard._load_benchmark(tmp_path, DIGEST, Settings()) is None
    data = _report()
    path.write_text(json.dumps(data), encoding="utf-8")
    assert dashboard._load_benchmark(tmp_path, DIGEST, Settings(angle=90)) == data
    assert dashboard._load_benchmark(tmp_path, "b" * 64, Settings()) is None
    for settings in (Settings(min_pmr=3), Settings(vision=True), Settings(width=3)):
        assert dashboard._load_benchmark(tmp_path, DIGEST, settings) is None
    data["v2"]["essais"][0]["plan_sha256"] = "b" * 64
    path.write_text(json.dumps(data), encoding="utf-8")
    assert dashboard._load_benchmark(tmp_path, DIGEST, Settings()) is None


def test_no_solution_has_elapsed_time_but_no_capacity_or_gain():
    data = _report()
    figure = build_comparison_figure(data)
    assert figure.data[0].y == (None,)
    assert figure.data[-1].y == (1.25,)
    invalid, mixed = dashboard._mixed_rows(data)
    assert invalid["Places"] is None
    assert mixed["Places"] == 16 and mixed["Écart (places)"] is None
    data["ameliore"]["essais"][0].update(faisable=True, meilleure_capacite=18)
    assert dashboard._mixed_rows(data)[1]["Écart (places)"] == -2


def test_benchmark_panel_displays_measurements_and_explains_context(tmp_path, monkeypatch):
    monkeypatch.setattr(dashboard, "RESULTS", tmp_path)
    path = tmp_path / "comparaison_v2_vs_ameliore_test.json"
    path.write_text(json.dumps(_report()), encoding="utf-8")
    app = AppTest.from_string("""
from parking.dashboard import _render_benchmark
from parking.models import Settings
_render_benchmark(Settings(angle=90), "a" * 64)
""", default_timeout=30).run()
    assert not app.exception
    assert len(app.get("plotly_chart")) == 1 and len(app.dataframe) == 1
    assert "60°" in app.caption[0].value and "90°" in app.caption[0].value
    assert len(app.warning) == 2
