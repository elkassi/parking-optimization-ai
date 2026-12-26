from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from parking.frontend import read_model_info

APP = str(Path(__file__).resolve().parents[1] / "app.py")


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
