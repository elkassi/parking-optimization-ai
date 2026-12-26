from pathlib import Path

from streamlit.testing.v1 import AppTest

from parking.history import get_analysis, list_analyses


APP = Path(__file__).resolve().parents[1] / "app.py"


def test_saved_study_reopens_in_another_session(tmp_path, monkeypatch):
    db = tmp_path / "history.sqlite3"
    monkeypatch.setenv("PARKING_DB_PATH", str(db))
    ui = AppTest.from_file(str(APP), default_timeout=120).run()
    assert not ui.exception and not db.exists()
    ui.button(key="save_study").click().run()
    assert not ui.exception and ui.button(key="save_study").disabled
    saved = get_analysis(ui.session_state["saved_id"])
    assert saved["plan"]["fichier"] == "01_plan_test_m.dxf"
    assert len(saved["variantes"]) == 4
    ui.run()
    assert len(list_analyses()) == 1

    reopened = AppTest.from_file(str(APP), default_timeout=120).run()
    reopened.button(key="open_history").click().run()
    assert not reopened.exception
    studies = [s for s in reopened.selectbox if s.label == "Étude enregistrée"]
    assert studies[0].value == saved["analyse_id"]
    assert any("Télécharger l’étude JSON" == x.label for x in reopened.get("download_button"))
    assert len(list_analyses()) == 1
