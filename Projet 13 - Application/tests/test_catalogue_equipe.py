"""Contrôles des plans distribués, y compris les cas sans implantation."""
from hashlib import sha256
import json
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

import studio_api as studio
from parking.cad import converter_path

RECETTE = studio.ROOT / "recette"


def test_catalogue_repertorie_les_dessins_distribues():
    chemins = [p.path for p in studio.EXAMPLES_BY_ID.values()]
    dessins = {p for p in studio.EXAMPLES.rglob("*") if p.suffix.lower() in (".dxf", ".dwg")}
    assert len(set(chemins)) == len(chemins) >= 23
    assert set(chemins) == dessins
    assert {p["id"] for p in studio.plans()} == set(studio.EXAMPLES_BY_ID)
    assert {"rampe", "monte", "t01", "t02", "t03", "agadir"} <= set(studio.EXAMPLES_BY_ID)


@pytest.mark.parametrize("identifiant", studio.EXAMPLES_BY_ID)
def test_previsualisation_equipe(identifiant):
    exemple = studio.EXAMPLES_BY_ID[identifiant]
    if exemple.path.suffix == ".dwg" and not converter_path():
        pytest.skip("Le DWG requiert LibreDWG.")
    with TestClient(studio.app, client=("127.0.0.1", 50000)) as api:
        rep = api.post("/studio-api/preview", data={"plan_id": identifiant})
    assert rep.status_code == 200, rep.text[:250]
    dessin = rep.json()
    assert dessin["plan"]["surface_m2"] > 0
    assert dessin["sha256"] == sha256(exemple.path.read_bytes()).hexdigest()
    assert dessin["parametres"] == exemple.settings.model_dump()
    if identifiant in {"rampe", "monte"}:
        meta = json.loads(exemple.path.with_suffix(".json").read_text(encoding="utf-8-sig"))
        assert meta["sha256"] == dessin["sha256"]
        assert dessin["plan"]["detections"]["acces_vehicule"]
        assert dessin["plan"]["detections"]["poteau"]
        assert dessin["plan"]["detections"]["mur"]


def test_mesures_et_exports_historiques():
    """Les résultats archivés sont cohérents entre eux, indépendamment du futur moteur."""
    fichiers = {p.path.name: p.path for p in studio.EXAMPLES_BY_ID.values()}
    campagnes = ("initial", "allees", "circulation")
    cas = {p.name for p in (RECETTE / "circulation").glob("*.json")}
    assert len(cas) == 19
    for nom in cas:
        historique = [
            json.loads((RECETTE / dossier / nom).read_text(encoding="utf-8-sig"))
            for dossier in campagnes
        ]
        resultat = historique[-1]
        source = fichiers[resultat["plan"]]
        assert {d["sha256"] for d in historique} == {sha256(source.read_bytes()).hexdigest()}
        archive = (RECETTE / "circulation" / nom).with_suffix(".zip")
        with ZipFile(archive) as lot:
            assert lot.testzip() is None
            assert len([f for f in lot.namelist() if f.endswith(".dxf")]) == 4
            rapport = json.loads(lot.read("indicateurs.json"))
            variantes = {v["profil"]: v["indicateurs"] for v in rapport["variantes"]}
            assert set(variantes) == set("ABCD")
            assert variantes == resultat["mesures"]
            assert rapport["plan"]["fichier"] == source.name
            assert rapport["parametres"] == resultat["options"]
