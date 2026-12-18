from contextlib import closing
import sqlite3
from pathlib import Path

import pytest

from parking.cad import load_plan
from parking.history import HistoryError, get_analysis, list_analyses, save_analysis
from parking.models import Settings
from parking.optimize import analyse


GARAGE = Path(__file__).resolve().parents[1] / "exemples" / "01_plan_test_m.dxf"


@pytest.fixture
def database(monkeypatch, tmp_path):
    path = tmp_path / "local" / "history.sqlite3"
    monkeypatch.setenv("PARKING_DB_PATH", str(path))
    return path


def test_roll_back_the_whole_analysis_if_a_variant_fails(database):
    contents = GARAGE.read_bytes()
    settings = Settings(variants=2, angle=90)
    result = analyse(load_plan(GARAGE.name, contents, settings), settings)
    assert len(result.layouts) == 2
    assert list_analyses() == []
    with closing(sqlite3.connect(database)) as db:
        db.execute("""CREATE TRIGGER simuler_erreur BEFORE INSERT ON variantes
                      WHEN NEW.position = 1 BEGIN SELECT RAISE(ABORT, 'erreur'); END""")
        with pytest.raises(HistoryError):
            save_analysis(result, contents)
        assert db.execute("SELECT COUNT(*) FROM plans").fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM analyses").fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM variantes").fetchone()[0] == 0


def test_no_solution_still_preserves_the_diagnostic(database):
    contents = GARAGE.read_bytes()
    settings = Settings(aisle_width=8)
    result = analyse(load_plan(GARAGE.name, contents, settings), settings)
    saved = save_analysis(result, contents)
    row, = list_analyses()
    assert row["meilleure_capacite"] == row["nb_variantes"] == 0
    assert saved["variantes"] == []
    assert get_analysis(row["analyse_id"])["observations"] == list(result.notes)
