from pathlib import Path
import sys
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

from parking import catalog
from parking.cad import load_plan
from parking.dataset import build_dataset
from parking.history import register_dataset, save_analysis
from parking.models import Settings
from parking.optimize import analyse


EXAMPLES = Path(__file__).resolve().parents[1] / "exemples"


@pytest.fixture
def database(monkeypatch, tmp_path):
    path = tmp_path / "admin.sqlite3"
    monkeypatch.setenv("PARKING_DB_PATH", str(path))
    return path


def admin():
    return AppTest.from_string("from parking.history_ui import show_admin\nshow_admin()", default_timeout=15).run()


def test_empty_catalog_does_not_create_database(database):
    ui = admin()
    assert not ui.exception
    assert [m.value for m in ui.metric] == ["0"] * 4
    assert any("Aucune version indexée" in line.value for line in ui.caption)
    for label in ("Plans", "Études"):
        ui.get("button_group")[0].set_value(label).run()
        assert ui.info and not ui.exception
    assert not database.exists()


def test_catalog_preserves_original_study_and_shows_units(database, monkeypatch):
    plans = build_dataset(EXAMPLES)["plans"]
    source = EXAMPLES / plans[0]["fichier"]
    raw = source.read_bytes()
    settings = Settings(variants=1, angle=90)
    result = analyse(load_plan(source.name, raw, settings), settings)
    tracker = SimpleNamespace(suivre_etude=lambda data: "run-test")
    monkeypatch.setitem(sys.modules, "parking.suivi_application", tracker)
    saved = save_analysis(result, raw)
    assert saved["version_dvc"] is None
    register_dataset("jeu-test", plans)
    register_dataset("version récente", plans)
    before = database.read_bytes()

    ui = admin()
    assert not ui.exception
    assert [m.value for m in ui.metric] == ["3", "2", "1", "1"]
    assert ui.selectbox[0].value == "version récente"
    ui.selectbox[0].select("jeu-test").run()
    assert not ui.exception
    table = ui.dataframe[0].value
    assert table["Unité source"].tolist() == ["m", "cm", "mm"]
    assert table["Largeur (m)"].tolist() == [34] * 3
    assert table["Hauteur (m)"].tolist() == [22] * 3

    ui.get("button_group")[0].set_value("Plans").run()
    assert not ui.exception
    assert ui.dataframe[0].value["Études"].sum() == 1
    assert ui.dataframe[0].value["Versions DVC"].tolist() == [2, 2, 2]

    ui.get("button_group")[0].set_value("Études").run()
    assert not ui.exception
    assert ui.selectbox[0].value == saved["analyse_id"]
    assert any("Aucune version DVC associée" in line.value for line in ui.caption)
    assert any("run-test" in line.value and saved["generation_id"] in line.value for line in ui.text)
    assert ui.dataframe[0].value["Places"].tolist() == [result.layouts[0].count]
    assert database.read_bytes() == before


def test_pages_and_version_queries(database):
    for number in range(21):
        register_dataset(str(number), [{
            "fichier": f"garage-{number}.dxf", "sha256": f"{number:064x}",
            "unite_source": "m", "largeur_m": 34, "hauteur_m": 22,
        }])
    assert len(catalog.list_versions(20, 20)) == 1
    assert catalog.version_plans("' OR 1=1 --") == []
    ui = admin()
    ui.get("button_group")[0].set_value("Plans").run()
    first = ui.dataframe[0].value
    assert len(first) == 20
    ui.number_input[0].set_value(2).run()
    assert not ui.exception
    last = ui.dataframe[0].value
    assert len(last) == 1
    assert set(first["SHA-256"]).isdisjoint(last["SHA-256"])
