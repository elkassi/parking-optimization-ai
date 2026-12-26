import json
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import parking_api


GARAGE = Path(__file__).resolve().parents[1] / "exemples" / "01_plan_test_m.dxf"
CONTENTS = GARAGE.read_bytes()


@pytest.fixture
def database(tmp_path, monkeypatch):
    path = tmp_path / "test.sqlite3"
    monkeypatch.setenv("PARKING_DB_PATH", str(path))
    return path


@pytest.fixture
def client(database):
    with TestClient(parking_api.app, client=("127.0.0.1", 50000)) as api:
        yield api


def upload(client, **settings):
    response = client.post(
        "/analyser",
        files={"fichier": (GARAGE.name, CONTENTS)},
        data={"parametres": json.dumps({"angle": 90, "variants": 1, **settings})},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_analysis_survives_reopening_without_running_the_solver(database, monkeypatch):
    with TestClient(parking_api.app, client=("127.0.0.1", 50000)) as api:
        saved = upload(api, variants=2)

    assert database.is_file()
    assert isinstance(saved["analyse_id"], str) and saved["analyse_id"]
    assert datetime.fromisoformat(saved["cree_le"]).utcoffset() == timedelta(0)
    assert saved["plan_sha256"] == sha256(CONTENTS).hexdigest()
    assert saved["version_dvc"] is None
    assert {"plan", "surface_disponible_m2", "parametres", "essais_angles", "notation",
            "variantes", "temps_secondes", "observations", "validation"} <= saved.keys()
    assert saved["plan"]["fichier"] == GARAGE.name
    assert saved["parametres"]["angle"] == 90
    assert len(saved["variantes"]) == 2
    for variant in saved["variantes"]:
        assert variant["indicateurs"]["total"] == len(variant["places"]) > 0
        assert variant["indicateurs"]["pmr"] >= 2

    def unexpected_calculation(*args, **kwargs):
        pytest.fail("La lecture d’une analyse ne doit pas relancer le calcul.")

    monkeypatch.setattr(parking_api, "analyse", unexpected_calculation)
    with TestClient(parking_api.app, client=("127.0.0.1", 50000)) as reopened:
        response = reopened.get(f"/analyses/{saved['analyse_id']}")
        assert response.status_code == 200
        assert response.json() == saved


def test_history_paginates_distinct_runs_of_the_same_plan(client):
    first = upload(client)
    second = upload(client, min_pmr=0)
    assert first["analyse_id"] != second["analyse_id"]
    assert first["plan_sha256"] == second["plan_sha256"]
    history = client.get("/analyses").json()
    assert [row["analyse_id"] for row in history] == [second["analyse_id"], first["analyse_id"]]
    for offset, saved in enumerate((second, first)):
        row = history[offset]
        assert row["fichier"] == GARAGE.name
        assert row["nb_variantes"] == len(saved["variantes"])
        assert row["meilleure_capacite"] == max(v["indicateurs"]["total"] for v in saved["variantes"])
        assert "variantes" not in row
        assert client.get("/analyses", params={"limite": 1, "decalage": offset}).json() == [row]
    assert client.get("/analyses?decalage=2").json() == []
    assert client.get(f"/analyses/{first['analyse_id']}").json() == first


@pytest.mark.parametrize("query", ["limite=0", "limite=101", "decalage=-1", f"decalage={2**63}"])
def test_invalid_pagination_is_rejected(client, query):
    assert client.get(f"/analyses?{query}").status_code == 422


def test_unknown_analysis_returns_404(client):
    for identifier in ("introuvable", "00000000-0000-0000-0000-000000000000"):
        assert client.get(f"/analyses/{identifier}").status_code == 404


@pytest.mark.parametrize("contents, parameters", [
    pytest.param(b"DXF endommage", "{}", id="dxf"),
    pytest.param(CONTENTS, "{", id="json"),
    pytest.param(CONTENTS, '{"min_pmr": -1}', id="pmr"),
])
def test_invalid_upload_creates_no_history(client, contents, parameters):
    response = client.post("/analyser", files={"fichier": (GARAGE.name, contents)},
                           data={"parametres": parameters})
    assert response.status_code == 422
    assert client.get("/analyses").json() == []


def test_unavailable_database_returns_503_without_local_path(client, database):
    database.mkdir()
    response = client.get("/analyses")
    assert response.status_code == 503
    assert str(database) not in response.json()["detail"]
