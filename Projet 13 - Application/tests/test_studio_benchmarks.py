"""Tests positifs, négatifs et de compatibilité de la vue Parkform « Performances et benchmarks »."""

from __future__ import annotations

from collections import OrderedDict
import copy
from hashlib import sha256
import json
from pathlib import Path
import sys

from fastapi.testclient import TestClient
import pytest

from parking import studio_benchmarks as sb
import studio_api as studio

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(studio, "_cache", OrderedDict())
    with TestClient(studio.app, client=("127.0.0.1", 50000)) as test_client:
        yield test_client


def test_aucune_dependance_streamlit_dans_studio_benchmarks(monkeypatch):
    """Le lecteur de benchmarks du serveur Studio ne doit jamais importer Streamlit."""
    monkeypatch.setitem(sys.modules, "streamlit", None)
    raw = studio.EXAMPLES_BY_ID["garage"].path.read_bytes()
    from studio_snapshot import load_snapshot

    loaded = load_snapshot("garage")
    assert loaded is not None
    analysis, _ = loaded
    payload = sb.study_benchmarks(analysis, raw)
    assert payload["comparaison"]["correspond_etude_active"] is True


def test_rapport_valide_garage_chiffres_conformes_au_json_et_six_paires_mixtes(client):
    """Sur Garage annoté, les 4 graphiques, les 6 paires mixtes et la campagne reflètent le JSON réel."""
    sample = client.get("/studio-api/sample/garage").json()
    token = sample["token"]

    resp = client.get(f"/studio-api/benchmarks/{token}")
    assert resp.status_code == 200
    assert resp.headers["cache-control"] == "no-store"
    data = resp.json()

    # Aucune fuite de chemin local dans la réponse envoyée au navigateur
    serialized = json.dumps(data, ensure_ascii=False)
    assert str(ROOT) not in serialized

    comp = data["comparaison"]
    assert comp["correspond_etude_active"] is True
    assert comp["statut"] in {"correspondance_exacte", "reference_plan_courant"}
    report = comp["rapport_actif"]
    assert report is not None
    assert report["fichier"] == "01_plan_test_m.dxf"
    assert report["plan_sha256"] == sample["sha256"]
    assert report["v2_grid_step_m"] == pytest.approx(0.5)
    assert report["ameliore_grid_step_m"] == pytest.approx(0.25)
    assert report["angles"] == [45, 60, 90]

    # Comparer les chiffres structurés au fichier JSON source
    src_file = (
        sb.RESULTS_DIR / "comparaison_v2_vs_ameliore_01_plan_test_m.json"
        if (sb.RESULTS_DIR / "comparaison_v2_vs_ameliore_01_plan_test_m.json").is_file()
        else sb.REFERENCES_DIR / "comparaison_v2_vs_ameliore_01_plan_test_m.json"
    )
    raw_json = json.loads(src_file.read_text(encoding="utf-8"))

    for row, v2_t, imp_t, delta_t in zip(
        report["par_angle"],
        raw_json["v2"]["essais"],
        raw_json["ameliore"]["essais"],
        raw_json["deltas"],
        strict=True,
    ):
        assert row["angle_deg"] == v2_t["angle_deg"] == imp_t["angle_deg"] == delta_t["angle_deg"]
        assert row["v2"]["capacite"] == v2_t["meilleure_capacite"]
        assert row["ameliore"]["capacite"] == imp_t["meilleure_capacite"]
        assert row["v2"]["score_sur_100"] == pytest.approx(v2_t["meilleur_score_sur_100"], abs=1e-2)
        assert row["ameliore"]["score_sur_100"] == pytest.approx(imp_t["meilleur_score_sur_100"], abs=1e-2)
        assert row["ecarts"]["delta_capacite"] == delta_t["delta_capacite"]
        assert row["ecarts"]["delta_score_max"] == pytest.approx(delta_t["delta_score_max"], abs=1e-2)
        assert row["ecarts"]["delta_surface_libre_m2"] == pytest.approx(delta_t["delta_surface_libre_m2"], abs=1e-2)
        assert row["ecarts"]["delta_temps_s"] == pytest.approx(delta_t["delta_temps_s"], abs=1e-4)

    # Les 6 paires mixtes du garage doivent toutes être présentes, y compris les moins bonnes
    mixed = report["orientations_mixtes"]
    assert mixed["capacite_reference_angle_unique"] == 24
    assert mixed["nb_paires"] == 6
    assert [p["paire_libelle"] for p in mixed["paires"]] == [
        "90° / 60°",
        "60° / 90°",
        "90° / 45°",
        "45° / 90°",
        "60° / 45°",
        "45° / 60°",
    ]
    assert any(p["ecart_places"] is not None and p["ecart_places"] < 0 for p in mixed["paires"])
    assert len(mixed["limites"]) >= 3

    # Campagne de performance distincte et exécutions vérifiées
    perf = data["campagne_performance"]
    assert perf["statut"] in {"disponible", "reference_versionnee"}
    assert perf["etude_active"]["fichier"] == "01_plan_test_m.dxf"
    assert perf["resume_global"]["nb_executions"] >= 10
    assert perf["resume_global"]["latence_p95_ms"] >= perf["resume_global"]["latence_moyenne_ms"] > 0
    assert perf["plan_par_defaut"] == "garage"
    garage_perf = next(p for p in perf["plans"] if p["plan_id"] == "garage")
    assert garage_perf["correspond_plan_courant"] is True
    assert garage_perf["correspond_reglages_courants"] is True
    assert len(garage_perf["executions"]) == garage_perf["nb_executions"]


