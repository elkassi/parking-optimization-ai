"""Suivi MLflow visible dans Parkform : lecture ciblée par étude et résumé des expériences."""
from collections import OrderedDict
import hashlib
import json

import pytest
from fastapi.testclient import TestClient

import studio_api as studio
import suivi_mlflow
from parking import tracking_details


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(studio, "_cache", OrderedDict())
    with TestClient(studio.app, client=("127.0.0.1", 50000)) as client:
        yield client


@pytest.fixture
def mlflow_on(monkeypatch):
    pytest.importorskip("mlflow")
    monkeypatch.delenv("P13_MLFLOW_DISABLED", raising=False)


def _solve(client):
    payload = client.post("/studio-api/solve", data={"plan_id": "garage", "parametres": '{"angle":90}'}).json()
    assert payload["token"] and payload["tracking"]["run_id"] is None
    return payload


def _runs(experiment):
    from mlflow.tracking import MlflowClient

    client = MlflowClient(tracking_uri=tracking_details._uri())
    exp = client.get_experiment_by_name(experiment)
    return [] if exp is None else client.search_runs([exp.experiment_id])


def test_generation_alone_creates_no_run(client, mlflow_on):
    _solve(client)
    assert _runs("p13-etudes") == []
    assert not studio.history.database_path().exists()


def test_save_twice_gives_one_study_one_run_and_matching_counts(client, mlflow_on):
    payload = _solve(client)
    first = client.post(f"/studio-api/save/{payload['token']}").json()
    second = client.post(f"/studio-api/save/{payload['token']}").json()
    assert first["analyse_id"] == second["analyse_id"] and first["run_id"] == second["run_id"]
    assert first["run_id"] and len(_runs("p13-etudes")) == 1
    assert len(studio.history.list_analyses(10)) == 1

    detail = client.get(f"/studio-api/tracking/{first['analyse_id']}").json()
    assert detail["lecture"] == "ok" and detail["coherent"] is True
    assert detail["generation_id"] == first["generation_id"]
    assert {p["profil"] for p in detail["profils"]} == {v["profil"] for v in payload["variantes"]}
    for line in detail["profils"]:
        assert line["places_mlflow"] == line["places_sqlite"] and line["pmr_mlflow"] == line["pmr_sqlite"]
        assert line["concordant"] is True

    summary = client.get("/studio-api/tracking").json()
    assert summary["module"] == "disponible" and summary["etudes"]["runs"] == 1
    text = json.dumps(summary) + json.dumps(detail)
    assert "sqlite:" not in text and "mlflow.db" not in text and "parking.sqlite3" not in text


def test_disabled_tracking_keeps_saving_and_shows_sqlite_counts(client):
    payload = _solve(client)
    saved = client.post(f"/studio-api/save/{payload['token']}").json()
    assert saved["run_id"] is None and saved["suivi_mlflow"] == "desactive"
    detail = client.get(f"/studio-api/tracking/{saved['analyse_id']}").json()
    assert detail["lecture"] == "désactivé" and detail["run_id"] is None
    assert all(p["places_sqlite"] is not None and p["places_mlflow"] is None for p in detail["profils"])
    assert client.get("/studio-api/tracking").json()["module"] == "désactivé"
    assert client.get(f"/studio-api/export/{payload['token']}/json").status_code == 200


def test_unknown_or_invalid_study_is_404_without_creating_a_database(client):
    assert client.get("/studio-api/tracking/abc123").status_code == 404
    assert client.get("/studio-api/tracking/..%2Fsecret").status_code == 404
    assert not studio.history.database_path().exists()


def test_mismatched_run_hides_metrics(client, mlflow_on):
    from mlflow.tracking import MlflowClient

    saved = client.post(f"/studio-api/save/{_solve(client)['token']}").json()
    MlflowClient(tracking_uri=tracking_details._uri()).set_tag(saved["run_id"], "generation_id", "autre")
    detail = client.get(f"/studio-api/tracking/{saved['analyse_id']}").json()
    assert detail["lecture"] == "incoherent" and detail["coherent"] is False
    assert "generation_id" in detail["ecarts"] and detail["avertissement"]
    assert all(p["places_mlflow"] is None for p in detail["profils"])


def test_all_three_identifiers_missing_reports_verification_impossible(client, mlflow_on):
    from mlflow.tracking import MlflowClient

    saved = client.post(f"/studio-api/save/{_solve(client)['token']}").json()
    mlf = MlflowClient(tracking_uri=tracking_details._uri())
    for tag_key in ("generation_id", "plan_sha256", "analyse_id"):
        mlf.delete_tag(saved["run_id"], tag_key)

    detail = client.get(f"/studio-api/tracking/{saved['analyse_id']}").json()
    assert detail["lecture"] == "verification_impossible"
    assert detail["coherent"] is False
    assert detail["manquants"] == ["generation_id", "plan_sha256", "analyse_id"]
    assert "Vérification impossible" in detail["avertissement"]
    assert detail["temps_calcul_s"] is None
    assert all(p["places_sqlite"] is not None and p["places_mlflow"] is None for p in detail["profils"])
    assert all(p["pmr_sqlite"] is not None and p["pmr_mlflow"] is None for p in detail["profils"])


