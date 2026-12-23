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


@pytest.mark.parametrize("available", [4, 2])
def test_export_matches_compared_variants(available):
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=120).run()
    study = app.session_state["result"]
    app.session_state["result"] = replace(study, layouts=study.layouts[:available])
    app.chat_input[0].set_value(COMPARE).run()
    assert not app.exception
    expected = sorted(study.layouts[:available], key=lambda x: (-x.score, -x.count, x.profile))[:3]
    check_bundle(app.session_state, expected)
    assert any("Seulement 2" in item.value for item in app.info) == (available == 2)
