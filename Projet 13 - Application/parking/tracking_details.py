"""Lecture ciblée du suivi MLflow pour Parkform (études et modèle de formes).

Ce module ne crée aucun run et n'écrit ni dans SQLite ni dans MLflow. Il ne renvoie
au client ni URI de suivi, ni chemin local, ni secret : seulement des identifiants,
des statuts et des métriques déjà enregistrées.
"""
from __future__ import annotations

import ipaddress
import json
import os
from pathlib import Path
import re
from typing import Any
from urllib.parse import urlparse

from . import history
from .suivi_application import EXPERIMENT as ETUDES, _disabled, _uri, lire_metriques

MODELE = "p13-modele-formes"
PROFILS = ("A", "B", "C", "D")
IDENTIFIANTS = ("generation_id", "plan_sha256", "analyse_id")
MODEL_DIR = Path(__file__).resolve().parents[1] / "models"
CLASSES = ("mur", "poteau", "porte", "escalier", "autre")
_DNS_LABEL = re.compile(r"^[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?$")


def _valid_hostname(host: str | None, *, bracketed: bool) -> bool:
    if not host:
        return False
    if bracketed:
        try:
            ip6 = ipaddress.IPv6Address(host)
        except ValueError:
            return False
        return not ip6.is_unspecified
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        return isinstance(ip, ipaddress.IPv4Address) and not ip.is_unspecified

    if len(host) > 253 or host.startswith(".") or host.endswith("."):
        return False
    labels = host.split(".")
    if any(not _DNS_LABEL.fullmatch(label) for label in labels):
        return False
    if labels[-1].isdigit():
        return False
    return True


def mlflow_ui() -> str | None:
    """Adresse de l'interface MLflow, seulement si P13_MLFLOW_UI a un hôte et un port HTTP(S) valides."""
    value = os.getenv("P13_MLFLOW_UI", "").strip()
    if not value or any(ch.isspace() or ord(ch) < 32 for ch in value):
        return None
    try:
        parsed = urlparse(value)
    except ValueError:
        return None
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None
    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
        return None

    netloc = parsed.netloc
    bracketed = netloc.startswith("[")
    if bracketed:
        if "]" not in netloc:
            return None
        _, port_part = netloc.split("]", 1)
    elif ":" in netloc:
        if netloc.count(":") > 1:
            return None
        _, raw_port = netloc.split(":", 1)
        port_part = ":" + raw_port
    else:
        port_part = ""

    if port_part:
        digits = port_part[1:]
        if not port_part.startswith(":") or not digits or not digits.isascii() or not digits.isdigit():
            return None

    try:
        port = parsed.port
    except ValueError:
        return None
    if port is not None and not (1 <= port <= 65535):
        return None
    if not _valid_hostname(parsed.hostname, bracketed=bracketed):
        return None
    return value.rstrip("/")


def _etat_module() -> str:
    if _disabled():
        return "désactivé"
    try:
        import mlflow  # noqa: F401
    except ImportError:
        return "indisponible"
    return "disponible"


def _client():
    from mlflow.tracking import MlflowClient

    return MlflowClient(tracking_uri=_uri())


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _profils_sqlite(etude: dict) -> dict[str, dict]:
    result = {}
    for variant in etude.get("variantes") or []:
        indicateurs = variant.get("indicateurs") or {}
        result[str(variant.get("profil"))] = dict(
            total=_number(indicateurs.get("total")), pmr=_number(indicateurs.get("pmr")),
        )
    return result


def _profils_mlflow(metrics: dict[str, float]) -> dict[str, dict]:
    result = {}
    for code in PROFILS:
        total = metrics.get(f"profil_{code}_total")
        pmr = metrics.get(f"profil_{code}_pmr")
        if total is not None or pmr is not None:
            result[code] = dict(total=total, pmr=pmr)
    return result


