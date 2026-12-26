"""Diagnostic local du garage, sans exécuter DVC ni initialiser la base."""

from configparser import ConfigParser, Error as ConfigError
from contextlib import closing
from hashlib import md5
import json
from pathlib import Path
import re
import sqlite3

from .dataset import GARAGE
from .history import database_path


TARGET = Path(__file__).resolve().parents[1] / "donnees" / "garage.json"


def read_pointer(target: Path) -> tuple[str, int]:
    """Vérifier les métadonnées avant d’utiliser l’empreinte comme chemin de cache."""
    import yaml

    try:
        metadata = yaml.safe_load(target.with_suffix(".json.dvc").read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise ValueError("Pointeur DVC illisible.") from error
    outputs = metadata.get("outs") if isinstance(metadata, dict) else None
    if not isinstance(outputs, list) or len(outputs) != 1 or not isinstance(outputs[0], dict):
        raise ValueError("Le fichier DVC doit décrire un seul jeu de plans.")
    output = outputs[0]
    digest, size = output.get("md5"), output.get("size")
    if (output.get("path") != target.name or output.get("hash") != "md5"
            or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{32}", digest)
            or type(size) is not int or size <= 0):
        raise ValueError("Métadonnées de version DVC invalides.")
    return digest, size


def _file_state(path: Path, digest: str, size: int) -> str:
    try:
        if path.stat().st_size != size:
            return "modifié"
        actual = md5(path.read_bytes(), usedforsecurity=False).hexdigest()
        return "vérifié" if actual == digest else "modifié"
    except FileNotFoundError:
        return "absent"
    except OSError:
        return "indisponible"


def _cache_state(dvc_dir: Path, digest: str, size: int) -> str:
    # DVC 3 résout les chemins relatifs depuis le répertoire de configuration.
    config = ConfigParser(interpolation=None)
    try:
        config.read([dvc_dir / "config", dvc_dir / "config.local"], encoding="utf-8")
        cache = dvc_dir / Path(config.get("cache", "dir", fallback="cache")).expanduser()
    except (ConfigError, ValueError, RuntimeError):
        return "indisponible"
    return _file_state(cache / "files" / "md5" / digest[:2] / digest[2:], digest, size)


def _index_state(version: str, verified_file: Path | None) -> str:
    path = database_path()
    if not path.is_file():
        return "absent"
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.2)) as db:
            rows = db.execute(
                """SELECT fichier, unite_source, plan_sha256, largeur_m, hauteur_m
                   FROM jeux LEFT JOIN jeu_plans USING (version_dvc)
                   WHERE version_dvc = ? ORDER BY fichier""", (version,),
            ).fetchall()
    except (sqlite3.Error, OSError):
        return "indisponible"
    if not rows:
        return "absent"
    if tuple(row[:2] for row in rows) != GARAGE:
        return "incomplet"
    if verified_file:
        try:
            plans = json.loads(verified_file.read_bytes())["plans"]
            expected = sorted((p["fichier"], p["unite_source"], p["sha256"], p["largeur_m"], p["hauteur_m"])
                              for p in plans)
        except (OSError, ValueError, KeyError, TypeError):
            return "indisponible"
        if rows != expected:
            return "incomplet"
    return "indexé"


def dataset_status(target: Path = TARGET) -> dict:
    """Distinguer les fichiers sur disque de l’index de la version dans SQLite."""
    status = dict(version_dvc=None, pointeur="absent", fichier="non vérifié",
                  cache="non vérifié", indexe=False, index="non vérifié")
    try:
        digest, size = read_pointer(target)
    except FileNotFoundError:
        return status
    except ValueError:
        status["pointeur"] = "invalide"
    except (ImportError, OSError):
        status["pointeur"] = "indisponible"
    else:
        version = f"md5:{digest}"
        file_state = _file_state(target, digest, size)
        index = _index_state(version, target if file_state == "vérifié" else None)
        status.update(version_dvc=version, pointeur="valide", fichier=file_state,
                      cache=_cache_state(target.absolute().parents[2] / ".dvc", digest, size),
                      indexe=index == "indexé", index=index)
    return status
