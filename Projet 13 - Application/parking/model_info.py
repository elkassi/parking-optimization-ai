"""Version de l'application, fiche du modèle et état réel du classifieur, sans dépendance UI."""

from __future__ import annotations

from hashlib import sha256
from importlib.util import find_spec
import json
from pathlib import Path
from typing import Any

VERSION = "3.0.0-dev"
ROOT = Path(__file__).resolve().parents[1]
MODEL_INFO = ROOT / "models" / "shape_classifier.json"
MODEL_BINARY = ROOT / "models" / "shape_classifier.joblib"
MODEL_DOC = ROOT / "docs" / "modele.md"

SYNTHETIC_WARNING = (
    "Les métriques (dont le F1) sont mesurées sur des formes synthétiques séparées : "
    "elles ne valident pas la précision sur des plans de parkings réels."
)
PRESENCE_WARNING = (
    "La présence de la fiche JSON ne prouve ni que le classifieur binaire est chargé, "
    "ni qu’il a été sollicité sur l’étude affichée."
)


def read_model_info(path: str | Path = MODEL_INFO) -> dict[str, Any] | None:
    """Retourne la fiche JSON du modèle, None si absente, ValueError si illisible."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError("Fiche du modèle illisible.") from error
    if not isinstance(data, dict):
        raise ValueError("Fiche du modèle illisible.")
    return data


def read_model_limits(doc_path: str | Path = MODEL_DOC) -> list[str] | None:
    """Extrait les puces de la section « Limites » de docs/modele.md si ce document est présent."""
    target = Path(doc_path)
    if not target.is_file():
        return None
    try:
        lines = target.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        return None
    in_limits = False
    bullets: list[str] = []
    for raw in lines:
        stripped = raw.strip()
        if stripped.startswith("## "):
            heading = stripped[3:].strip().lower()
            if "limite" in heading:
                in_limits = True
                continue
            if in_limits:
                break
        elif in_limits and stripped.startswith(("- ", "* ")):
            item = stripped[2:].strip().replace("**", "")
            if item:
                bullets.append(item)
    return bullets or None


def inspect_classifier_binary(
    fiche: dict[str, Any] | None,
    binary_path: str | Path = MODEL_BINARY,
) -> dict[str, Any]:
    """Vérifie la disponibilité locale du binaire et de scikit-learn sans charger un fichier inconnu."""
    bpath = Path(binary_path)
    binary_exists = bpath.is_file()
    deps_available = bool(find_spec("joblib") and find_spec("sklearn"))
    expected_hash = fiche.get("sha256_modele") if isinstance(fiche, dict) else None
    hash_verified: bool | None = None
    if binary_exists and isinstance(expected_hash, str) and expected_hash.strip():
        try:
            actual_hash = sha256(bpath.read_bytes()).hexdigest()
            hash_verified = actual_hash.lower() == expected_hash.strip().lower()
        except OSError:
            hash_verified = False

    available = bool(binary_exists and deps_available and hash_verified is not False)
    if not binary_exists:
        state = "non_disponible"
        reason = "Binaire models/shape_classifier.joblib absent sur cette branche ou installation."
    elif hash_verified is False:
        state = "empreinte_invalide"
        reason = "L’empreinte SHA-256 du binaire ne correspond pas à sha256_modele de la fiche."
    elif not deps_available:
        state = "dependances_manquantes"
        reason = "Dépendances scikit-learn / joblib absentes de l’environnement Python."
    else:
        state = "disponible"
        reason = "Binaire du classifieur et dépendances présents localement."

    return {
        "disponible": available,
        "etat": state,
        "binaire_present": binary_exists,
        "dependances_presentes": deps_available,
        "empreinte_verifiee": hash_verified,
        "detail": reason,
    }
