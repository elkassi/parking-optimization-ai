"""Tests de non-régression ciblés sur les cinq points de finalisation Parkform."""

from __future__ import annotations

import asyncio
import gzip
from io import BytesIO
import json
from pathlib import Path
from secrets import token_urlsafe
from urllib.request import Request, urlopen
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

import studio_api
import studio_snapshot
from parking.cad import converter_path
from tests.test_tracking_browser import _studio_and_browser

ROOT = Path(__file__).resolve().parents[1]


def test_distribution_docker_et_lanceurs_windows():
    """Vérifie Dockerfile, .dockerignore et la détection des dépendances des lanceurs."""
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "FROM python:3.13-slim" in dockerfile
    assert "plotly" not in dockerfile.split("RUN sed")[1].splitlines()[0]
    assert "pip check" in dockerfile

    dockerignore = (ROOT / ".dockerignore").read_text(encoding="utf-8")
    required_entries = (
        "!models/shape_classifier.joblib",
        "!models/shape_classifier.json",
        "!docs/modele.md",
        "!exemples/demo/Demo-3-sources.dxf",
        "!studio_benchmarks/comparaison_v2_vs_ameliore_01_plan_test_m.json",
        "!studio_benchmarks/comparaison_v2_vs_ameliore_plan_vision.json",
        "!studio_benchmarks/performances_ortools.json",
        "!studio_samples/terrain.json.gz",
    )
    for entry in required_entries:
        assert entry in dockerignore, f"Entrée manquante dans .dockerignore : {entry}"
        rel_path = ROOT / entry.lstrip("!")
        assert rel_path.is_file(), f"Fichier distribué introuvable : {rel_path}"

    for forbidden in ("sqlite3", "mlflow.db", ".venv", "node_modules"):
        assert f"!{forbidden}" not in dockerignore

    parkform_bat = (ROOT / "Ouvrir Parkform.bat").read_text(encoding="utf-8")
    for dep in ("plotly", "sklearn", "joblib", "scikit-learn", "1.10.0", "3.13"):
        assert dep in parkform_bat

    demarrer_bat = (ROOT / "Demarrer.bat").read_text(encoding="utf-8")
    for dep in ("plotly", "sklearn", "joblib", "1.10.0", "3.13"):
        assert dep in demarrer_bat


def test_huit_archives_schema_vision_et_terrain_dwg(monkeypatch):
    """Contrôle le schéma vision des huit archives et l'aperçu/export DWG terrain."""
    assert len(studio_snapshot.FILES) == 8
    for plan_id in studio_snapshot.FILES:
        archive_path = studio_snapshot.SAMPLES / f"{plan_id}.json.gz"
        assert archive_path.is_file()
        with gzip.open(archive_path, "rt", encoding="utf-8") as stream:
            result = json.load(stream)["result"]
        assert "vision_model" in result["parametres"]
        assert isinstance(result["parametres"]["vision_model"], bool)
        assert isinstance(result["plan"].get("objets"), list)
        stats = result["plan"].get("vision_stats")
        assert isinstance(stats, dict)
        assert {"mode_actif", "modele_disponible", "modele_statut", "appels_modele", "predictions_retenues"} <= stats.keys()

    if not converter_path():
        pytest.skip("La conversion de terrain-01.dwg nécessite LibreDWG.")

    with TestClient(studio_api.app, client=("127.0.0.1", 50000)) as client:
        sample = client.get("/studio-api/sample/terrain")
        assert sample.status_code == 200
        body = sample.json()
        assert body["plan_id"] == "terrain"
        assert body["parametres"]["vision_model"] is True
        assert isinstance(body["plan"]["objets"], list)
        assert body["plan"]["vision_stats"]["mode_actif"] == "calques"

        preview = client.post(
            "/studio-api/preview",
            data={"plan_id": "terrain", "parametres": json.dumps({"units": "m"})},
        )
        assert preview.status_code == 200
        assert preview.json()["sha256"] == body["sha256"]

        zip_resp = client.get(f"/studio-api/export/{body['token']}/zip")
        assert zip_resp.status_code == 200
        with ZipFile(BytesIO(zip_resp.content)) as archive:
            assert "Resultat attendu - Projet 13.pdf" in archive.namelist()
            assert "indicateurs.json" in archive.namelist()


