"""Parcours du studio sur le véritable moteur et une base SQLite temporaire."""

from collections import OrderedDict
import gzip
from hashlib import sha256
from io import BytesIO, StringIO
import json
from zipfile import ZipFile

import ezdxf
import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

import studio_api as studio
import studio_snapshot as snapshots


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(studio, "_cache", OrderedDict())
    with TestClient(studio.app, client=("127.0.0.1", 50000)) as client:
        yield client


def test_home_serves_local_studio(client):
    home = client.get("/")
    assert home.status_code == 200 and home.headers["cache-control"] == "no-cache"
    assert home.content == client.get("/studio/index.html").content
    assert "/studio/studio.js" in home.text
    assert not studio._cache and not studio.history.database_path().exists()


def test_catalog_and_preview_leave_no_history(client, monkeypatch):
    assert client.get("/sante").json() == {"status": "ok"}
    examples = {p["id"]: p for p in client.get("/studio-api/plans").json()}
    assert {"garage", "vision", "contour", "terrain", "t01", "t02", "t03", "agadir"} <= examples.keys()
    assert examples["vision"]["settings"]["vision"]
    assert examples["terrain"]["settings"]["units"] == "m"
    monkeypatch.setattr(studio, "analyse", lambda *_: pytest.fail("Calcul lancé pendant l’aperçu"))
    info = client.post("/studio-api/preview", data={"plan_id": "vision"}).json()
    assert info["plan"]["fichier"] == examples["vision"]["filename"]
    assert info["features"] and any(f["inferred"] for f in info["features"])
    assert info["layers"] and info["plan"]["emprise"]["type"] == "Polygon"
    assert info["token"] is None and info["variantes"] == []
    assert not studio._cache
    data = client.get("/studio-api/data").json()
    assert data["history"] == [] and data["sqlite"]["status"] == "vide"
    assert data["mlflow"]["status"] == "désactivé"
    assert "version_dvc" in data["dvc"]
    assert not studio.history.database_path().exists()


def test_upload_export_and_save_once(client):
    raw = studio.EXAMPLES_BY_ID["garage"].path.read_bytes()
    response = client.post(
        "/studio-api/solve",
        files={"fichier": ("secret/plan.dxf", raw)},
        data={"parametres": '{"angle":90,"variants":2}'},
    )
    assert response.status_code == 200, response.text[:300]
    result = response.json()
    assert result["plan_id"] is None and result["plan"]["fichier"] == "plan.dxf"
    assert result["sha256"] == sha256(raw).hexdigest()
    assert result["tracking"]["run_id"] is None
    assert [v["profil"] for v in result["variantes"]] == ["A", "B"]
    token = result["token"]
    export = f"/studio-api/export/{token}"
    selected = client.get(f"{export}/json?profiles=B").json()
    assert selected["variantes"] == [result["variantes"][1]]
    assert client.get(f"{export}/pdf?profiles=A").content.startswith(b"%PDF")
    assert b"SECTION" in client.get(f"{export}/dxf?profiles=A").content
    with ZipFile(BytesIO(client.get(f"{export}/zip?profiles=B,A").content)) as archive:
        assert sum(name.endswith(".dxf") for name in archive.namelist()) == 2
    for invalid in ("dxf", "pdf?profiles=C", "json?profiles=A,A", "zip?profiles="):
        assert client.get(f"{export}/{invalid}").status_code == 422
    assert not studio.history.database_path().exists()
    saved = client.post(f"/studio-api/save/{token}").json()
    assert saved["generation_id"] and saved["plan_sha256"] == result["sha256"]
    assert client.post(f"/studio-api/save/{token}").json() == saved
    assert client.get(f"/analyses/{saved['analyse_id']}").json() == saved
    data = client.get("/studio-api/data").json()
    assert data["sqlite"]["analyses"] == 1 and data["sqlite"]["variantes"] == 2
    assert data["history"][0]["analyse_id"] == saved["analyse_id"]


@pytest.mark.parametrize("plan_id", snapshots.FILES)
def test_snapshot_matches_drawing_and_download(client, monkeypatch, plan_id):
    if plan_id == "terrain" and not snapshots.converter_path():
        pytest.skip("La lecture du plan DWG nécessite LibreDWG.")
    monkeypatch.setattr(studio, "analyse", lambda *_: pytest.fail("Calcul lancé pour un exemple précalculé"))
    source = studio.EXAMPLES_BY_ID[plan_id]
    archive = json.loads(gzip.decompress((snapshots.SAMPLES / f"{plan_id}.json.gz").read_bytes()))
    response = client.get(f"/studio-api/sample/{plan_id}")
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    sample = response.json()
    assert sample["plan_id"] == plan_id and sample["plan"]["fichier"] == source.path.name
    assert sample["sha256"] == archive["sha256"] == sha256(source.path.read_bytes()).hexdigest()
    assert sample["parametres"] == source.settings.model_dump()
    assert {key: sample[key] for key in archive["result"]} == archive["result"]
    assert sample["variantes"]
    download = client.get(f"/studio-api/export/{sample['token']}/json")
    assert download.status_code == 200 and download.json() == archive["result"]
    assert download.headers["content-disposition"].startswith("attachment;")
    assert not studio.history.database_path().exists()


