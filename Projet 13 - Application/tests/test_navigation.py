from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


def start():
    return AppTest.from_file(str(ROOT / "app.py"), default_timeout=120).run()


def generate(app):
    next(b for b in app.button if b.label == "Générer les variantes").click().run()


def test_tabs_include_exports():
    app = start()
    assert not app.exception
    assert [tab.label for tab in app.tabs] == ["Accueil", "Implantations", "Comparaison", "Tableau de bord", "Lecture du plan", "Exports"]


def test_import_without_file_explains_the_steps():
    app = start()
    app.selectbox[0].set_value("Importer mon plan").run()
    assert not app.exception
    assert any("DXF ou DWG" in item.value for item in app.markdown)


def test_changed_settings_then_wrong_unit():
    app = start()
    unit = next(box for box in app.selectbox if box.label == "Unité du dessin")
    unit.set_value("Millimètres (mm)").run()
    assert any("paramètres ont changé" in item.value for item in app.info)
    generate(app)
    assert not app.exception
    assert any("n’a pas pu être analysé" in item.value for item in app.error)
    assert any("Comment corriger" in item.value for item in app.info)