def test_navigateur_mode_protege_cle_api_toutes_vues(tmp_path):
    """Vérifie en mode protégé P13_API_KEY qu'aucune vue n'échoue en 401 après connexion."""
    api_key = token_urlsafe(24)
    has_mlflow = pytest.importorskip is not None
    try:
        import mlflow  # noqa: F401
        mlflow_disabled = ""
    except ImportError:
        mlflow_disabled = "1"
    env = {
        "P13_API_KEY": api_key,
        "P13_LOCAL_DEMO": "",
        "P13_MLFLOW_DISABLED": mlflow_disabled,
    }
    with _studio_and_browser(tmp_path, env) as (base_url, _, cdp):

        async def scenario(goto, evaluate, wait_for):
            await goto(base_url + "/")
            # Le dialogue de saisie de clé doit s'ouvrir suite au 401 initial
            await wait_for("Boolean(document.querySelector('#access-key'))")
            await evaluate(
                f"""(() => {{
                    const input = document.querySelector('#access-key');
                    input.value = {json.dumps(api_key)};
                    input.form.querySelector('button[value="open"]').click();
                }})()"""
            )
            await wait_for("document.querySelector('#project span')?.textContent?.length > 0")
            await wait_for("document.querySelector('#wait').hidden === true")

            # Installer un observateur fetch pour garantir zéro 401 après authentification
            await evaluate(
                """(() => {
                    window.__postAuthStatuses = [];
                    const orig = window.fetch.bind(window);
                    window.fetch = async (...args) => {
                        const res = await orig(...args);
                        const url = typeof args[0] === 'string' ? args[0] : args[0]?.url || '';
                        window.__postAuthStatuses.push({ url, status: res.status });
                        return res;
                    };
                })()"""
            )

            # 1. Aide
            await evaluate("document.querySelector('[data-action=help]').click()")
            await wait_for("document.querySelector('#modal')?.open && document.querySelector('#modal').innerText.includes('Resultat attendu - Projet 13.pdf')")
            await evaluate("document.querySelector('#modal [data-action=close]').click()")

            # 2. Ouvrir Garage annoté -> Comparaison -> Benchmarks OR-Tools
            await evaluate("document.querySelector('#project').click()")
            await wait_for("Boolean(document.querySelector('[data-action=open][data-value=garage]'))")
            await evaluate("document.querySelector('[data-action=open][data-value=garage]').click()")
            await wait_for("document.querySelector('#project span')?.textContent.includes('Garage annoté') && document.querySelector('#wait').hidden")

            await evaluate("document.querySelector('[data-action=mode][data-value=compare]').click()")
            await wait_for("document.querySelector('#ortools-benchmarks')?.innerText.includes('Performances et benchmarks OR-Tools')")
            bench_txt = await evaluate("document.querySelector('#ortools-benchmarks').innerText")
            assert "Clé API absente" not in bench_txt
            assert "401" not in bench_txt

            # 3. Enregistrer l'étude puis vérifier Analyse -> Fiche du modèle et Traçabilité
            await evaluate("document.querySelector('[data-action=mode][data-value=design]').click()")
            await evaluate("document.querySelector('#save').click()")
            await wait_for("document.querySelector('#save')?.textContent.includes('Enregistrée')")

            await evaluate("document.querySelector('[data-action=mode][data-value=analysis]').click()")
            await wait_for("document.querySelector('#model-card-section')?.innerText.includes('Disponibilité du classifieur binaire')")
            expected_tracking = "Suivi désactivé" if mlflow_disabled else "Run lu et cohérent avec l’étude"
            await wait_for(f"document.querySelector('#tracking-details')?.innerText.includes({json.dumps(expected_tracking)})")

            await evaluate("document.querySelector('[data-action=model]').click()")
            await wait_for("document.querySelector('#modal')?.open && document.querySelector('#modal').innerText.includes('Version de la fiche du modèle')")
            await evaluate("document.querySelector('#modal [data-action=close]').click()")

            # 4. Données et versions (Catalogue + résumé MLflow)
            await evaluate("document.querySelector('[data-action=history][data-value=data]').click()")
            await wait_for("document.querySelector('#tracking-summary')?.innerText.includes('Suivi des études')")
            await evaluate("document.querySelector('#modal [data-action=close]').click()")

            statuses = await evaluate("window.__postAuthStatuses")
            assert statuses, "Aucun appel API observé après connexion"
            assert all(item["status"] < 400 for item in statuses), f"Appels en erreur après connexion : {statuses}"

        asyncio.run(cdp.run_script(scenario))