def test_rapport_vision_conserve_gains_capacite_et_baisses_score(client):
    """Sur plan_vision.dxf (OpenCV), les hausses de capacité (+1) et baisses de score sont conservées."""
    sample = client.get("/studio-api/sample/vision").json()
    data = client.get(f"/studio-api/benchmarks/{sample['token']}").json()

    comp = data["comparaison"]
    assert comp["correspond_etude_active"] is True
    by_angle = {r["angle_deg"]: r for r in comp["rapport_actif"]["par_angle"]}

    assert by_angle[45]["v2"]["capacite"] == 18
    assert by_angle[45]["ameliore"]["capacite"] == 19
    assert by_angle[45]["ecarts"]["delta_capacite"] == 1
    assert by_angle[45]["ecarts"]["delta_score_max"] < 0  # perte de score conservée fidèlement

    assert by_angle[60]["v2"]["capacite"] == 20
    assert by_angle[60]["ameliore"]["capacite"] == 21
    assert by_angle[60]["ecarts"]["delta_capacite"] == 1
    assert by_angle[60]["ecarts"]["delta_score_max"] < 0


def test_copie_neuve_sans_dossier_resultats_utilise_les_references_versionnees(client, tmp_path, monkeypatch):
    """Sur un clone neuf où resultats/ est vide, studio_benchmarks/ assure la démo sans calcul auto."""
    monkeypatch.setattr(sb, "RESULTS_DIR", tmp_path / "resultats_vide")
    monkeypatch.setattr(studio, "analyse", lambda *_: pytest.fail("Aucun calcul ne doit démarrer à la lecture"))

    sample = client.get("/studio-api/sample/garage").json()
    data = client.get(f"/studio-api/benchmarks/{sample['token']}").json()

    assert data["comparaison"]["statut"] == "reference_plan_courant"
    assert data["comparaison"]["correspond_etude_active"] is True
    assert data["comparaison"]["rapport_actif"]["source"] == "reference_versionnee"
    assert data["campagne_performance"]["statut"] == "reference_versionnee"
    assert data["campagne_performance"]["resume_global"]["nb_executions"] == 10


