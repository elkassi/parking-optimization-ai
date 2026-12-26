"""Vérifier le diagnostic indépendamment de l’installation de DVC."""

from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
import sys

import pytest

from gerer_donnees import index_dataset
from parking.dataset import write_dataset
from parking.dvc_status import dataset_status, read_pointer


APP = Path(__file__).resolve().parents[1]


@pytest.fixture
def garage(tmp_path, monkeypatch):
    target = tmp_path / "app/donnees/garage.json"
    target.parent.mkdir(parents=True)
    shutil.copyfile(APP / "donnees/garage.json.dvc", target.with_suffix(".json.dvc"))
    monkeypatch.setenv("PARKING_DB_PATH", str(tmp_path / "test.sqlite3"))
    return target


def test_file_cache_and_sqlite_have_independent_states(garage, tmp_path):
    db = tmp_path / "test.sqlite3"
    initial = dataset_status(garage)
    assert initial["pointeur"] == "valide"
    assert initial["fichier"] == initial["cache"] == initial["index"] == "absent"
    write_dataset(APP / "exemples", garage)
    assert dataset_status(garage)["fichier"] == "vérifié"
    assert not db.exists() and not (tmp_path / ".dvc").exists()

    digest, _ = read_pointer(garage)
    obj = tmp_path / ".dvc/cache/files/md5" / digest[:2] / digest[2:]
    obj.parent.mkdir(parents=True)
    shutil.copyfile(garage, obj)
    assert dataset_status(garage)["cache"] == "vérifié"
    assert not db.exists()

    version = index_dataset(garage, APP / "exemples")
    previous = db.read_bytes()
    ready = dataset_status(garage)
    assert ready["version_dvc"] == version and ready["indexe"]
    assert ready["index"] == "indexé"
    garage.write_bytes(b"X" + garage.read_bytes()[1:])
    changed = dataset_status(garage)
    assert changed["fichier"] == "modifié" and changed["cache"] == "vérifié"
    assert changed["indexe"] and db.read_bytes() == previous


def test_cache_dir_resolves_relative_to_local_configuration(garage, tmp_path):
    dvc = tmp_path / ".dvc"
    dvc.mkdir()
    (dvc / "config").write_text("[cache]\ndir = cache-partage\n")
    (dvc / "config.local").write_text("[cache]\ndir = ../mon-cache\n")
    digest, _ = read_pointer(garage)
    obj = tmp_path / "mon-cache/files/md5" / digest[:2] / digest[2:]
    write_dataset(APP / "exemples", obj)
    assert dataset_status(garage)["cache"] == "vérifié"
    obj.write_bytes(b"tronque")
    assert dataset_status(garage)["cache"] == "modifié"


@pytest.mark.parametrize("text", [None, "outs: [", "outs: []", "outs: [{md5: ../invalide}]"])
def test_missing_or_invalid_pointer_does_not_create_a_database(garage, tmp_path, text):
    pointer = garage.with_suffix(".json.dvc")
    if text is None:
        pointer.unlink()
    else:
        pointer.write_text(text)
    status = dataset_status(garage)
    assert status["pointeur"] == ("absent" if text is None else "invalide")
    assert status["version_dvc"] is None and not status["indexe"]
    assert not (tmp_path / "test.sqlite3").exists()


def test_database_or_dependency_unavailable(garage, tmp_path, monkeypatch):
    db = tmp_path / "test.sqlite3"
    db.write_bytes(b"corrompu")
    assert dataset_status(garage)["index"] == "indisponible"
    assert db.read_bytes() == b"corrompu"
    monkeypatch.setitem(sys.modules, "yaml", None)
    assert dataset_status(garage)["pointeur"] == "indisponible"


@pytest.mark.parametrize("damage", ["DELETE FROM jeu_plans WHERE unite_source = 'mm'",
                                    "UPDATE jeu_plans SET largeur_m=3400 WHERE unite_source='cm'"])
def test_partial_index_is_not_reported_as_ready(garage, tmp_path, damage):
    write_dataset(APP / "exemples", garage)
    index_dataset(garage, APP / "exemples")
    with closing(sqlite3.connect(tmp_path / "test.sqlite3")) as db, db:
        db.execute(damage)
    status = dataset_status(garage)
    assert not status["indexe"] and status["index"] == "incomplet"
    index_dataset(garage, APP / "exemples")
    assert dataset_status(garage)["indexe"]
