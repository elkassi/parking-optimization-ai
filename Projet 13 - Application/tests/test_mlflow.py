from contextlib import contextmanager
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from parking.suivi_application import lire_metriques, suivre_etude
from suivi_mlflow import main, suivi_modele, suivi_opencv, suivi_ortools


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


def write_model(directory, metadata):
    joblib = directory / "shape_classifier.joblib"
    joblib.write_bytes(b"fake sklearn model")
    metadata["sha256_modele"] = hashlib.sha256(joblib.read_bytes()).hexdigest()
    (directory / "shape_classifier.json").write_text(
        json.dumps(metadata, ensure_ascii=False),
        encoding="utf-8",
    )
    return metadata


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
    assert run45["tags"]["reference_v2"] == "absente"
    assert "grid_step" not in run45["params"]
    assert run45["params"]["min_pmr"] == 3
    assert run45["params"]["solve_seconds"] == 2
    assert run45["metrics"]["profil_A_capacite"] == 10
    assert run60["tags"]["statut"] == "Sans solution"
    assert "profil_A_capacite" not in run60["metrics"]


def test_ortools_v2_matches_real_export_and_rejects_stale_file(tmp_path):
    from comparer_ortools import export_report

    plan = {"plan_sha256": "abc", "fichier": "test.dxf"}

    def report(step, capacity):
        trial = {
            **plan, "grid_step_m": step, "angle_deg": 45, "faisable": True,
            "parametres": {"min_pmr": 2, "solve_seconds": 3},
            "statut": "Réalisable", "temps_calcul_s": 0.52,
            "variantes": [{
                "id": "variante-01", "profil": "A", "capacite": capacity,
                "pmr": 2, "circulation_sur_100": 72, "marche_pmr_m": 10, "score_sur_100": 75,
            }],
        }
        return {**plan, "grid_step_m": step, "essais": [trial]}

    data = {**plan, "v2": report(0.5, 10), "ameliore": report(0.25, 12)}
    export_report(data["ameliore"], tmp_path)
    path = tmp_path / "comparaison_v2_vs_ameliore_test.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    fake = FakeMlflow()
    assert suivi_ortools(fake, tmp_path) == 1
    baseline, improved, summary = fake.runs
    assert baseline["experiment"] == "p13-reference-v2"
    assert baseline["params"]["grid_step"] == 0.5
    assert improved["params"]["grid_step"] == 0.25
    assert improved["tags"]["reference_v2"] == "mesuree"
    assert improved["metrics"]["v2_capacite"] == 10
    assert improved["metrics"]["delta_capacite"] == 2
    assert str(path) in summary["artifacts"]

    data["ameliore"]["essais"][0]["temps_calcul_s"] += 1
    path.write_text(json.dumps(data), encoding="utf-8")
    stale = FakeMlflow()
    suivi_ortools(stale, tmp_path)
    assert len(stale.runs) == 2
    assert stale.runs[0]["tags"]["reference_v2"] == "incompatible"
    assert "v2_capacite" not in stale.runs[0]["metrics"]
    assert str(path) not in stale.runs[-1]["artifacts"]


def test_application_tracking_deduplicates_and_adds_save_context(tmp_path, monkeypatch):
    pytest.importorskip("mlflow")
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
    assert data["status"] == "FINISHED"
    assert suivre_etude({**study, "generation_id": "other", "run_id": run_id}) is None
    from mlflow.tracking import MlflowClient

    client = MlflowClient(tracking_uri=os.environ["MLFLOW_TRACKING_URI"])
    runs = client.search_runs([client.get_experiment_by_name("p13-etudes").experiment_id])
    assert len(runs) == 1 and runs[0].info.end_time is not None
    assert len(client.get_metric_history(run_id, "profil_A_total")) == 1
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
    pytest.importorskip("mlflow")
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


