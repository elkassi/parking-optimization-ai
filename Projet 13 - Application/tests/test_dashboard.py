import io
import json
from dataclasses import replace
from pathlib import Path
from zipfile import ZipFile

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


def start():
    return AppTest.from_file(str(ROOT / "app.py"), default_timeout=120).run()


def test_export_follows_the_chosen_variants():
    app = start()
    study = app.session_state["result"]
    chosen = sorted(study.layouts, key=lambda x: x.profile)[1:3]
    app.multiselect[0].set_value([item.title for item in chosen]).run()
    assert not app.exception
    with ZipFile(io.BytesIO(app.session_state["dashboard_bundle"])) as archive:
        data = json.loads(archive.read("indicateurs.json"))
        names = sorted(n for n in archive.namelist() if n.endswith(".dxf"))
    assert names == sorted(f"{item.id}.dxf" for item in chosen)
    assert [v["indicateurs"] for v in data["variantes"]] == [study.indicators(item) for item in chosen]


def test_empty_choice_shows_a_message():
    app = start()
    app.multiselect[0].set_value([]).run()
    assert not app.exception
    assert any("au moins une variante" in item.value for item in app.info)
    assert not any(b.proto.label.startswith("Exporter les variantes choisies") for b in app.get("download_button"))


def test_angle_without_solution_is_flagged():
    app = start()
    study = app.session_state["result"]
    trials = ({**study.trials[0], "meilleure_capacite": 0}, *study.trials[1:])
    app.session_state["result"] = replace(study, trials=trials)
    app.run()
    assert not app.exception
    assert any("aucune solution" in item.value for item in app.warning)
