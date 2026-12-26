"""Version de l'application et fiche du modèle, sans dépendance à une interface."""
import json
from pathlib import Path

VERSION = "3.0.0-dev"
MODEL_INFO = Path(__file__).resolve().parents[1] / "models" / "shape_classifier.json"


def read_model_info(path=MODEL_INFO):
    """Retourner la fiche du modèle, None si absente, ValueError si illisible."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError("Fiche du modèle illisible.") from error
    if not isinstance(data, dict):
        raise ValueError("Fiche du modèle illisible.")
    return data
