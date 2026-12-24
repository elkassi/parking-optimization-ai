from contextlib import contextmanager
import csv
import os
from pathlib import Path
import subprocess
import sys

import pytest

from parking.suivi_application import lire_metriques, suivre_etude
from suivi_mlflow import suivi_opencv, suivi_ortools


ROOT = Path(__file__).resolve().parents[1]
OPENCV_COLUMNS = (
    "plan",
    "plan_sha256",
    "mode",
    "classe",
    "seuil_iou",
    "attendus",
    "detectes",
    "correctes",
    "erronees",
    "manquees",
    "precision",
    "rappel",
    "f1",
    "temps_calcul_s",
)
ORTOOLS_COLUMNS = (
    "plan_sha256",
    "fichier",
    "angle_deg",
    "faisable",
    "statut",
    "temps_calcul_s",
    "min_pmr",
    "solve_seconds",
    "variante_id",
    "profil",
    "capacite",
    "pmr",
    "circulation_sur_100",
    "marche_pmr_m",
    "score_sur_100",
)


class FakeMlflow:
    def __init__(self):
        self.runs = []
        self.active = None

    def set_experiment(self, name):
        self.experiment = name

    @contextmanager
    def start_run(self, run_name):
        self.active = {
            "name": run_name,
            "experiment": getattr(self, "experiment", ""),
            "params": {},
            "metrics": {},
            "tags": {},
            "artifacts": [],
            "figures": [],
        }
        yield
        self.runs.append(self.active)
        self.active = None

    def set_tag(self, key, value):
        self.active["tags"][key] = value

    def log_params(self, values):
        self.active["params"].update(values)

    def log_metrics(self, values):
        self.active["metrics"].update(values)

    def log_artifact(self, path):
        self.active["artifacts"].append(path)

    def log_figure(self, figure, path):
        self.active["figures"].append(path)