def test_navigateur_classement_zip_et_repli_pmr(tmp_path):
    """Vérifie § 11.7 (classement D, C, A dans le ZIP, filtres, 0/1/2/4 profils) et § 11.4 (PMR 2 -> 5 -> 20)."""
    env = {"P13_MLFLOW_DISABLED": "1"}
    with _studio_and_browser(tmp_path, env) as (base_url, _, cdp):

        def fetch_zip(token: str, profiles: list[str]) -> bytes:
            query = ",".join(profiles)
            req = Request(f"{base_url}/studio-api/export/{token}/zip?profiles={query}")
            with urlopen(req, timeout=30) as resp:
                assert resp.status == 200
                return resp.read()

        async def scenario(goto, evaluate, wait_for):
            await goto(base_url + "/")
            await wait_for("document.querySelector('#project span')?.textContent?.length > 0 && document.querySelector('#wait').hidden")

            # Intercepteur pour connaître le dernier token et compter les appels /solve
            await evaluate(
                """(() => {
                    window.__solveCount = 0;
                    window.__lastToken = null;
                    window.__lastExportUrl = null;
                    const orig = window.fetch.bind(window);
                    window.fetch = async (...args) => {
                        const res = await orig(...args);
                        const url = typeof args[0] === 'string' ? args[0] : args[0]?.url || '';
                        if (url.includes('/solve')) window.__solveCount += 1;
                        if (url.includes('/export/')) window.__lastExportUrl = url;
                        if (url.includes('/sample/') || url.includes('/solve')) {
                            try {
                                const clone = res.clone();
                                const data = await clone.json();
                                if (data && data.token) window.__lastToken = data.token;
                            } catch {}
                        }
                        return res;
                    };
                })()"""
            )

            # Ouvrir Garage annoté
            await evaluate("document.querySelector('#project').click()")
            await wait_for("Boolean(document.querySelector('[data-action=open][data-value=garage]'))")
            await evaluate("document.querySelector('[data-action=open][data-value=garage]').click()")
            await wait_for("document.querySelector('#project span')?.textContent.includes('Garage annoté') && document.querySelector('#wait').hidden")
            garage_token = await evaluate("window.__lastToken")
            assert garage_token

            async def run_assistant(prompt_text: str):
                await evaluate("document.querySelector('[data-action=assistant]').click()")
                await wait_for("Boolean(document.querySelector('#command input'))")
                await evaluate(
                    f"""(() => {{
                        const inp = document.querySelector('#command input');
                        inp.value = {json.dumps(prompt_text)};
                        document.querySelector('#command').requestSubmit();
                    }})()"""
                )
                await wait_for("!document.querySelector('#modal').open")

            # --- § 11.7 : « Comparer les trois meilleures implantations » -> D, C, A ---
            await run_assistant("Comparer les trois meilleures implantations")
            await wait_for("document.querySelectorAll('#report .comparison .variant').length === 3")
            displayed = await evaluate(
                "Array.from(document.querySelectorAll('#report .comparison .variant .letter')).map(el => el.textContent.trim())"
            )
            assert displayed == ["D", "C", "A"]

            await evaluate("document.querySelector('#export').click()")
            await wait_for("document.querySelector('#modal')?.open")
            modal_text = await evaluate("document.querySelector('#modal').innerText")
            assert "Resultat attendu - Projet 13.pdf" in modal_text
            checked = await evaluate(
                "Array.from(document.querySelectorAll('#modal .included:checked')).map(el => el.value)"
            )
            assert checked == ["D", "C", "A"]

            # Sélection vide -> message d'erreur explicite
            await evaluate("document.querySelectorAll('#modal .included').forEach(c => { c.checked = false; })")
            await evaluate("document.querySelector('[data-action=download][data-value=zip]').click()")
            await wait_for("document.querySelector('#modal .dialog-error')?.textContent.includes('Sélectionnez au moins une variante.')")

            # Tout sélectionner (4 profils conservant l'ordre classé D, C, A, B)
            await evaluate("document.querySelector('#modal [data-action=all]').click()")
            checked_all = await evaluate(
                "Array.from(document.querySelectorAll('#modal .included:checked')).map(el => el.value)"
            )
            assert checked_all == ["D", "C", "A", "B"]
            await evaluate("document.querySelector('#modal [data-action=close]').click()")

            # Filtres A et C avec 45° et 90° sans appel au solveur
            await evaluate("document.querySelector('nav [data-action=mode][data-value=compare]').click()")
            solves_before = await evaluate("window.__solveCount")
            for action_sel in (
                "[data-action=toggle-profile][data-value=B]",
                "[data-action=toggle-profile][data-value=D]",
                "[data-action=toggle-angle][data-value=\"60\"]",
            ):
                await evaluate(f"document.querySelector('{action_sel}').click()")
            solves_after = await evaluate("window.__solveCount")
            assert solves_after == solves_before == 0
            await evaluate("document.querySelector('#export').click()")
            checked_ac = await evaluate(
                "Array.from(document.querySelectorAll('#modal .included:checked')).map(el => el.value)"
            )
            assert checked_ac == ["A", "C"]
            await evaluate("document.querySelector('#modal [data-action=close]').click()")

            # --- § 11.4 : 2 PMR -> « Ajouter 3 places PMR » (5 PMR) -> « Prévoir 20 places PMR » ---
            await evaluate("document.querySelector('nav [data-action=mode][data-value=design]').click()")
            await run_assistant("Ajouter 3 places PMR")
            assert await evaluate("Number(document.querySelector('#min_pmr').value)") == 5
            assert await evaluate("document.querySelector('#export').disabled") is True
            await evaluate("document.querySelector('#generate').click()")
            await wait_for("document.querySelector('#wait').hidden === true && window.__solveCount === 1")
            pmr5_token = await evaluate("window.__lastToken")
            assert pmr5_token and pmr5_token != garage_token
            assert await evaluate("document.querySelectorAll('#variants [data-action=select]').length") == 4
            assert await evaluate("document.querySelector('#export').disabled") is False

            # Demande impossible de 20 PMR : ne jamais présenter l'ancien résultat comme satisfaisant 20 PMR
            await run_assistant("Prévoir 20 places PMR")
            assert await evaluate("Number(document.querySelector('#min_pmr').value)") == 20
            assert await evaluate("document.querySelector('#export').disabled") is True
            await evaluate("document.querySelector('#generate').click()")
            await wait_for("document.querySelector('#wait').hidden === true && window.__solveCount === 2")

            toast_text = await evaluate("document.querySelector('#toast').textContent")
            assert "20 places PMR" in toast_text and "5 places PMR" in toast_text
            assert await evaluate("Number(document.querySelector('#min_pmr').value)") == 5
            assert await evaluate("document.querySelectorAll('#variants [data-action=select]').length") == 4
            assert await evaluate("document.querySelector('#export').disabled") is False

            # Vérifier que l'action Exporter utilise toujours le jeton de l'étude valide à 5 PMR
            await evaluate("document.querySelector('#export').click()")
            await wait_for("document.querySelector('#modal')?.open")
            await evaluate("document.querySelector('[data-action=download][data-value=json]').click()")
            await wait_for("Boolean(window.__lastExportUrl)")
            export_url = await evaluate("window.__lastExportUrl")
            assert f"/export/{pmr5_token}/json" in export_url
            await evaluate("document.querySelector('#modal [data-action=close]').click()")

            # Changement de plan vers un plan sans résultat précalculé, puis demande impossible sans étude précédente
            await evaluate("document.querySelector('#project').click()")
            await wait_for("Boolean(document.querySelector('[data-action=open][data-value=demo-3-sources]'))")
            await evaluate("document.querySelector('[data-action=open][data-value=demo-3-sources]').click()")
            await wait_for("document.querySelector('#project span')?.textContent.includes('Démo 3 sources') && document.querySelector('#wait').hidden")
            await run_assistant("Prévoir 20 places PMR")
            await evaluate("document.querySelector('#generate').click()")
            await wait_for("document.querySelector('#wait').hidden === true && window.__solveCount === 3")
            assert await evaluate("document.querySelectorAll('#variants [data-action=select]').length") == 0
            assert await evaluate("document.querySelector('#export').disabled") is True
            empty_text = await evaluate("document.querySelector('#variants').innerText")
            assert "Aucune variante réalisable trouvée" in empty_text

            return garage_token, checked, checked_ac, checked_all, pmr5_token

        garage_token, ranked_profiles, ac_profiles, all_profiles, pmr5_token = asyncio.run(
            cdp.run_script(scenario)
        )

        # Vérifier le contenu binaire réel des ZIP pour 3 profils classés (D, C, A), 1, 2 et 4 profils
        for profiles, expected_dxfs in (
            (ranked_profiles, {"variante-04.dxf", "variante-03.dxf", "variante-01.dxf"}),
            (["D"], {"variante-04.dxf"}),
            (ac_profiles, {"variante-01.dxf", "variante-03.dxf"}),
            (all_profiles, {"variante-04.dxf", "variante-03.dxf", "variante-01.dxf", "variante-02.dxf"}),
        ):
            raw_zip = fetch_zip(garage_token, profiles)
            with ZipFile(BytesIO(raw_zip)) as zf:
                dxfs = {n for n in zf.namelist() if n.endswith(".dxf")}
                assert dxfs == expected_dxfs
                data = json.loads(zf.read("indicateurs.json"))
                assert [v["profil"] for v in data["variantes"]] == profiles
                titles_order = [v["titre"] for v in data["variantes"]]
                pdf = PdfReader(BytesIO(zf.read("Resultat attendu - Projet 13.pdf")))
                assert len(pdf.pages) == len(profiles) + 1
                page1 = pdf.pages[0].extract_text()
                positions = [page1.index(t) for t in titles_order]
                assert positions == sorted(positions), f"Ordre dans la page 1 du PDF invalide : {titles_order}"
                for title, page in zip(titles_order, pdf.pages[1:], strict=True):
                    assert title in page.extract_text()

        # Vérifier que l'export conservé après l'échec à 20 PMR décrit bien l'étude valide à 5 PMR
        pmr5_zip = fetch_zip(pmr5_token, ["A", "C"])
        with ZipFile(BytesIO(pmr5_zip)) as zf:
            pmr5_data = json.loads(zf.read("indicateurs.json"))
            assert pmr5_data["parametres"]["min_pmr"] == 5
            assert all(v["indicateurs"]["pmr"] >= 5 for v in pmr5_data["variantes"])
