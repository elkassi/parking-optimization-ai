"""Raccordement optionnel de MLflow pour les études sauvegardées."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
from typing import Any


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


def _set_context_tags(client, run_id: str, etude: dict[str, Any]) -> None:
    for key, value in _tags(etude).items():
        if key != "generation_id":
            client.set_tag(run_id, key, value)
    for key in ("analyse_id", "version_dvc"):
        value = etude.get(key)
        if value is not None and str(value):
            client.set_tag(run_id, key, str(value))


def suivre_etude(etude: dict[str, Any]) -> str | None:
    """Enregistre une étude et réutilise au plus un run par generation_id."""
    if _disabled():
        return None
    generation_id = str(etude.get("generation_id", "")).strip()
    if not generation_id:
        print("[!] Suivi MLflow ignoré : generation_id absent.")
        return None

    try:
        from mlflow.exceptions import MlflowException
        from mlflow.tracking import MlflowClient

        client = MlflowClient(tracking_uri=_uri())
        experiment = client.get_experiment_by_name(EXPERIMENT)
        experiment_id = (
            experiment.experiment_id
            if experiment is not None
            else client.create_experiment(EXPERIMENT)
        )

        run_id = etude.get("run_id")
        if run_id:
            try:
                client.get_run(str(run_id))
                _set_context_tags(client, str(run_id), etude)
                return str(run_id)
            except MlflowException:
                pass

        existing = _existing_run(client, experiment_id, generation_id)
        if existing is not None:
            run_id = existing.info.run_id
            _set_context_tags(client, run_id, etude)
            return run_id

        tags = _tags(etude)
        run = client.create_run(experiment_id, run_name=f"etude-{generation_id}", tags=tags)
        run_id = run.info.run_id
        params = {
            "generation_id": generation_id,
            **_parameters(etude),
        }
        plan_sha256 = etude.get("plan_sha256")
        if plan_sha256:
            params["plan_sha256"] = str(plan_sha256)
        if params:
            for key, value in params.items():
                client.log_param(run_id, key, value)
        metrics = _metrics(etude)
        if metrics:
            for key, value in metrics.items():
                client.log_metric(run_id, key, value)
        return run_id
    except ImportError:
        print("[!] Suivi MLflow ignoré : dépendance mlflow indisponible.")
        return None
    except (OSError, ValueError, MlflowException) as error:
        print(f"[!] Suivi MLflow indisponible : {error}")
        return None


def lire_metriques(run_id: str) -> dict[str, Any] | None:
    """Lit les données sûres d'un run pour le tableau de bord."""
    try:
        from mlflow.exceptions import MlflowException
        from mlflow.tracking import MlflowClient

        run = MlflowClient(tracking_uri=_uri()).get_run(run_id)
        return {
            "run_id": run.info.run_id,
            "metrics": dict(run.data.metrics),
            "params": dict(run.data.params),
            "tags": dict(run.data.tags),
        }
    except ImportError:
        print("[!] Lecture MLflow ignorée : dépendance mlflow indisponible.")
    except (OSError, ValueError, MlflowException) as error:
        print(f"[!] Lecture MLflow indisponible : {error}")
    return None
