"""Tests automatisés de bout en bout dans un vrai navigateur Chromium (CDP), avec et sans MLflow.

Vérifie dans le DOM réel de Parkform :
1. Parcours avec MLflow : Garage annoté -> 90° -> Générer -> Enregistrer -> Analyse -> Traçabilité
   -> Données et versions -> Réouverture depuis l'historique SQLite (compteurs 24, 22, 23, 24 et 2 PMR),
   puis détection d'un identifiant différent (« Identifiants incohérents ») et d'identifiants absents
   (1 absent puis 3 absents -> « Vérification impossible » et métriques non confirmées masquées).
2. Parcours sans MLflow (P13_MLFLOW_DISABLED=1) et avec P13_MLFLOW_UI mal formée : sauvegarde et
   consultation SQLite accessibles, bouton « Ouvrir MLflow » masqué.
"""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import urlopen

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _find_chromium_binary() -> str | None:
    for cmd in ("chrome", "google-chrome", "chromium", "msedge"):
        found = shutil.which(cmd)
        if found:
            return found
    candidates = (
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    )
    for path in candidates:
        if path.is_file():
            return str(path)
    return None


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_http(url: str, timeout: float = 20.0) -> bytes:
    deadline = time.monotonic() + timeout
    last_err: Exception | None = None
    while time.monotonic() < deadline:
        try:
            with urlopen(url, timeout=2) as resp:
                if resp.status == 200:
                    return resp.read()
        except (URLError, OSError) as err:
            last_err = err
            time.sleep(0.15)
    raise RuntimeError(f"Service injoignable sur {url} ({last_err})")


class _CdpSession:
    """Client Chrome DevTools Protocol minimal via websockets (fourni avec Uvicorn)."""

    def __init__(self, ws_url: str):
        self.ws_url = ws_url
        self._msg_id = 0

    async def _call(self, ws, method: str, params: dict | None = None) -> dict:
        self._msg_id += 1
        req_id = self._msg_id
        await ws.send(json.dumps({"id": req_id, "method": method, "params": params or {}}))
        while True:
            raw = await asyncio.wait_for(ws.recv(), timeout=30)
            msg = json.loads(raw)
            if msg.get("id") == req_id:
                if "error" in msg:
                    raise RuntimeError(f"Erreur CDP {method}: {msg['error']}")
                return msg.get("result", {})

    async def run_script(self, steps_fn):
        import websockets

        async with websockets.connect(self.ws_url, max_size=16 * 1024 * 1024) as ws:
            await self._call(ws, "Page.enable")
            await self._call(ws, "Runtime.enable")

            async def goto(url: str):
                await self._call(ws, "Page.navigate", {"url": url})

            async def evaluate(expression: str):
                res = await self._call(
                    ws,
                    "Runtime.evaluate",
                    {"expression": expression, "awaitPromise": True, "returnByValue": True},
                )
                if "exceptionDetails" in res:
                    raise RuntimeError(f"Exception JS : {res['exceptionDetails']}")
                return res.get("result", {}).get("value")

            async def wait_for(js_predicate: str, timeout: float = 30.0):
                deadline = time.monotonic() + timeout
                while time.monotonic() < deadline:
                    val = await evaluate(f"Boolean({js_predicate})")
                    if val:
                        return
                    await asyncio.sleep(0.15)
                body_preview = await evaluate("document.body ? document.body.innerText.slice(0, 800) : ''")
                raise AssertionError(f"Condition JS non atteinte ({js_predicate}). Extrait DOM:\n{body_preview}")

            return await steps_fn(goto, evaluate, wait_for)