def write_csv(path, columns, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def test_opencv_new_modes_and_missing_time(tmp_path):
    rows = []
    for mode in ("sans_detection", "avec_detection"):
        for classe in ("mur", "poteau", "escalier", "porte", "TOTAL"):
            rows.append(
                {
                    "plan": "plan.dxf",
                    "plan_sha256": "abc",
                    "mode": mode,
                    "classe": classe,
                    "seuil_iou": "0.5",
                    "attendus": "1",
                    "detectes": "1",
                    "correctes": "1",
                    "erronees": "",
                    "manquees": "",
                    "precision": "1",
                    "rappel": "1",
                    "f1": "1",
                    "temps_calcul_s": "",
                }
            )
    write_csv(tmp_path / "evaluation_vision_modes.csv", OPENCV_COLUMNS, rows)
    fake = FakeMlflow()

    assert suivi_opencv(fake, tmp_path) == 2
    mode_runs = [run for run in fake.runs if run["name"].endswith(("sans_detection", "avec_detection"))]
    assert len(mode_runs) == 2
    assert {run["tags"]["mode"] for run in mode_runs} == {"sans_detection", "avec_detection"}
    assert all(run["params"]["seuil_iou"] == 0.5 for run in mode_runs)
    assert all("temps_calcul_s" not in run["metrics"] for run in mode_runs)
    assert all("mur_precision" in run["metrics"] for run in mode_runs)
    assert all("total_precision" in run["metrics"] for run in mode_runs)
    assert all(run["figures"] == ["comparaison_opencv.html"] for run in mode_runs)


def test_opencv_legacy_format_is_explicit(tmp_path):
    columns = OPENCV_COLUMNS[:2] + (OPENCV_COLUMNS[3],) + OPENCV_COLUMNS[4:-1]
    row = {
        "plan": "plan.dxf",
        "plan_sha256": "abc",
        "seuil_iou": "0.5",
        "classe": "mur",
        "attendus": "1",
        "detectes": "1",
        "correctes": "1",
        "erronees": "0",
        "manquees": "0",
        "precision": "1",
        "rappel": "1",
        "f1": "1",
    }
    write_csv(tmp_path / "evaluation_vision.csv", columns, [row])
    fake = FakeMlflow()

    assert suivi_opencv(fake, tmp_path) == 1
    run = next(run for run in fake.runs if run["name"].endswith("avec_detection"))
    assert run["tags"]["format_source"] == "ancien"
    assert run["tags"]["mode"] == "avec_detection"


def test_ortools_uses_real_parameters_and_keeps_infeasible_status(tmp_path):
    rows = [
        {
            "plan_sha256": "abc",
            "fichier": "plan.dxf",
            "angle_deg": "45",
            "faisable": "True",
            "statut": "Réalisable",
            "temps_calcul_s": "1.25",
            "min_pmr": "3",
            "solve_seconds": "2",
            "variante_id": "variante-01",
            "profil": "A",
            "capacite": "10",
            "pmr": "3",
            "circulation_sur_100": "80",
            "marche_pmr_m": "4",
            "score_sur_100": "70",
        },
        {
            "plan_sha256": "abc",
            "fichier": "plan.dxf",
            "angle_deg": "60",
            "faisable": "False",
            "statut": "Sans solution",
            "temps_calcul_s": "0.5",
            "min_pmr": "3",
            "solve_seconds": "2",
            "variante_id": "",
            "profil": "",
            "capacite": "",
            "pmr": "",
            "circulation_sur_100": "",
            "marche_pmr_m": "",
            "score_sur_100": "",
        },
    ]
    write_csv(tmp_path / "comparaison_ortools.csv", ORTOOLS_COLUMNS, rows)
    fake = FakeMlflow()

    assert suivi_ortools(fake, tmp_path) == 2
    run45 = next(run for run in fake.runs if run["name"].endswith("45deg"))
    run60 = next(run for run in fake.runs if run["name"].endswith("60deg"))
    assert run45["params"]["min_pmr"] == 3
    assert run45["params"]["solve_seconds"] == 2
    assert run45["metrics"]["profil_A_capacite"] == 10
    assert run60["tags"]["statut"] == "Sans solution"
    assert "profil_A_capacite" not in run60["metrics"]


def test_application_tracking_deduplicates_and_adds_save_context(tmp_path, monkeypatch):
    monkeypatch.setenv("MLFLOW_TRACKING_URI", f"sqlite:///{tmp_path / 'mlflow.db'}")
    monkeypatch.delenv("P13_MLFLOW_DISABLED", raising=False)
    study = {
        "generation_id": "generation-001",
        "plan_sha256": "abc",
        "parametres": {"min_pmr": 3, "solve_seconds": 2, "dessin": "secret"},
        "duree_s": 1.25,
        "variantes": [
            {
                "id": "variante-01",
                "profil": "A",
                "indicateurs": {"total": 10, "pmr": 3},
            }
        ],
    }

    run_id = suivre_etude(study)
    assert run_id
    assert suivre_etude({**study, "analyse_id": "analyse-001"}) == run_id
    assert suivre_etude(
        {
            **study,
            "analyse_id": "analyse-001",
            "version_dvc": "dvc-v1",
            "run_id": run_id,
        }
    ) == run_id

    data = lire_metriques(run_id)
    assert data
    assert data["metrics"]["profil_A_total"] == 10
    assert data["metrics"]["temps_calcul_s"] == 1.25
    assert data["params"]["param_min_pmr"] == "3"
    assert "param_dessin" not in data["params"]
    assert data["tags"]["analyse_id"] == "analyse-001"
    assert data["tags"]["version_dvc"] == "dvc-v1"


def test_application_tracking_can_be_disabled(tmp_path, monkeypatch):
    monkeypatch.setenv("P13_MLFLOW_DISABLED", "1")
    assert suivre_etude({"generation_id": "generation-001"}) is None


def test_cli_writes_temporary_sqlite(tmp_path):
    rows = [
        {
            "plan": "plan.dxf",
            "plan_sha256": "abc",
            "mode": "avec_detection",
            "classe": "TOTAL",
            "seuil_iou": "0.5",
            "attendus": "1",
            "detectes": "1",
            "correctes": "1",
            "erronees": "",
            "manquees": "",
            "precision": "1",
            "rappel": "1",
            "f1": "1",
            "temps_calcul_s": "0.25",
        }
    ]
    write_csv(tmp_path / "evaluation_vision_modes.csv", OPENCV_COLUMNS, rows)
    uri = f"sqlite:///{tmp_path / 'mlflow.db'}"
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "suivi_mlflow.py"),
            "--tracking-uri",
            uri,
            "--resultats-dir",
            str(tmp_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "[OK]" in result.stdout

    from mlflow.tracking import MlflowClient

    runs = MlflowClient(tracking_uri=uri).search_runs(
        experiment_ids=[
            MlflowClient(tracking_uri=uri)
            .get_experiment_by_name("p13-detection-opencv")
            .experiment_id
        ]
    )
    assert runs
    assert any(run.data.metrics.get("total_precision") == 1 for run in runs)
