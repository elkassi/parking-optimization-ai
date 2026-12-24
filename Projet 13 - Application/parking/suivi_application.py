"""Raccordement optionnel de MLflow pour les études sauvegardées."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
from threading import Lock
from time import time
from typing import Any


_RUN_LOCK = Lock()
EXPERIMENT = "p13-etudes"
DEFAULT_URI = "sqlite:///mlflow.db"
ROOT = Path(__file__).resolve().parents[1]


def _code_version() -> str:
    try:
        result = subprocess.run(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
        return result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "inconnu"


def _disabled() -> bool:
    return os.getenv("P13_MLFLOW_DISABLED", "").strip().lower() in {"1", "true", "oui"}


def _uri() -> str:
    return os.getenv("MLFLOW_TRACKING_URI", DEFAULT_URI)


def _safe_name(value: object) -> str:
    return "".join(ch if ch.isalnum() or ch in "_-" else "_" for ch in str(value))


def _number(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parameters(etude: dict[str, Any]) -> dict[str, str]:
    result: dict[str, str] = {}
    params = etude.get("parametres", {})
    if not isinstance(params, dict):
        return result
    blocked = {"chemin", "fichier", "path", "dessin", "geometrie", "geometry"}
    for key, value in params.items():
        key_text = str(key)
        if any(word in key_text.lower() for word in blocked):
            continue
        if isinstance(value, (dict, list)):
            import json

            value = json.dumps(value, ensure_ascii=False, sort_keys=True)
        result[f"param_{_safe_name(key_text)}"] = str(value)
    return result


def _metrics(etude: dict[str, Any]) -> dict[str, float]:
    result: dict[str, float] = {}
    duration = next(
        (
            etude[key]
            for key in ("duree_s", "temps_secondes", "temps_calcul_s")
            if key in etude
        ),
        None,
    )
    duration_number = _number(duration)
    if duration_number is not None:
        result["temps_calcul_s"] = duration_number

    variants = etude.get("variantes", [])
    if not isinstance(variants, list):
        return result
    for variant in variants:
        if not isinstance(variant, dict):
            continue
        profile = variant.get("profil")
        if profile is None:
            continue
        prefix = f"profil_{_safe_name(profile)}"
        indicators = variant.get("indicateurs", {})
        if not isinstance(indicators, dict):
            continue
        for key, value in indicators.items():
            number = _number(value)
            if number is not None:
                result[f"{prefix}_{_safe_name(key)}"] = number
    return result


def _tags(etude: dict[str, Any]) -> dict[str, str]:
    result = {
        "generation_id": str(etude["generation_id"]),
        "code_version": _code_version(),
    }
    for key in ("plan_sha256", "analyse_id", "version_dvc"):
        value = etude.get(key)
        if value is not None and str(value):
            result[key] = str(value)
    return result


def _existing_run(client, experiment_id: str, generation_id: str):
    escaped = generation_id.replace("\\", "\\\\").replace("'", "\\'")
    runs = client.search_runs(
        [experiment_id],
        filter_string=f"tags.generation_id = '{escaped}'",
        max_results=1,
    )
    return runs[0] if runs else None


def _log_study(client, experiment_id: str, etude: dict[str, Any]) -> str | None:
    from mlflow.entities import Metric, Param, RunTag

    generation_id = etude["generation_id"]
    existing = _existing_run(client, experiment_id, generation_id)
    if etude.get("run_id") and (existing is None or existing.info.run_id != etude["run_id"]):
        print("[!] Run MLflow incompatible avec cette génération.")
        return None
    if existing is not None:
        run_id = existing.info.run_id
        if etude.get("plan_sha256") and existing.data.tags.get("plan_sha256") not in (
            None, etude["plan_sha256"]
        ):
            print("[!] Empreinte MLflow incompatible avec cette génération.")
            return None
        tags = [
            RunTag(key, str(etude[key]))
            for key in ("analyse_id", "version_dvc")
            if etude.get(key) and existing.data.tags.get(key) != str(etude[key])
        ]
        if tags:
            client.log_batch(run_id, tags=tags)
        if existing.info.status == "FINISHED":
            return run_id
    else:
        run = client.create_run(
            experiment_id, run_name=f"etude-{generation_id}", tags=_tags(etude)
        )
        run_id = run.info.run_id

    try:
        params = {"generation_id": generation_id, **_parameters(etude)}
        if etude.get("plan_sha256"):
            params["plan_sha256"] = str(etude["plan_sha256"])
        timestamp = int(time() * 1000)
        client.log_batch(
            run_id,
            params=[Param(key, value) for key, value in params.items()],
            metrics=[Metric(key, value, timestamp, 0) for key, value in _metrics(etude).items()],
        )
        client.set_terminated(run_id, status="FINISHED")
        return run_id
    except Exception:
        client.set_terminated(run_id, status="FAILED")
        raise


def suivre_etude(etude: dict[str, Any]) -> str | None:
    """Enregistre une étude et réutilise au plus un run par generation_id."""
    if _disabled():
        return None
    generation_id = str(etude.get("generation_id") or "").strip()
    if not generation_id:
        print("[!] Suivi MLflow ignoré : generation_id absent.")
        return None

    try:
        from mlflow.tracking import MlflowClient

        client = MlflowClient(tracking_uri=_uri())
        # La génération et la sauvegarde peuvent venir de deux sessions Streamlit.
        with _RUN_LOCK:
            experiment = client.get_experiment_by_name(EXPERIMENT)
            experiment_id = (
                experiment.experiment_id if experiment else client.create_experiment(EXPERIMENT)
            )
            return _log_study(client, experiment_id, {**etude, "generation_id": generation_id})
    except ImportError:
        print("[!] Suivi MLflow ignoré : dépendance mlflow indisponible.")
    except Exception as error:
        # Un fournisseur facultatif ne doit ni bloquer l'étude ni exposer son URI.
        print(f"[!] Suivi MLflow indisponible ({type(error).__name__}).")
    return None


def lire_metriques(run_id: str) -> dict[str, Any] | None:
    """Lit les données sûres d'un run pour le tableau de bord."""
    if _disabled():
        return None
    try:
        from mlflow.tracking import MlflowClient

        run = MlflowClient(tracking_uri=_uri()).get_run(run_id)
        return {
            "run_id": run.info.run_id,
            "status": run.info.status,
            "metrics": dict(run.data.metrics),
            "params": dict(run.data.params),
            "tags": dict(run.data.tags),
        }
    except ImportError:
        print("[!] Lecture MLflow ignorée : dépendance mlflow indisponible.")
    except Exception as error:
        print(f"[!] Lecture MLflow indisponible ({type(error).__name__}).")
    return None
