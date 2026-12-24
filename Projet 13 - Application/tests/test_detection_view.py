from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


def start():
    return AppTest.from_file(str(ROOT / "app.py"), default_timeout=120).run()


def test_both_views_are_shown():
    app = start()
    next(t for t in app.toggle if t.label == "Comparer sans et avec détection").set_value(True).run()
    assert not app.exception
    texts = [item.value for item in app.markdown]
    assert "**Sans détection**" in texts and "**Avec OpenCV**" in texts


def test_angle_filter_can_be_emptied():
    app = start()
    next(m for m in app.multiselect if m.label == "Angles à comparer").set_value([]).run()
    assert not app.exception
    assert any("au moins un angle" in item.value for item in app.info)


def test_missing_modules_are_announced():
    app = start()
    assert any("Suivi MLflow" in item.value for item in app.markdown)