def test_rapports_absents_et_malformes_geres_sans_erreur_500(client, tmp_path, monkeypatch):
    """Absence totale ou corruption JSON renvoie un diagnostic clair sans casser l'API."""
    empty_res = tmp_path / "res"
    empty_ref = tmp_path / "ref"
    monkeypatch.setattr(sb, "RESULTS_DIR", empty_res)
    monkeypatch.setattr(sb, "REFERENCES_DIR", empty_ref)

    sample = client.get("/studio-api/sample/garage").json()
    absent = client.get(f"/studio-api/benchmarks/{sample['token']}").json()
    assert absent["comparaison"]["statut"] == "absent"
    assert absent["comparaison"]["rapport_actif"] is None
    assert absent["campagne_performance"]["statut"] == "absent"
    assert absent["commandes_preparation"]

    # Écrire des fichiers JSON tronqués ou structurellement incohérents
    empty_res.mkdir(parents=True)
    (empty_res / "comparaison_v2_vs_ameliore_corrompu.json").write_text("{invalide", encoding="utf-8")
    bad_comp = json.loads((ROOT / "studio_benchmarks" / "comparaison_v2_vs_ameliore_01_plan_test_m.json").read_text("utf-8"))
    bad_comp["ameliore"]["grid_step_m"] = 0.99  # pas de grille erroné
    (empty_res / "comparaison_v2_vs_ameliore_mauvais_pas.json").write_text(json.dumps(bad_comp), encoding="utf-8")

    bad_perf = json.loads((ROOT / "studio_benchmarks" / "performances_ortools.json").read_text("utf-8"))
    bad_perf["plans"][0]["executions"].pop()  # incohérence nb_executions vs len(executions)
    (empty_res / "performances_ortools.json").write_text(json.dumps(bad_perf), encoding="utf-8")

    malformed = client.get(f"/studio-api/benchmarks/{sample['token']}").json()
    assert malformed["comparaison"]["statut"] == "malforme"
    assert malformed["comparaison"]["rapports_invalides_ignores"] == 2
    assert malformed["comparaison"]["rapport_actif"] is None
    assert malformed["campagne_performance"]["statut"] == "malforme"
    assert malformed["campagne_performance"]["resume_global"] is None


def test_selection_autre_plan_et_homonyme_ne_melangent_jamais_les_resultats(client):
    """Un autre plan (ou un fichier différent renommé 01_plan_test_m.dxf) ne reçoit jamais les chiffres du garage."""
    t01 = client.get("/studio-api/sample/t01").json()
    data = client.get(f"/studio-api/benchmarks/{t01['token']}").json()

    assert data["comparaison"]["statut"] == "autre_plan"
    assert data["comparaison"]["correspond_etude_active"] is False
    assert data["comparaison"]["rapport_actif"] is None
    assert data["comparaison"]["reference_meme_plan"] is None
    other_names = [r["fichier"] for r in data["comparaison"]["references_autres_plans"]]
    assert "01_plan_test_m.dxf" in other_names

    # Dans la campagne de performance, le plan t01 n'est pas marqué comme correspondant
    assert all(not p["correspond_plan_courant"] for p in data["campagne_performance"]["plans"])

    # Téléversement d'un dessin différent sous le faux nom « 01_plan_test_m.dxf »
    t01_bytes = studio.EXAMPLES_BY_ID["t01"].path.read_bytes()
    homonym = client.post(
        "/studio-api/solve",
        files={"fichier": ("01_plan_test_m.dxf", t01_bytes)},
        data={"parametres": '{"angle":90,"variants":1}'},
    ).json()
    assert homonym["sha256"] == sha256(t01_bytes).hexdigest()
    homonym_bench = client.get(f"/studio-api/benchmarks/{homonym['token']}").json()
    assert homonym_bench["comparaison"]["statut"] == "autre_plan"
    assert homonym_bench["comparaison"]["correspond_etude_active"] is False
    assert homonym_bench["comparaison"]["rapport_actif"] is None


