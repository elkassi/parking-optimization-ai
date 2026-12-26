"""Le catalogue du studio ne modifie ni SQLite ni les versions indexées."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from parking import history
from parking.studio_catalog import router


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as api:
        yield api


def test_catalog_empty_does_not_create_database(client):
    for section in ("plans", "studies", "versions"):
        page = client.get("/catalog", params={"section": section}).json()
        assert page["total"] == 0 and page["items"] == []
        assert page["sqlite"]["status"] == "vide"
    assert {"pointeur", "index", "cache", "fichier"} <= page["dvc"].keys()
    assert page["mlflow"]["status"] == "désactivé"
    assert not history.database_path().exists()


@pytest.mark.parametrize("query", ["limit=0", "limit=51", "offset=-1", "offset=1e24", "section=sql"])
def test_catalog_rejects_invalid_queries(client, query):
    assert client.get(f"/catalog?{query}").status_code == 422


def test_catalog_pages_include_version_specific_measurements_and_references(client):
    for i in (1, 2):
        version = "md5:" + str(i) * 32
        plan = dict(sha256=str(i) * 64, fichier=f"étage-{i}.dxf", unite_source="mm",
                    largeur_m=30 + i, hauteur_m=22)
        history.register_dataset(version, [plan])
        with history._connection() as db:
            db.execute("INSERT INTO analyses VALUES (?, ?, ?, ?, ?, '{}', '{}')",
                       (str(i), f"2026-01-0{i}", plan["sha256"], version, plan["fichier"]))
            db.execute("INSERT INTO suivi_analyses VALUES (?, ?, ?, 'lie')",
                       (str(i), f"generation-{i}", f"run-{i}"))

    before = history.database_path().read_bytes()
    for section in ("plans", "studies", "versions"):
        pages = [client.get(f"/catalog?section={section}&limit=1&offset={n}").json() for n in range(3)]
        assert all(p["total"] == 2 and p["offset"] == n for n, p in enumerate(pages))
        assert pages[2]["items"] == []
        for i, page in zip((2, 1), pages):
            item, = page["items"]
            if section == "plans":
                assert item["sha256"] == str(i) * 64 and item["enregistre_le"]
                assert item["analyses"] == item["versions"] == 1
            elif section == "studies":
                assert item["run_id"] == f"run-{i}" and item["analyse_id"] == str(i)
                assert item["plan_sha256"] == str(i) * 64 and item["suivi_mlflow"] == "lie"
                assert "resultat_json" not in item
            else:
                assert item["version_dvc"] == "md5:" + str(i) * 32 and item["importe_le"]
                assert item["plans"] == [dict(fichier=f"étage-{i}.dxf", unite_source="mm",
                                              largeur_m=30 + i, hauteur_m=22, plan_sha256=str(i) * 64)]
    assert history.database_path().read_bytes() == before


def test_catalog_corrupt_database_preserves_diagnostic(client):
    path = history.database_path()
    path.write_bytes(b"fichier illisible")
    response = client.get("/catalog?section=versions")
    page = response.json()
    assert page["sqlite"]["status"] == "indisponible"
    assert page["total"] is None and not page["items"]
    assert "pointeur" in page["dvc"] and path.name not in response.text
    assert path.read_bytes() == b"fichier illisible"