@contextmanager
def _studio_and_browser(tmp_path: Path, extra_env: dict[str, str]):
    browser_bin = _find_chromium_binary()
    if not browser_bin:
        pytest.skip("Aucun navigateur Chromium / Edge disponible sur ce poste.")
    pytest.importorskip("websockets")

    app_port = _free_port()
    cdp_port = _free_port()
    db_path = tmp_path / "parking.sqlite3"
    mlflow_uri = f"sqlite:///{(tmp_path / 'mlflow.db').as_posix()}"

    env = os.environ.copy()
    env.update(
        {
            "PYTHONUTF8": "1",
            "PARKING_DB_PATH": str(db_path),
            "MLFLOW_TRACKING_URI": mlflow_uri,
            **extra_env,
        }
    )

    server = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "studio_api:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(app_port),
            "--log-level",
            "warning",
        ],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    user_dir = tmp_path / f"chrome_profile_{cdp_port}"
    user_dir.mkdir(parents=True, exist_ok=True)
    browser = subprocess.Popen(
        [
            browser_bin,
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            f"--remote-debugging-port={cdp_port}",
            f"--user-data-dir={user_dir}",
            "about:blank",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        _wait_http(f"http://127.0.0.1:{app_port}/sante")
        targets_raw = _wait_http(f"http://127.0.0.1:{cdp_port}/json/list")
        targets = json.loads(targets_raw.decode("utf-8"))
        page_target = next(t for t in targets if t.get("type") == "page")
        yield f"http://127.0.0.1:{app_port}", mlflow_uri, _CdpSession(page_target["webSocketDebuggerUrl"])
    finally:
        for proc in (browser, server):
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


def test_parcours_navigateur_avec_mlflow_reouverture_et_identifiants(tmp_path):
    """Teste dans le navigateur le parcours complet avec MLflow, réouverture, écart et identifiants absents."""
    pytest.importorskip("mlflow")
    from mlflow.tracking import MlflowClient

    env = {"P13_MLFLOW_DISABLED": "", "P13_MLFLOW_UI": "http://127.0.0.1:5002/"}
    with _studio_and_browser(tmp_path, env) as (base_url, mlflow_uri, cdp):

        async def scenario(goto, evaluate, wait_for):
            await goto(base_url + "/")
            await wait_for("document.querySelector('#project span')?.textContent?.length > 0")

            # 1. Choisir Garage annoté -> 90° -> Générer -> Enregistrer
            await evaluate("document.querySelector('#project').click()")
            await wait_for("Boolean(document.querySelector('[data-action=open][data-value=garage]'))")
            await evaluate("document.querySelector('[data-action=open][data-value=garage]').click()")
            await wait_for("document.querySelector('#project span')?.textContent.includes('Garage annoté')")
            await wait_for("document.querySelector('#wait').hidden === true")

            await evaluate("document.querySelector('[data-action=angle][data-value=\"90\"]').click()")
            await evaluate("document.querySelector('#generate').click()")
            await wait_for("document.querySelector('#wait').hidden === true && !document.querySelector('#save').disabled")

            await evaluate("document.querySelector('#save').click()")
            await wait_for("document.querySelector('#save')?.textContent.includes('Enregistrée')")

            # 2. Ouvrir Analyse -> Traçabilité : correspondance vérifiée + compteurs 24, 22, 23, 24 + lien MLflow
            await evaluate("document.querySelector('[data-action=mode][data-value=analysis]').click()")
            await wait_for(
                "document.querySelector('#tracking-details')?.innerText.includes('Run lu et cohérent avec l’étude')"
            )
            tracking_text = await evaluate("document.querySelector('#tracking-details').innerText")
            assert "p13-etudes" in tracking_text
            assert "FINISHED" in tracking_text
            assert "Ouvrir MLflow" in tracking_text
            link_href = await evaluate("document.querySelector('#tracking-details a.tracking-link')?.getAttribute('href')")
            assert link_href == "http://127.0.0.1:5002"

            rows = await evaluate(
                "Array.from(document.querySelectorAll('#tracking-details tbody tr')).map("
                "tr => Array.from(tr.children).map(td => td.textContent.trim()))"
            )
            assert rows == [
                ["A", "24", "2", "24", "2"],
                ["B", "22", "2", "22", "2"],
                ["C", "23", "2", "23", "2"],
                ["D", "24", "2", "24", "2"],
            ]

            # 3. Ouvrir Données et versions puis rouvrir l'étude depuis Historique local
            await evaluate("document.querySelector('[data-action=history][data-value=data]').click()")
            await wait_for("document.querySelector('#tracking-summary')?.innerText.includes('p13-modele-formes')")
            summary_text = await evaluate("document.querySelector('#tracking-summary').innerText")
            assert "Runs enregistrés" in summary_text
            assert "Ouvrir MLflow" in summary_text

            await evaluate("document.querySelector('.tabs [data-action=history]:not([data-value])').click()")
            await wait_for("Boolean(document.querySelector('[data-action=reopen]'))")
            analyse_id = await evaluate("document.querySelector('[data-action=reopen]').dataset.value")
            await evaluate("document.querySelector('[data-action=reopen]').click()")
            await wait_for("document.querySelector('#wait').hidden === true")

            await evaluate("document.querySelector('[data-action=mode][data-value=analysis]').click()")
            await wait_for(
                "document.querySelector('#tracking-details')?.innerText.includes('Run lu et cohérent avec l’étude')"
            )
            reopened_rows = await evaluate(
                "Array.from(document.querySelectorAll('#tracking-details tbody tr')).map("
                "tr => Array.from(tr.children).map(td => td.textContent.trim()))"
            )
            assert reopened_rows == rows
            return analyse_id

        analyse_id = asyncio.run(cdp.run_script(scenario))

        # Récupérer le run_id enregistré pour tester un identifiant différent puis absent dans le navigateur
        mlf = MlflowClient(tracking_uri=mlflow_uri)
        exp = mlf.get_experiment_by_name("p13-etudes")
        runs = mlf.search_runs([exp.experiment_id])
        assert len(runs) == 1
        run_id = runs[0].info.run_id
        original_gen = runs[0].data.tags["generation_id"]

        # 4. Identifiant différent -> « Identifiants incohérents » et métriques MLflow masquées
        mlf.set_tag(run_id, "generation_id", "identifiant-contradictoire")

        async def check_mismatch(goto, evaluate, wait_for):
            await evaluate("document.querySelector('[data-action=mode][data-value=design]').click()")
            await evaluate("document.querySelector('[data-action=mode][data-value=analysis]').click()")
            await wait_for(
                "document.querySelector('#tracking-details')?.innerText.includes('Identifiants incohérents')"
            )
            masked_rows = await evaluate(
                "Array.from(document.querySelectorAll('#tracking-details tbody tr')).map("
                "tr => Array.from(tr.children).map(td => td.textContent.trim()))"
            )
            assert masked_rows == [
                ["A", "24", "2", "—", "—"],
                ["B", "22", "2", "—", "—"],
                ["C", "23", "2", "—", "—"],
                ["D", "24", "2", "—", "—"],
            ]

        asyncio.run(cdp.run_script(check_mismatch))

        # 5. Un seul identifiant absent, puis les trois absents -> « Vérification impossible »
        mlf.set_tag(run_id, "generation_id", original_gen)
        mlf.delete_tag(run_id, "analyse_id")

        async def check_missing_id(goto, evaluate, wait_for):
            await evaluate("document.querySelector('[data-action=mode][data-value=design]').click()")
            await evaluate("document.querySelector('[data-action=mode][data-value=analysis]').click()")
            await wait_for(
                "document.querySelector('#tracking-details')?.innerText.includes('Vérification impossible')"
            )
            txt = await evaluate("document.querySelector('#tracking-details').innerText")
            assert "Temps suivi" not in txt
            masked_rows = await evaluate(
                "Array.from(document.querySelectorAll('#tracking-details tbody tr')).map("
                "tr => Array.from(tr.children).map(td => td.textContent.trim()))"
            )
            assert all(r[3] == "—" and r[4] == "—" for r in masked_rows)

        asyncio.run(cdp.run_script(check_missing_id))

        mlf.delete_tag(run_id, "generation_id")
        mlf.delete_tag(run_id, "plan_sha256")
        asyncio.run(cdp.run_script(check_missing_id))
        assert analyse_id


def test_parcours_navigateur_sans_mlflow_et_url_ui_mal_formee(tmp_path):
    """Sans MLflow et avec P13_MLFLOW_UI mal formée, SQLite fonctionne et « Ouvrir MLflow » est masqué."""
    env = {"P13_MLFLOW_DISABLED": "1", "P13_MLFLOW_UI": "http://[::1"}
    with _studio_and_browser(tmp_path, env) as (base_url, _, cdp):

        async def scenario(goto, evaluate, wait_for):
            await goto(base_url + "/")
            await wait_for("document.querySelector('#project span')?.textContent?.length > 0")

            await evaluate("document.querySelector('#project').click()")
            await wait_for("Boolean(document.querySelector('[data-action=open][data-value=garage]'))")
            await evaluate("document.querySelector('[data-action=open][data-value=garage]').click()")
            await wait_for("document.querySelector('#project span')?.textContent.includes('Garage annoté')")
            await wait_for("document.querySelector('#wait').hidden === true")

            await evaluate("document.querySelector('#save').click()")
            await wait_for("document.querySelector('#save')?.textContent.includes('Enregistrée')")

            await evaluate("document.querySelector('[data-action=mode][data-value=analysis]').click()")
            await wait_for(
                "document.querySelector('#tracking-details')?.innerText.includes('Suivi désactivé')"
            )
            has_link = await evaluate("Boolean(document.querySelector('#tracking-details a.tracking-link'))")
            assert has_link is False

            rows = await evaluate(
                "Array.from(document.querySelectorAll('#tracking-details tbody tr')).map("
                "tr => Array.from(tr.children).map(td => td.textContent.trim()))"
            )
            assert rows == [
                ["A", "24", "2", "—", "—"],
                ["B", "22", "2", "—", "—"],
                ["C", "23", "2", "—", "—"],
                ["D", "24", "2", "—", "—"],
            ]

            await evaluate("document.querySelector('[data-action=history][data-value=data]').click()")
            await wait_for("document.querySelector('#tracking-summary')?.innerText.includes('Suivi des études')")
            modal_text = await evaluate("document.querySelector('#modal').innerText")
            assert "disponible" in modal_text  # Base SQLite accessible
            assert "Ouvrir MLflow" not in modal_text

        asyncio.run(cdp.run_script(scenario))
