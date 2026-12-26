from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sqlite3

import pytest
from shapely.geometry import shape

from gerer_donnees import index_dataset
from parking.cad import load_plan
from parking.dataset import build_dataset, write_dataset
from parking.history import get_analysis, register_dataset, save_analysis
from parking.models import PlanError, Settings
from parking.optimize import analyse


EXAMPLES = Path(__file__).resolve().parents[1] / "exemples"


def test_normalized_garage():
    dataset = build_dataset(EXAMPLES)
    assert dataset["schema"] == 1
    plans = dataset["plans"]
    assert [row["fichier"] for row in plans] == [
        "01_plan_test_m.dxf", "02_plan_test_cm.dxf", "03_plan_test_mm.dxf"
    ]
    assert [row["unite_source"] for row in plans] == ["m", "cm", "mm"]
    for row in plans:
        assert row["sha256"] == sha256((EXAMPLES / row["fichier"]).read_bytes()).hexdigest()
        assert (row["largeur_m"], row["hauteur_m"]) == pytest.approx((34, 22), abs=0.001)
        assert shape(row["emprise_m"]).bounds == pytest.approx((0, 0, 34, 22), abs=0.001)
        assert row["elements"] == plans[0]["elements"]
    door = next(item for item in plans[0]["elements"] if item["id"] == "D01")
    assert door["categorie"] == "porte"
    assert shape(door["geometrie_m"]).bounds == pytest.approx((6.5, 20.7, 6.5, 21.6), abs=0.001)


def test_reproducible_dataset(tmp_path):
    target = tmp_path / "donnees" / "garage.json"
    write_dataset(EXAMPLES, target)
    contents = target.read_bytes()
    assert contents.endswith(b"\n") and b"\r" not in contents
    assert json.loads(contents) == build_dataset(EXAMPLES)
    write_dataset(EXAMPLES, target)
    assert target.read_bytes() == contents


def test_wrong_source_unit_preserves_previous_dataset(tmp_path):
    metres = (EXAMPLES / "01_plan_test_m.dxf").read_bytes()
    (tmp_path / "01_plan_test_m.dxf").write_bytes(metres)
    (tmp_path / "02_plan_test_cm.dxf").write_bytes(metres)
    target = tmp_path / "garage.json"
    target.write_bytes(b"{}")
    with pytest.raises(PlanError, match="02_plan_test_cm"):
        write_dataset(tmp_path, target)
    assert target.read_bytes() == b"{}"


def test_version_is_verified_then_linked_by_file_digest(tmp_path, monkeypatch):
    path = tmp_path / "data.sqlite3"
    monkeypatch.setenv("PARKING_DB_PATH", str(path))
    target = tmp_path / "garage.json"
    shutil.copyfile(EXAMPLES.parent / "donnees" / "garage.json.dvc", tmp_path / "garage.json.dvc")
    write_dataset(EXAMPLES, target)
    contents = (EXAMPLES / "01_plan_test_m.dxf").read_bytes()
    settings = Settings(variants=1, angle=90)
    result = analyse(load_plan("autre_nom.dxf", contents, settings), settings)
    version = index_dataset(target, EXAMPLES)
    assert index_dataset(target, EXAMPLES) == version
    first = save_analysis(result, contents)
    assert first["version_dvc"] == version
    assert first["plan"]["fichier"] == "autre_nom.dxf"
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT COUNT(*) FROM plans").fetchone()[0] == 3
        assert db.execute("SELECT COUNT(*) FROM jeux").fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM jeu_plans").fetchone()[0] == 3
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
    register_dataset("version-test", build_dataset(EXAMPLES)["plans"])
    second = save_analysis(result, contents)
    assert second["version_dvc"] == "version-test"
    assert get_analysis(first["analyse_id"])["version_dvc"] == version
    index_dataset(target, EXAMPLES)
    assert save_analysis(result, contents)["version_dvc"] == version
    assert get_analysis(second["analyse_id"])["version_dvc"] == "version-test"


def test_modified_dataset_cannot_be_registered(tmp_path, monkeypatch):
    path = tmp_path / "data.sqlite3"
    monkeypatch.setenv("PARKING_DB_PATH", str(path))
    target = tmp_path / "garage.json"
    shutil.copyfile(EXAMPLES.parent / "donnees" / "garage.json.dvc", tmp_path / "garage.json.dvc")
    write_dataset(EXAMPLES, target)
    target.write_bytes(target.read_bytes().replace(b"34.0", b"35.0"))
    with pytest.raises(ValueError, match="version DVC"):
        index_dataset(target, EXAMPLES)
    assert not path.exists()
