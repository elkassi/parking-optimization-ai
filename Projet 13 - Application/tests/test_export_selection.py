import io
import json
from dataclasses import replace
from pathlib import Path
from zipfile import ZipFile

import pytest
from pypdf import PdfReader
from streamlit.testing.v1 import AppTest

from parking.exports import VALIDATION

ROOT = Path(__file__).resolve().parents[1]
COMPARE = "Comparer les trois meilleures implantations"


def check_bundle(state, expected):
    study = state["result"]
    with ZipFile(io.BytesIO(state["selection_bundle"])) as archive:
        data = json.loads(archive.read("indicateurs.json"))
        assert [v["indicateurs"] for v in data["variantes"]] == [study.indicators(x) for x in expected]
        assert sorted(n for n in archive.namelist() if n.endswith(".dxf")) == sorted(f"{x.id}.dxf" for x in expected)
        report = PdfReader(io.BytesIO(archive.read("Resultat attendu - Projet 13.pdf")))
    pages = [page.extract_text() for page in report.pages]
    assert len(pages) == len(expected) + 1
    assert all(VALIDATION in page for page in pages)
    for layout, page in zip(expected, pages[1:]):
        assert layout.title in page
        assert f"{layout.count} places" in page


@pytest.mark.parametrize("available", [4, 3, 2, 1])
def test_export_matches_compared_variants(available):
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=120).run()
    study = app.session_state["result"]
    app.session_state["result"] = replace(study, layouts=study.layouts[:available])
    app.chat_input[0].set_value(COMPARE).run()
    assert not app.exception
    expected = sorted(study.layouts[:available], key=lambda x: (-x.score, -x.count, x.profile))[:3]
    check_bundle(app.session_state, expected)
    assert any(f"Seulement {available}" in item.value for item in app.info) == (available < 3)


def start():
    return AppTest.from_file(str(ROOT / "app.py"), default_timeout=120).run()


def test_no_variant_offers_no_export():
    app = start()
    app.session_state["result"] = replace(app.session_state["result"], layouts=())
    app.run()
    assert not app.exception
    assert any("Aucune variante" in item.value for item in app.warning)
    assert not app.get("download_button")


def test_all_variants_then_new_calculation():
    app = start()
    app.chat_input[0].set_value("Comparer les variantes").run()
    study = app.session_state["result"]
    check_bundle(app.session_state, sorted(study.layouts, key=lambda x: (-x.score, -x.count, x.profile)))
    previous = app.session_state["selection_bundle"]
    next(b for b in app.button if b.label == "Générer les variantes").click().run()
    assert not app.exception
    assert "selection_bundle" not in app.session_state
    app.chat_input[0].set_value(COMPARE).run()
    assert app.session_state["selection_bundle"] != previous


def compare_and_check(app):
    app.chat_input[0].set_value(COMPARE).run()
    assert not app.exception
    study = app.session_state["result"]
    check_bundle(app.session_state, sorted(study.layouts, key=lambda x: (-x.score, -x.count, x.profile))[:3])


def test_exports_follow_new_pmr_minimum():
    app = start()
    compare_and_check(app)
    app.chat_input[0].set_value("Prévoir 3 places PMR").run()
    assert app.session_state["result"].settings.min_pmr == 3
    compare_and_check(app)


def test_exports_follow_plan_change():
    app = start()
    compare_and_check(app)
    before = app.session_state["result"].plan.name
    app.selectbox[0].set_value(app.selectbox[0].options[1]).run()
    if app.session_state["last_inputs"][0] == before:
        next(b for b in app.button if b.label == "Générer les variantes").click().run()
    assert app.session_state["result"].plan.name != before
    compare_and_check(app)
