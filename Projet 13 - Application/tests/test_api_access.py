"""Vérifier les vrais serveurs, y compris les noms historiques des routes."""

from secrets import token_urlsafe

import pytest
from fastapi.testclient import TestClient

import parking_api
import studio_api
from parking import api_access, history


@pytest.fixture(params=[parking_api.app, studio_api.app], ids=["api", "studio"])
def server(request, monkeypatch):
    # Le quota est créé au démarrage de chaque processus.
    monkeypatch.setattr(request.param, "middleware_stack", None)
    return request.param


@pytest.fixture
def key(monkeypatch):
    value = token_urlsafe()
    monkeypatch.setenv("P13_API_KEY", value)
    return {"X-API-Key": value}


def test_docs_and_health_are_public(server, key):
    with TestClient(server) as client:
        assert client.get("/docs").status_code == 200
        for path in ("/sante", "/api/v1/sante"):
            assert client.get(path).json() == {"status": "ok"}
        schema = client.get("/openapi.json").json()
        assert key["X-API-Key"] not in str(schema)
        assert schema["components"]["securitySchemes"]["APIKeyHeader"]["name"] == "X-API-Key"
        for path, operations in schema["paths"].items():
            if path != "/api/v1/sante":
                for operation in operations.values():
                    assert operation["security"] == [{"APIKeyHeader": []}]
                    assert {"401", "429"} <= operation["responses"].keys()


def test_key_precedes_demo_and_body_validation(server, key):
    with TestClient(server, client=("127.0.0.1", 50000)) as client:
        for prefix in ("", "/api/v1"):
            for path in ("/analyses", "/analyses/id", "/demo"):
                assert client.get(prefix + path).status_code == 401
            for path in ("/analyser", "/exporter/zip"):
                assert client.post(prefix + path, content=b"invalid").status_code == 401
            assert client.get(prefix + "/analyses", headers={"X-API-Key": token_urlsafe()}).status_code == 401
            assert client.get(prefix + "/analyses", headers=2 * list(key.items())).status_code == 401
        # La première consultation autorisée de l'historique initialise le schéma SQLite.
        assert not history.database_path().exists()
        for prefix in ("", "/api/v1"):
            assert client.get(prefix + "/analyses", headers=key).json() == []


def test_demo_is_explicit_and_local(server, monkeypatch):
    with TestClient(server, client=("192.0.2.1", 50000)) as remote:
        assert remote.get("/analyses", headers={"X-Forwarded-For": "127.0.0.1"}).status_code == 401
    with TestClient(server, client=("127.0.0.1", 50000)) as local:
        assert local.get("/analyses").status_code == 200
        monkeypatch.delenv("P13_LOCAL_DEMO")
        response = local.get("/analyses")
        assert response.status_code == 401 and response.json()["code"] == "api_unconfigured"


def test_limit_covers_aliases_and_expires_per_client(server, monkeypatch, key):
    monkeypatch.setenv("P13_RATE_LIMIT", "2")
    monkeypatch.setenv("P13_RATE_WINDOW_SECONDS", "5")
    now = 100.0
    monkeypatch.setattr(api_access, "monotonic", lambda: now)
    with TestClient(server, headers=key) as client:
        assert client.get("/analyses").status_code == 200
        now += 1.25
        assert client.get("/api/v1/analyses").status_code == 200
        path = "/studio-api/plans" if server is studio_api.app else "/analyses"
        blocked = client.get(path)
        assert blocked.status_code == 429 and blocked.headers["Retry-After"] == "4"
        assert client.get("/sante").status_code == 200
        with TestClient(server, headers=key, client=("192.0.2.3", 50000)) as other:
            assert other.get("/analyses").status_code == 200
        now = 105.0
        assert client.get(path).status_code == 200
        assert client.get(path).status_code == 429


def test_studio_protects_every_operation(key, monkeypatch):
    monkeypatch.setattr(studio_api.app, "middleware_stack", None)
    with TestClient(studio_api.app) as client:
        assert client.get("/").status_code == 200
        assert client.get("/studio/studio.js").status_code == 200
        protected_gets = (
            "/plans",
            "/catalog",
            "/sample/garage",
            "/data",
            "/export/id/pdf",
            "/about",
            "/model-card",
            "/benchmarks/id",
            "/benchmarks/archive/id",
            "/tracking",
            "/tracking/id",
        )
        for prefix in ("/studio-api", "/api/v1/studio"):
            for path in protected_gets:
                assert client.get(prefix + path).status_code == 401
            for path in ("/preview", "/solve", "/layers", "/assistant", "/save/id"):
                assert client.post(prefix + path).status_code == 401
            assert client.get(prefix + "/catalog", headers=key).json()["sqlite"]["analyses"] == 0
            assert client.get(prefix + "/about", headers=key).status_code == 200
            assert client.get(prefix + "/model-card", headers=key).status_code == 200
            assert client.get(prefix + "/tracking", headers=key).status_code == 200
        assert not history.database_path().exists()


def test_v1_upload_history_and_export(server, key):
    garage = parking_api.DEMO
    files = {"fichier": (garage.name, garage.read_bytes())}
    data = {"parametres": '{"angle":90,"variants":1}'}
    with TestClient(server, headers=key) as client:
        response = client.post("/api/v1/analyser", files=files, data=data)
        assert response.status_code == 200
        ident = response.json()["analyse_id"]
        for prefix in ("", "/api/v1"):
            assert client.get(prefix + "/analyses").json()[0]["analyse_id"] == ident
            assert client.get(prefix + "/analyses/" + ident).json() == response.json()
        export = client.post("/api/v1/exporter/zip", files=files, data=data)
        assert export.status_code == 200 and export.content.startswith(b"PK")
        assert len(client.get("/analyses").json()) == 1