def test_reglages_modifies_et_essai_impossible_affichent_ecart_et_cas_sans_solution(client, tmp_path, monkeypatch):
    """Modifier min_pmr ou créer un essai impossible signale l'écart et isole la référence."""
    # 1. Changer uniquement l'angle d'affichage (90°) reste compatible avec le benchmark 45/60/90°
    same_angle = client.post(
        "/studio-api/solve",
        data={"plan_id": "garage", "parametres": '{"angle":90}'},
    ).json()
    ok_bench = client.get(f"/studio-api/benchmarks/{same_angle['token']}").json()
    assert ok_bench["comparaison"]["correspond_etude_active"] is True

    # 2. Essai impossible (voie 8,5 m > accès 6 m) : 0 variante, écart de réglages signalé, Conception/API stables
    impossible = client.post(
        "/studio-api/solve",
        data={"plan_id": "garage", "parametres": '{"aisle_width":8.5}'},
    ).json()
    assert impossible["variantes"] == []
    imp_bench = client.get(f"/studio-api/benchmarks/{impossible['token']}").json()
    assert imp_bench["etude"]["sans_solution"] is True
    assert imp_bench["comparaison"]["statut"] == "reglages_modifies"
    assert imp_bench["comparaison"]["correspond_etude_active"] is False
    assert imp_bench["comparaison"]["rapport_actif"] is None
    assert imp_bench["comparaison"]["reference_meme_plan"]["fichier"] == "01_plan_test_m.dxf"
    diff_keys = {d["parametre"] for d in imp_bench["comparaison"]["ecarts_reglages"]}
    assert "aisle_width" in diff_keys

    # 3. Rapport contenant un angle et une paire mixte sans solution : mesures indéfinies vides (None)
    custom_dir = tmp_path / "res_nosol"
    custom_dir.mkdir()
    base = json.loads((ROOT / "studio_benchmarks" / "comparaison_v2_vs_ameliore_01_plan_test_m.json").read_text("utf-8"))
    edited = copy.deepcopy(base)
    edited["v2"]["essais"][0].update(
        faisable=False,
        statut="Sans solution",
        meilleure_capacite=0,
        meilleure_capacite_profils=[],
        meilleur_score_sur_100=None,
        meilleur_score_profils=[],
        variantes=[],
    )
    edited["etude_mixte"][-1].update(
        valide=False,
        statut="Sans solution",
        erreurs=["Cheminement PMR impossible sur cette paire."],
        capacite=0,
        pmr=0,
        score_sur_100=None,
    )
    (custom_dir / "comparaison_v2_vs_ameliore_01_plan_test_m.json").write_text(
        json.dumps(edited), encoding="utf-8"
    )
    monkeypatch.setattr(sb, "RESULTS_DIR", custom_dir)

    sample = client.get("/studio-api/sample/garage").json()
    nosol_data = client.get(f"/studio-api/benchmarks/{sample['token']}").json()
    rep = nosol_data["comparaison"]["rapport_actif"]
    assert rep["sans_solution"]["v2"] == [45]
    angle_45 = rep["par_angle"][0]
    assert angle_45["v2"]["faisable"] is False
    assert angle_45["v2"]["capacite"] is None
    assert angle_45["v2"]["score_sur_100"] is None
    assert angle_45["v2"]["surface_libre_m2"] is None
    assert angle_45["v2"]["temps_calcul_s"] >= 0
    assert angle_45["ecarts"]["delta_capacite"] is None

    last_mixed = rep["orientations_mixtes"]["paires"][-1]
    assert last_mixed["faisable"] is False
    assert "Cheminement PMR" in last_mixed["motif"]
    assert last_mixed["places"] is None
    assert last_mixed["ecart_places"] is None
    assert last_mixed["pmr"] is None
    assert last_mixed["score_sur_100"] is None
    assert last_mixed["temps_calcul_s"] >= 0


def test_compatibilite_archive_sqlite_et_code_version_inconnu(client, tmp_path, monkeypatch):
    """Compatibilité avec une étude archivée dans SQLite et un rapport code_version='inconnu'."""
    custom_dir = tmp_path / "res_unknown"
    custom_dir.mkdir()
    base = json.loads((ROOT / "studio_benchmarks" / "comparaison_v2_vs_ameliore_01_plan_test_m.json").read_text("utf-8"))
    base["code_version"] = "inconnu"
    base["ameliore"]["code_version"] = "inconnu"
    (custom_dir / "comparaison_v2_vs_ameliore_01_plan_test_m.json").write_text(json.dumps(base), encoding="utf-8")
    monkeypatch.setattr(sb, "RESULTS_DIR", custom_dir)

    sample = client.get("/studio-api/sample/garage").json()
    saved = client.post(f"/studio-api/save/{sample['token']}").json()

    archived_resp = client.get(f"/studio-api/benchmarks/archive/{saved['analyse_id']}")
    assert archived_resp.status_code == 200
    archived_data = archived_resp.json()
    assert archived_data["comparaison"]["correspond_etude_active"] is True
    assert archived_data["comparaison"]["rapport_actif"]["code_version"] == "inconnu"
    assert archived_data["comparaison"]["rapport_actif"]["version_identique"] is False

    assert client.get("/studio-api/benchmarks/jeton-inexistant").status_code == 404
    assert client.get("/studio-api/benchmarks/archive/id-inexistant").status_code == 404
