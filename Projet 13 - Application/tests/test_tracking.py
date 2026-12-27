"""Contrat interbranches. Le substitut MLflow vit uniquement pendant le test."""

from contextlib import closing
from hashlib import sha256
from pathlib import Path
import sqlite3
import sys

import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

import parking_api
from gerer_donnees import index_dataset
from parking.cad import load_plan
from parking.dataset import write_dataset
from parking.history import HistoryError, get_analysis, list_analyses, save_analysis, start_generation
from parking.models import Settings
from parking.optimize import analyse


APP = Path(__file__).resolve().parents[1]
GARAGE = APP / "exemples/01_plan_test_m.dxf"
RAW = GARAGE.read_bytes()


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "etudes.sqlite3"
    monkeypatch.setenv("PARKING_DB_PATH", str(path))
    monkeypatch.setenv("P13_MLFLOW_DISABLED", "1")
    return path


@pytest.fixture(scope="module")
def result():
    settings = Settings(angle=90, variants=1)
    return analyse(load_plan(GARAGE.name, RAW, settings), settings)


def install(monkeypatch, function):
    # Conserver les autres imports du module, dont lire_metriques dans Streamlit.
    monkeypatch.setattr("parking.suivi_application.suivre_etude", function)


def index(tmp_path):
    target = tmp_path / "garage.json"
    write_dataset(GARAGE.parent, target)
    target.with_suffix(".json.dvc").write_bytes((APP / "donnees/garage.json.dvc").read_bytes())
    return index_dataset(target, GARAGE.parent)


def test_api_tracks_after_commit_and_never_on_read_or_export(db, tmp_path, monkeypatch):
    version = index(tmp_path)
    calls = []

    def record(payload):
        calls.append(payload)
        # Un autre client peut lire l'étude et obtenir un verrou d'écriture.
        with closing(sqlite3.connect(db, timeout=0)) as other:
            other.execute("BEGIN IMMEDIATE")
            assert other.execute("SELECT analyse_id FROM analyses").fetchone() == (payload["analyse_id"],)
        return "run-api"

    install(monkeypatch, record)
    files = {"fichier": ("prive.dxf", RAW)}
    data = {"parametres": '{"angle":90,"variants":1,"layer_overrides":{"prive":"ignore"}}'}
    with TestClient(parking_api.app, client=("127.0.0.1", 50000)) as client:
        response = client.post("/analyser", files=files, data=data)
        assert response.status_code == 200
        saved = response.json()
        assert saved["suivi_mlflow"] == "lie" and saved["run_id"] == "run-api"
        assert saved["version_dvc"] == version
        assert client.get("/analyses/" + saved["analyse_id"]).json() == saved
        summary, = client.get("/analyses").json()
        for key in ("analyse_id", "generation_id", "version_dvc", "run_id", "suivi_mlflow"):
            assert summary[key] == saved[key]
        assert client.post("/exporter/dxf", files=files, data=data).status_code == 200
    call, = calls
    assert call["generation_id"] == saved["generation_id"]
    assert call["version_dvc"] == version and call["plan_sha256"] == sha256(RAW).hexdigest()
    assert call["run_id"] is None and call["temps_secondes"] >= 0
    assert call["parametres"]["angle"] == 90 and "prive" not in repr(call)
    assert set(call["variantes"][0]) == {"profil", "id", "indicateurs"}
    assert call["variantes"][0]["indicateurs"] == saved["variantes"][0]["indicateurs"]


def test_ui_one_generation_per_calculation_including_assistant(db, tmp_path, monkeypatch):
    version = index(tmp_path)
    calls = []

    def record(payload):
        calls.append(payload)
        return payload["run_id"] or "run-" + payload["generation_id"]

    install(monkeypatch, record)
    ui = AppTest.from_file(str(APP / "app.py"), default_timeout=120).run()
    assert not ui.exception
    first, = calls
    assert first["version_dvc"] == version
    assert first["analyse_id"] is first["run_id"] is None
    assert not list_analyses()
    ui.run()
    ui.chat_input[0].set_value("Comparer les trois meilleures implantations").run()
    assert len(calls) == 1
    ui.button(key="save_study").click().run()
    ui.run()
    assert not ui.exception and ui.button(key="save_study").disabled
    saved = get_analysis(ui.session_state["saved_id"])
    assert len(calls) == 2
    assert calls[1]["analyse_id"] == saved["analyse_id"]
    assert calls[1]["run_id"] == saved["run_id"] == "run-" + first["generation_id"]
    assert calls[1]["generation_id"] == first["generation_id"]
    ui.chat_input[0].set_value("Ajouter 3 places réservées aux PMR").run()
    assert not ui.exception and not ui.button(key="save_study").disabled
    assert len(calls) == 3 and calls[2]["parametres"]["min_pmr"] == 5
    assert calls[2]["generation_id"] != first["generation_id"]
    ui.chat_input[0].set_value("Prévoir 20 places PMR").run()
    assert len(calls) == 3  # Demande refusée, étude précédente conservée.
    ui.button(key="save_study").click().run()
    assert len(calls) == 4 and len(list_analyses()) == 2
    next(b for b in ui.button if b.label == "Générer les variantes").click().run()
    assert len(calls) == 5 and calls[-1]["generation_id"] != calls[2]["generation_id"]
    ui.button(key="open_admin").click().run()
    assert not ui.exception and len(calls) == 5