def details_etude(analyse_id: str) -> dict | None:
    """Détail du suivi d'une étude enregistrée. None si l'étude n'existe pas dans SQLite."""
    if not history.database_path().is_file():
        return None  # Ne jamais créer de base pour une simple lecture.
    etude = history.get_analysis(analyse_id)
    if etude is None:
        return None
    sqlite_ids = {key: etude.get(key) for key in IDENTIFIANTS}
    run_id = etude.get("run_id")
    result = dict(
        analyse_id=etude["analyse_id"],
        generation_id=etude.get("generation_id"),
        plan_sha256=etude.get("plan_sha256"),
        version_dvc=etude.get("version_dvc"),
        run_id=run_id,
        suivi_mlflow=etude.get("suivi_mlflow"),
        experience=ETUDES,
        module=_etat_module(),
        lecture="non_lu",
        coherent=None,
        ecarts=[],
        avertissement=None,
        statut_run=None,
        temps_calcul_s=None,
        profils=[],
        mlflow_ui=mlflow_ui(),
    )
    sqlite_profils = _profils_sqlite(etude)

    def table(mlflow_profils: dict | None) -> list[dict]:
        lignes = []
        for code in PROFILS:
            base = sqlite_profils.get(code)
            suivi = (mlflow_profils or {}).get(code)
            if base is None and suivi is None:
                continue
            lignes.append(dict(
                profil=code,
                places_sqlite=base and base["total"], pmr_sqlite=base and base["pmr"],
                places_mlflow=suivi and suivi["total"], pmr_mlflow=suivi and suivi["pmr"],
                concordant=None if base is None or suivi is None else (
                    base["total"] == suivi["total"] and base["pmr"] == suivi["pmr"]),
            ))
        return lignes

    if result["module"] != "disponible":
        result.update(lecture=result["module"], profils=table(None))
        return result
    if not run_id:
        # Aucun run lié : ne jamais le remplacer par le dernier run global.
        result.update(lecture="aucun_run", profils=table(None))
        return result

    lu = lire_metriques(str(run_id))
    if lu is None:
        result.update(lecture="indisponible", profils=table(None),
                      avertissement="Le run lié à cette étude n’a pas pu être lu.")
        return result

    tags = lu.get("tags") or {}
    ecarts: list[str] = []
    manquants: list[str] = []
    for key in IDENTIFIANTS:
        attendu = str(sqlite_ids.get(key) or "").strip()
        recu = str(tags.get(key) or "").strip()
        if not attendu or not recu:
            manquants.append(key)
        elif recu != attendu:
            ecarts.append(key)
    result.update(statut_run=lu.get("status"), ecarts=ecarts, manquants=manquants)
    if ecarts:
        # Ne jamais afficher les métriques d'une autre étude.
        result.update(lecture="incoherent", coherent=False, profils=table(None),
                      avertissement="Les identifiants du run ne correspondent pas à cette étude : "
                                    + ", ".join(ecarts) + ". Métriques masquées.")
        return result
    if manquants:
        # Sans les trois identifiants, la correspondance avec l'étude ne peut pas être confirmée.
        result.update(
            lecture="verification_impossible",
            coherent=False,
            profils=table(None),
            avertissement="Vérification impossible : identifiant(s) absent(s) ("
            + ", ".join(manquants)
            + "). Métriques non confirmées masquées.",
        )
        return result
    metrics = lu.get("metrics") or {}
    result.update(lecture="ok", coherent=True, temps_calcul_s=metrics.get("temps_calcul_s"),
                  profils=table(_profils_mlflow(metrics)))
    return result


def _fiche_locale() -> dict | None:
    """Fiche models/shape_classifier.json si elle existe. Elle ne prouve pas un run enregistré."""
    path = MODEL_DIR / "shape_classifier.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    return dict(version=data.get("version"), sha256_modele=data.get("sha256_modele"))


def _run_modele(client, run) -> dict:
    tags, metrics = run.data.tags, run.data.metrics
    try:
        artefacts = {a.path for a in client.list_artifacts(run.info.run_id)}
    except Exception:
        artefacts = set()
    par_classe = {}
    for classe in CLASSES:
        valeurs = {m: metrics.get(f"{m}_{classe}") for m in ("precision", "rappel", "f1")}
        if any(v is not None for v in valeurs.values()):
            par_classe[classe] = valeurs
    return dict(
        run_id=run.info.run_id,
        statut_run=run.info.status,
        version=tags.get("version"),
        algorithme=tags.get("algorithme"),
        date=tags.get("date"),
        donnees_sha256=tags.get("donnees_sha256"),
        sha256_modele=tags.get("sha256_modele"),
        parametres=dict(run.data.params),
        **{"global": {m: metrics.get(m) for m in ("precision", "rappel", "f1")}},
        par_classe=par_classe,
        artefacts=dict(joblib="shape_classifier.joblib" in artefacts,
                       json="shape_classifier.json" in artefacts),
    )


def resume_suivi() -> dict:
    """Résumé des deux expériences pour l'écran Données et versions."""
    module = _etat_module()
    fiche = _fiche_locale()
    result = dict(
        module=module, mlflow_ui=mlflow_ui(),
        etudes=dict(experience=ETUDES, runs=None),
        modele=dict(experience=MODELE, versions=[], fiche_locale=fiche, fiche_enregistree=None),
    )
    if module != "disponible":
        return result
    try:
        client = _client()
        exp = client.get_experiment_by_name(ETUDES)
        if exp is not None:
            result["etudes"]["runs"] = len(client.search_runs([exp.experiment_id], max_results=1000))
        else:
            result["etudes"]["runs"] = 0
        exp = client.get_experiment_by_name(MODELE)
        if exp is not None:
            runs = client.search_runs([exp.experiment_id], order_by=["attributes.start_time DESC"],
                                      max_results=20)
            versions = [_run_modele(client, run) for run in runs]
            result["modele"]["versions"] = versions
            if fiche:
                result["modele"]["fiche_enregistree"] = any(
                    v["version"] == fiche.get("version")
                    and (not fiche.get("sha256_modele") or v["sha256_modele"] == fiche["sha256_modele"])
                    for v in versions)
        elif fiche:
            result["modele"]["fiche_enregistree"] = False
    except Exception as error:
        result["module"] = "erreur"
        result["erreur"] = type(error).__name__
    return result