def test_model_cli_writes_temporary_sqlite_and_artifacts(tmp_path):
    pytest.importorskip("mlflow")
    model_dir = tmp_path / "modele"
    model_dir.mkdir()
    metadata = write_model(
        model_dir,
        {
            "version": "1.0.0",
            "date": "2026-12-27T10:00:00",
            "algorithme": "RandomForestClassifier",
            "parametres": {"n_estimators": 100, "random_state": 42},
            "classes": ["mur", "poteau", "porte", "escalier", "autre"],
            "donnees": {
                "sha256": "donnees-abc",
                "nb_entrainement": 120,
                "nb_test": 30,
                "graine": 42,
            },
            "metriques": {
                "global": {"precision": 0.8, "rappel": 0.7, "f1": 0.75},
                "par_classe": {
                    "mur": {"precision": 0.9, "rappel": 0.8, "f1": 0.85}
                },
            },
        },
    )
    uri = f"sqlite:///{tmp_path / 'mlflow.db'}"
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "suivi_mlflow.py"),
            "--modele",
            str(model_dir),
            "--tracking-uri",
            uri,
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "[OK]" in result.stdout

    from mlflow.tracking import MlflowClient

    client = MlflowClient(tracking_uri=uri)
    experiment = client.get_experiment_by_name("p13-modele-formes")
    runs = client.search_runs([experiment.experiment_id])
    assert len(runs) == 1
    run = runs[0]
    assert run.data.params["n_estimators"] == "100"
    assert run.data.params["random_state"] == "42"
    assert run.data.metrics["f1"] == 0.75
    assert run.data.metrics["f1_mur"] == 0.85
    assert run.data.tags["version"] == metadata["version"]
    assert run.data.tags["algorithme"] == metadata["algorithme"]
    assert run.data.tags["date"] == metadata["date"]
    assert run.data.tags["donnees_sha256"] == metadata["donnees"]["sha256"]
    assert run.data.tags["sha256_modele"] == metadata["sha256_modele"]
    assert run.data.tags["code_version"] != "inconnu"
    assert {item.path for item in client.list_artifacts(run.info.run_id)} == {
        "shape_classifier.joblib",
        "shape_classifier.json",
    }


def test_model_json_absent_is_ignored(tmp_path):
    pytest.importorskip("mlflow")
    model_dir = tmp_path / "modele"
    model_dir.mkdir()
    (model_dir / "shape_classifier.joblib").write_bytes(b"fake sklearn model")

    assert suivi_modele(__import__("mlflow"), model_dir) == 0


def test_model_missing_field_stays_unknown(tmp_path):
    pytest.importorskip("mlflow")
    model_dir = tmp_path / "modele"
    model_dir.mkdir()
    metadata = write_model(
        model_dir,
        {
            "version": "1.0.0",
            "algorithme": "RandomForestClassifier",
            "parametres": {"n_estimators": 100},
            "donnees": {"sha256": "donnees-abc"},
            "metriques": {
                "global": {"precision": 0.8},
                "par_classe": {"mur": {"precision": 0.9}},
            },
        },
    )
    uri = f"sqlite:///{tmp_path / 'mlflow.db'}"
    import mlflow

    mlflow.set_tracking_uri(uri)
    assert suivi_modele(mlflow, model_dir) == 1
    client = mlflow.tracking.MlflowClient(tracking_uri=uri)
    run = client.search_runs(
        [client.get_experiment_by_name("p13-modele-formes").experiment_id]
    )[0]
    assert run.data.tags["date"] == "inconnu"
    assert "random_state" not in run.data.params
    assert "rappel" not in run.data.metrics
    assert "rappel_mur" not in run.data.metrics
    assert run.data.tags["sha256_modele"] == metadata["sha256_modele"]


def test_model_hash_mismatch_is_not_registered(tmp_path, capsys):
    pytest.importorskip("mlflow")
    model_dir = tmp_path / "modele"
    model_dir.mkdir()
    metadata = write_model(model_dir, {"version": "1.0.0"})
    metadata["sha256_modele"] = "mauvaise-empreinte"
    (model_dir / "shape_classifier.json").write_text(
        json.dumps(metadata),
        encoding="utf-8",
    )

    import mlflow

    mlflow.set_tracking_uri(f"sqlite:///{tmp_path / 'mlflow.db'}")
    assert suivi_modele(mlflow, model_dir) == -1
    assert "Empreinte du modèle différente" in capsys.readouterr().out
    client = mlflow.tracking.MlflowClient(tracking_uri=mlflow.get_tracking_uri())
    assert client.get_experiment_by_name("p13-modele-formes") is None


def test_model_same_version_is_not_registered_twice(tmp_path):
    pytest.importorskip("mlflow")
    model_dir = tmp_path / "modele"
    model_dir.mkdir()
    write_model(model_dir, {"version": "1.0.0"})
    uri = f"sqlite:///{tmp_path / 'mlflow.db'}"
    import mlflow

    mlflow.set_tracking_uri(uri)
    assert suivi_modele(mlflow, model_dir) == 1
    assert suivi_modele(mlflow, model_dir) == 0
    client = mlflow.tracking.MlflowClient(tracking_uri=uri)
    experiment = client.get_experiment_by_name("p13-modele-formes")
    assert len(client.search_runs([experiment.experiment_id])) == 1


def test_model_main_without_mlflow_is_non_blocking(tmp_path, monkeypatch, capsys):
    real_import = __import__

    def unavailable(name, *args, **kwargs):
        if name == "mlflow":
            raise ImportError("mlflow indisponible")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr("builtins.__import__", unavailable)
    assert main(
        [
            "--modele",
            str(tmp_path),
            "--tracking-uri",
            f"sqlite:///{tmp_path / 'mlflow.db'}",
        ]
    ) == 2
    assert "MLflow non installé" in capsys.readouterr().out
