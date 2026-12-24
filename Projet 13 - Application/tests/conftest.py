"""Isoler les tests des bases de démonstration et de tout serveur distant."""
import pytest


@pytest.fixture(autouse=True)
def local_databases(tmp_path, monkeypatch):
    monkeypatch.setenv("PARKING_DB_PATH", str(tmp_path / "parking.sqlite3"))
    monkeypatch.setenv("MLFLOW_TRACKING_URI", f"sqlite:///{(tmp_path / 'mlflow.db').as_posix()}")
    monkeypatch.setenv("P13_MLFLOW_DISABLED", "1")