@pytest.mark.parametrize(("failure", "status"), [
    ("missing", "indisponible"), ("disabled", "desactive"), ("offline", "erreur"),
])
def test_optional_tracking_preserves_local_study(db, monkeypatch, result, failure, status):
    def offline(payload):
        raise ConnectionError("INDISPONIBLE")

    if failure == "missing":
        monkeypatch.setitem(sys.modules, "parking.suivi_application", None)
    else:
        install(monkeypatch, offline if failure == "offline" else lambda payload: None)
    saved = save_analysis(result, RAW)
    assert saved["suivi_mlflow"] == status and saved["run_id"] is None
    assert saved["version_dvc"] is None
    assert list_analyses()[0]["suivi_mlflow"] == status
    assert get_analysis(saved["analyse_id"])["suivi_mlflow"] == status


def test_idempotent_save_retains_initial_version_and_run(db, tmp_path, result, monkeypatch):
    calls = []

    def record(payload):
        calls.append(payload)
        return "first" if payload["analyse_id"] is None else "wrong-id"

    install(monkeypatch, record)
    generation = start_generation(result, RAW)
    assert not db.exists()
    index(tmp_path)  # L'indexation ne doit pas réécrire les conditions du calcul.
    with pytest.raises(HistoryError):
        save_analysis(result, b"autre plan", generation=generation)
    saved = save_analysis(result, RAW, generation=generation)
    second = save_analysis(result, RAW, generation=generation)
    assert second["analyse_id"] == saved["analyse_id"]
    assert second["version_dvc"] is None
    assert second["run_id"] == "first" and second["suivi_mlflow"] == "liaison_incomplete"
    assert len(calls) == 2 and len(list_analyses()) == 1


def test_no_write_during_legacy_read_and_no_retroactive_tracking(db, result):
    old = save_analysis(result, RAW)
    with closing(sqlite3.connect(db)) as con, con:
        con.execute("DROP TABLE suivi_analyses")
    initial = db.read_bytes()
    row, = list_analyses()
    assert get_analysis(old["analyse_id"])["generation_id"] is None
    assert row["suivi_mlflow"] == "historique"
    assert db.read_bytes() == initial
    new = save_analysis(result, RAW)
    assert new["generation_id"] and len(list_analyses()) == 2
    assert get_analysis(old["analyse_id"])["run_id"] is None
    assert get_analysis(old["analyse_id"])["suivi_mlflow"] == "historique"


def test_unknown_plan_and_offline_tracker_after_generation(db, tmp_path, monkeypatch):
    index(tmp_path)
    source = APP / "exemples/plan_vision.dxf"
    raw = source.read_bytes()
    settings = Settings(angle=90, variants=1, vision=True)
    analysis = analyse(load_plan(source.name, raw, settings), settings)
    install(monkeypatch, lambda payload: "run-vision")
    generation = start_generation(analysis, raw)
    assert generation.version_dvc is None
    monkeypatch.setitem(sys.modules, "parking.suivi_application", None)
    saved = save_analysis(analysis, raw, generation=generation)
    assert saved["suivi_mlflow"] == "liaison_incomplete"
    assert saved["version_dvc"] is None
    assert get_analysis(saved["analyse_id"])["run_id"] == "run-vision"


def test_failed_link_does_not_undo_committed_study(db, result, monkeypatch):
    def break_link(payload):
        with closing(sqlite3.connect(db)) as con:
            con.execute("""CREATE TRIGGER bloquer BEFORE UPDATE ON suivi_analyses
                           BEGIN SELECT RAISE(ABORT, 'erreur'); END""")
        return "run-api"

    install(monkeypatch, break_link)
    saved = save_analysis(result, RAW)
    assert saved["suivi_mlflow"] == "en_attente"
    assert get_analysis(saved["analyse_id"])["suivi_mlflow"] == "en_attente"
    assert len(list_analyses()) == 1
