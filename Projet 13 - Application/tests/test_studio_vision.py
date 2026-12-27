"""Parcours de détection dans Parkform, sans écriture d'une étude ou d'un run."""
from dataclasses import replace
import json

from fastapi.testclient import TestClient

import studio_api
from parking import studio_vision, vision
from parking.cad import load_plan
from parking.models import Settings


def _preview(client, plan_id="vision", **options):
    response = client.post("/studio-api/preview?evaluer_calques=true",
                           data={"plan_id": plan_id, "parametres": json.dumps(options)})
    assert response.status_code == 200
    return response.json()


def test_comparaison_trois_sources_et_repli(monkeypatch):
    with TestClient(studio_api.app, client=("127.0.0.1", 50000)) as client:
        modes = [(False, False), (True, False), (True, True)]
        resultats = [_preview(client, "demo-3-sources", vision=enabled, vision_model=model,
                              angle=90, min_pmr=2, aisle_width=6) for enabled, model in modes]
        assert len({r["sha256"] for r in resultats}) == 1
        for resultat, sources in zip(resultats, [[], ["regle"], ["regle", "modele", "modele"]], strict=True):
            assert resultat["evaluation"] is None
            assert resultat["token"] is None
            assert [f["source"] for f in resultat["features"] if f["inferred"]] == sources
            assert all(f["confidence"] is None if f["source"] != "modele"
                       else 0.8 <= f["confidence"] <= 1 for f in resultat["features"])
        assert resultats[-1]["plan"]["vision_stats"]["predictions_retenues"] == 2
        monkeypatch.setattr(vision, "load_shape_classifier", lambda *_: None)
        sans = _preview(client, "demo-3-sources", vision=True, vision_model=True)
        assert sans["plan"]["vision_stats"]["modele_statut"] == "absent"
        assert sans["features"] == resultats[1]["features"]


def test_reperes_comptes_et_omissions():
    with TestClient(studio_api.app, client=("127.0.0.1", 50000)) as client:
        sans = _preview(client, vision=False)["evaluation"]
        avec = _preview(client, vision=True, layer_overrides={"S_02": "ignore"})["evaluation"]
        assert sans["total"]["manquees"] == len(sans["reperes"]) == 12
        assert sans["total"]["precision"] is None
        assert avec["total"]["correctes"] == 9
        assert avec["par_calque"]["S_02"]["manquees"] == 3
        for statut in ("correctes", "erronees", "manquees"):
            attendu = avec["total"][statut]
            assert sum(rep["statut"] == statut for rep in avec["reperes"]) == attendu
            for cle in ("par_classe", "par_calque"):
                assert sum(v[statut] for v in avec[cle].values()) == attendu


def test_erreur_et_rejet_des_references_modifiees(tmp_path, monkeypatch):
    raw = studio_vision.PLAN_PATH.read_bytes()
    plan = load_plan("renomme.dxf", raw, Settings(vision=True))
    assert studio_vision.evaluer_apercu(plan, raw)["total"]["correctes"] == 12
    partiel = studio_vision._rapport(plan, studio_vision.charger_verite_terrain()[1:])
    assert sum(r["statut"] == "erronees" for r in partiel["reperes"]) == 1
    assert studio_vision.evaluer_apercu(replace(plan, source_units="cm"), raw) is None
    assert studio_vision.evaluer_apercu(plan, raw + b" ") is None
    modifie = tmp_path / "autres.json"
    modifie.write_bytes(studio_vision.GT_PATH.read_bytes() + b" ")
    monkeypatch.setattr(studio_vision, "GT_PATH", modifie)
    assert studio_vision.evaluer_apercu(plan, raw) is None