def test_snapshot_bundle_preserves_selection_and_geometry(client):
    sample = client.get("/studio-api/sample/t01").json()
    layouts = {v["profil"]: v for v in sample["variantes"]}
    selected = [layouts["D"], layouts["A"]]
    response = client.get(f"/studio-api/export/{sample['token']}/zip?profiles=D,A")
    assert response.headers["content-disposition"] == 'attachment; filename="implantation-D-A.zip"'
    with ZipFile(BytesIO(response.content)) as bundle:
        report = PdfReader(BytesIO(bundle.read("Resultat attendu - Projet 13.pdf")))
        data = json.loads(bundle.read("indicateurs.json"))
        assert data["variantes"] == selected and "OpenStreetMap" in data["plan"]["attribution"]
        assert len(report.pages) == len(selected) + 1
        assert sorted(n for n in bundle.namelist() if n.endswith(".dxf")) == sorted(f"{v['id']}.dxf" for v in selected)
        for layout, page in zip(selected, report.pages[1:], strict=True):
            assert layout["titre"] in page.extract_text()
            drawing = ezdxf.read(StringIO(bundle.read(f"{layout['id']}.dxf").decode())).modelspace()
            for layer, key in (("R_PLACE_STD", "standard"), ("R_PLACE_PMR", "pmr"), ("R_AXE", "nb_allees")):
                assert len(drawing.query(f'LWPOLYLINE[layer=="{layer}"]')) == layout["indicateurs"][key]
    assert not studio.history.database_path().exists()


def test_snapshot_cache_is_bounded(client, monkeypatch):
    monkeypatch.setattr(studio, "MAX_STUDIES", 1)
    first = client.get("/studio-api/sample/garage").json()
    second = client.get("/studio-api/sample/garage").json()
    assert second["variantes"] == first["variantes"] and second["token"] != first["token"]
    assert client.get(f"/studio-api/export/{second['token']}/json").status_code == 200
    assert client.post(f"/studio-api/save/{first['token']}").status_code == 404
    assert not studio.history.database_path().exists()


def test_missing_or_truncated_snapshot(client, tmp_path, monkeypatch):
    source = (snapshots.SAMPLES / "garage.json.gz").read_bytes()
    monkeypatch.setattr(snapshots, "SAMPLES", tmp_path)
    url = "/studio-api/sample/garage"
    assert client.get(url).status_code == 404
    (tmp_path / "garage.json.gz").write_bytes(source[:-10])
    assert client.get(url).status_code == 404
    assert not studio._cache and not studio.history.database_path().exists()


@pytest.mark.parametrize("change", [
    pytest.param(lambda a: a.update(sha256="0" * 64), id="source"),
    pytest.param(lambda a: a["result"]["parametres"].update(width=3), id="settings"),
    pytest.param(lambda a: a["space_metrics"][0].pop(), id="metrics"),
    pytest.param(lambda a: a["result"]["variantes"][0]["indicateurs"].update(total=0), id="count"),
    pytest.param(lambda a: a["result"]["variantes"][0].update(profil="B"), id="duplicate-profile"),
    pytest.param(lambda a: a["result"]["variantes"][0].update(id="variante-02"), id="duplicate-dxf"),
    pytest.param(lambda a: a["result"]["essais_angles"][0].pop("angle_deg"), id="missing-angle"),
])
def test_inconsistent_snapshot_is_not_registered(client, tmp_path, monkeypatch, change):
    archive = json.loads(gzip.decompress((snapshots.SAMPLES / "garage.json.gz").read_bytes()))
    monkeypatch.setattr(snapshots, "SAMPLES", tmp_path)
    change(archive)
    (tmp_path / "garage.json.gz").write_bytes(gzip.compress(json.dumps(archive).encode()))
    assert client.get("/studio-api/sample/garage").status_code == 404
    assert not studio._cache and not studio.history.database_path().exists()


def test_invalid_plan_does_not_create_study(client):
    url = "/studio-api/solve"
    invalid = {"fichier": ("broken.dxf", b"not a drawing")}
    assert client.post(url).status_code == 422
    assert client.post(url, files=invalid).status_code == 422
    assert client.post(url, files=invalid, data={"plan_id": "garage"}).status_code == 422
    assert client.post(url, data={"plan_id": "garage", "parametres": '{"min_pmr":-1}'}).status_code == 422
    assert client.post(url, data={"plan_id": "../exemples/01_plan_test_m.dxf"}).status_code == 404
    assert not studio.history.database_path().exists() and not studio._cache


def test_assistant(client):
    parsed = client.post("/studio-api/assistant", json={"text": "Ajouter 3 places PMR", "pmr": 2}).json()
    assert parsed["action"] == "pmr" and parsed["minimum"] == 5


def test_upload_inspection_and_detection_reference(client):
    raw = studio.EXAMPLES_BY_ID["vision"].path.read_bytes()
    uploaded = {"fichier": ("autre-nom.dxf", raw)}
    layers = client.post("/studio-api/layers", files=uploaded)
    assert layers.status_code == 200 and "S_01" in layers.json()
    assert client.post("/studio-api/layers", files={"fichier": ("vide.dxf", b"")}).status_code == 422
    settings = {"parametres": '{"vision":true}'}
    response = client.post("/studio-api/preview", files=uploaded, data=settings).json()
    assert response["evaluation"]["total"]["correctes"] > 0
    assert response["evaluation"]["seuil_iou"] == 0.5
    other = studio.EXAMPLES_BY_ID["garage"].path.read_bytes()
    homonym = {"fichier": ("plan_vision.dxf", other)}
    assert client.post("/studio-api/preview", files=homonym, data=settings).json()["evaluation"] is None
    assert client.post("/studio-api/preview", files=uploaded).json()["evaluation"] is None
