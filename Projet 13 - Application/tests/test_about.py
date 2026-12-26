from fastapi.testclient import TestClient

import studio_api
from parking.model_info import VERSION


def test_about_avec_et_sans_fiche(monkeypatch):
    client = TestClient(studio_api.app)
    monkeypatch.setattr(studio_api, "read_model_info", lambda: None)
    assert client.get("/studio-api/about").json() == {"version": VERSION, "fiche": None, "erreur": None}
    monkeypatch.setattr(studio_api, "read_model_info", lambda: {"version": "1.0.0"})
    assert client.get("/studio-api/about").json()["fiche"]["version"] == "1.0.0"
