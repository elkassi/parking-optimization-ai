from pathlib import Path
import json

import pytest
from streamlit.testing.v1 import AppTest

from parking import frontend
from parking.frontend import read_model_info

APP = str(Path(__file__).resolve().parents[1] / "app.py")

SAMPLE_CARD = {
    "version": "1.0.0",
    "date": "2026-12-26T14:02:01",
    "algorithme": "RandomForestClassifier",
    "donnees": {"nb_entrainement": 450, "nb_test": 150, "graine": 42, "sha256": "a" * 64},
    "metriques": {
        "global": {"precision": 1.0, "rappel": 1.0, "f1": 1.0},
        "par_classe": {
            "mur": {"precision": 1.0, "rappel": 1.0, "f1": 1.0},
            "poteau": {"precision": 0.98, "rappel": 0.97, "f1": 0.975},
        },
    },
    "sha256_modele": "b" * 64,
}


def test_fiche_modele(tmp_path):
    path = tmp_path / "modele.json"
    assert read_model_info(path) is None
    path.write_text('{"version": "1.0"}', encoding="utf-8")
    assert read_model_info(path)["version"] == "1.0"
    for invalid in ("{", "[]"):
        path.write_text(invalid, encoding="utf-8")
        with pytest.raises(ValueError):
            read_model_info(path)


def test_accueil_et_choix_des_variantes():
    app = AppTest.from_file(APP, default_timeout=120).run()
    assert not app.exception
    assert app.tabs[0].label == "Accueil"
    choice = next(m for m in app.multiselect if m.label == "Variantes à exporter")
    assert choice.value
    choice.set_value([]).run()
    assert any("au moins une variante" in item.value for item in app.info)


def test_accueil_lit_metriques_global_et_par_classe(monkeypatch, tmp_path):
    card_path = tmp_path / "shape_classifier.json"
    card_path.write_text(json.dumps(SAMPLE_CARD), encoding="utf-8")
    monkeypatch.setattr(frontend, "read_model_info", lambda: read_model_info(card_path))

    app = AppTest.from_file(APP, default_timeout=120).run()
    assert not app.exception
    assert any("RandomForestClassifier" in item.value for item in app.markdown)
    assert any("formes synthétiques" in item.value for item in app.caption)