@pytest.mark.parametrize("missing_key", ["generation_id", "plan_sha256", "analyse_id"])
def test_single_missing_identifier_reports_verification_impossible_and_masks_metrics(
    client, mlflow_on, missing_key
):
    from mlflow.tracking import MlflowClient

    saved = client.post(f"/studio-api/save/{_solve(client)['token']}").json()
    MlflowClient(tracking_uri=tracking_details._uri()).delete_tag(saved["run_id"], missing_key)

    detail = client.get(f"/studio-api/tracking/{saved['analyse_id']}").json()
    assert detail["lecture"] == "verification_impossible"
    assert detail["coherent"] is False
    assert detail["manquants"] == [missing_key]
    assert "Vérification impossible" in detail["avertissement"]
    assert detail["temps_calcul_s"] is None
    assert all(p["places_mlflow"] is None and p["pmr_mlflow"] is None for p in detail["profils"])


def test_missing_identifier_on_sqlite_side_also_reports_verification_impossible(monkeypatch):
    monkeypatch.setattr(tracking_details.history, "database_path", lambda: type("P", (), {"is_file": lambda s: True})())
    monkeypatch.setattr(tracking_details.history, "get_analysis", lambda _: dict(
        analyse_id="a1", generation_id=None, plan_sha256="h1", run_id="r1", suivi_mlflow="lie",
        variantes=[dict(profil="A", indicateurs=dict(total=24, pmr=2))]))
    monkeypatch.setattr(tracking_details, "_etat_module", lambda: "disponible")
    monkeypatch.setattr(tracking_details, "lire_metriques", lambda _: dict(
        status="FINISHED", tags=dict(generation_id="g1", plan_sha256="h1", analyse_id="a1"),
        metrics=dict(profil_A_total=24.0, profil_A_pmr=2.0, temps_calcul_s=1.2)))

    detail = tracking_details.details_etude("a1")
    assert detail["lecture"] == "verification_impossible"
    assert detail["coherent"] is False
    assert detail["manquants"] == ["generation_id"]
    assert detail["temps_calcul_s"] is None
    assert detail["profils"][0]["places_mlflow"] is None


def test_missing_profile_is_reported_as_absent(monkeypatch):
    monkeypatch.setattr(tracking_details.history, "database_path", lambda: type("P", (), {"is_file": lambda s: True})())
    monkeypatch.setattr(tracking_details.history, "get_analysis", lambda _: dict(
        analyse_id="a1", generation_id="g1", plan_sha256="h1", run_id="r1", suivi_mlflow="lie",
        variantes=[dict(profil="A", indicateurs=dict(total=24, pmr=2)),
                   dict(profil="D", indicateurs=dict(total=24, pmr=2))]))
    monkeypatch.setattr(tracking_details, "_etat_module", lambda: "disponible")
    monkeypatch.setattr(tracking_details, "lire_metriques", lambda _: dict(
        status="FINISHED", tags=dict(generation_id="g1", plan_sha256="h1", analyse_id="a1"),
        metrics=dict(profil_A_total=24.0, profil_A_pmr=2.0)))
    detail = tracking_details.details_etude("a1")
    lines = {p["profil"]: p for p in detail["profils"]}
    assert set(lines) == {"A", "D"}
    assert lines["A"]["concordant"] is True
    assert lines["D"]["places_mlflow"] is None and lines["D"]["concordant"] is None


@pytest.mark.parametrize("value, expected", [
    ("", None),
    ("javascript:alert(1)", None),
    ("file:///C:/mlruns", None),
    ("http://user:secret@host:5000", None),
    ("http://:5000", None),
    ("http://127.0.0.1:", None),
    ("http://127.0.0.1:abc", None),
    ("http://127.0.0.1:0", None),
    ("http://127.0.0.1:65536", None),
    ("http://127.0.0.1:-5000", None),
    ("http://[::1", None),
    ("http://999.0.0.1:5000", None),
    ("http://0.0.0.0:5000", None),
    ("http://[::]:5000", None),
    ("http://-bad.example.org:5000", None),
    ("http://bad..example.org:5000", None),
    ("http://bad host:5000", None),
    ("http://12345:5000", None),
    ("http://localhost:5002/", "http://localhost:5002"),
    ("http://[::1]:5002/", "http://[::1]:5002"),
    ("http://127.0.0.1:5000/", "http://127.0.0.1:5000"),
    ("https://mlflow.example.org", "https://mlflow.example.org"),
])
def test_open_mlflow_only_for_valid_http_url(monkeypatch, value, expected):
    monkeypatch.setenv("P13_MLFLOW_UI", value)
    assert tracking_details.mlflow_ui() == expected


@pytest.mark.parametrize("bad_url", ["http://[::1", "http://127.0.0.1:abc", "http://:5000", "http://127.0.0.1:99999"])
def test_malformed_mlflow_ui_keeps_sqlite_consultation_accessible(client, mlflow_on, monkeypatch, bad_url):
    monkeypatch.setenv("P13_MLFLOW_UI", bad_url)
    saved = client.post(f"/studio-api/save/{_solve(client)['token']}").json()

    reopened = client.get(f"/analyses/{saved['analyse_id']}")
    assert reopened.status_code == 200
    assert [v["indicateurs"]["total"] for v in reopened.json()["variantes"]] == [24, 22, 23, 24]

    detail = client.get(f"/studio-api/tracking/{saved['analyse_id']}")
    assert detail.status_code == 200
    assert detail.json()["mlflow_ui"] is None
    assert detail.json()["lecture"] == "ok"

    summary = client.get("/studio-api/tracking")
    assert summary.status_code == 200
    assert summary.json()["mlflow_ui"] is None


def _fake_model(folder, version="1.0.0", wrong_hash=False):
    folder.mkdir(parents=True, exist_ok=True)
    binary = folder / "shape_classifier.joblib"
    binary.write_bytes(b"modele-de-test-non-charge")
    digest = hashlib.sha256(binary.read_bytes()).hexdigest()
    card = dict(
        version=version, date="2026-12-26T14:02:01", algorithme="RandomForestClassifier",
        parametres=dict(n_estimators=100, random_state=42),
        classes=["mur", "poteau", "porte", "escalier", "autre"],
        donnees=dict(sha256="d" * 64, nb_entrainement=450, nb_test=150, graine=42),
        metriques={"global": dict(precision=0.9, rappel=0.8, f1=0.85),
                   "par_classe": {"mur": dict(precision=1.0, rappel=0.9, f1=0.95)}},
        sha256_modele="0" * 64 if wrong_hash else digest,
    )
    (folder / "shape_classifier.json").write_text(json.dumps(card), encoding="utf-8")
    return card


def test_model_summary_reads_real_runs_only(client, mlflow_on, tmp_path, monkeypatch):
    import mlflow

    monkeypatch.setattr(tracking_details, "MODEL_DIR", tmp_path / "models")
    card = _fake_model(tmp_path / "models")
    before = client.get("/studio-api/tracking").json()["modele"]
    assert before["versions"] == [] and before["fiche_enregistree"] is False  # une fiche n'est pas un run

    mlflow.set_tracking_uri(tracking_details._uri())
    assert suivi_mlflow.suivi_modele(mlflow, tmp_path / "models") == 1
    assert suivi_mlflow.suivi_modele(mlflow, tmp_path / "models") == 0  # version déjà enregistrée
    model = client.get("/studio-api/tracking").json()["modele"]
    assert len(model["versions"]) == 1 and model["fiche_enregistree"] is True
    version = model["versions"][0]
    assert version["version"] == "1.0.0" and version["sha256_modele"] == card["sha256_modele"]
    assert version["donnees_sha256"] == card["donnees"]["sha256"]
    assert version["global"] == card["metriques"]["global"]
    assert version["par_classe"]["mur"] == card["metriques"]["par_classe"]["mur"]
    assert version["artefacts"] == dict(joblib=True, json=True)


def test_wrong_model_hash_is_not_recorded(mlflow_on, tmp_path):
    import mlflow

    _fake_model(tmp_path / "models", wrong_hash=True)
    mlflow.set_tracking_uri(tracking_details._uri())
    assert suivi_mlflow.suivi_modele(mlflow, tmp_path / "models") == -1
    assert _runs("p13-modele-formes") == []


def test_saved_study_without_run_never_borrows_latest_run(client, mlflow_on, monkeypatch):
    other = client.post(f"/studio-api/save/{_solve(client)['token']}").json()
    assert other["run_id"]
    monkeypatch.setattr(tracking_details.history, "get_analysis", lambda _: dict(
        analyse_id="x1", generation_id="g", plan_sha256="h", run_id=None, suivi_mlflow="erreur",
        variantes=[dict(profil="A", indicateurs=dict(total=24, pmr=2))]))
    detail = client.get("/studio-api/tracking/x1").json()
    assert detail["lecture"] == "aucun_run" and detail["run_id"] is None
    assert detail["profils"][0]["places_mlflow"] is None
