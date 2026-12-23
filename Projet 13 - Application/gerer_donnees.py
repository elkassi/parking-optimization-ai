"""Génération et import local du jeu de plans de recette suivi par DVC."""

import argparse
from hashlib import md5
import json
from pathlib import Path

from parking.dataset import build_dataset, write_dataset
from parking.dvc_status import TARGET, dataset_status, read_pointer
from parking.history import HistoryError, database_path, register_dataset


ROOT = Path(__file__).resolve().parent
EXAMPLES = ROOT / "exemples"


def index_dataset(target: Path, examples: Path) -> str:
    """Vérifier la sortie DVC et les sources avant toute modification de la base."""
    digest, size = read_pointer(target)
    raw = target.read_bytes()
    # DVC identifie ce fichier par son MD5. Les dessins d’origine utilisent SHA-256.
    checksum = md5(raw, usedforsecurity=False).hexdigest()
    if len(raw) != size or digest != checksum:
        raise ValueError("Le jeu de plans diffère de la version DVC. Vérifiez les données avant l’import.")
    dataset = json.loads(raw)
    if dataset != build_dataset(examples):
        raise ValueError("Les plans sources ne correspondent pas au jeu normalisé.")
    version = f"md5:{checksum}"
    register_dataset(version, dataset["plans"])
    return version


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("generer", "indexer", "preparer", "etat"), nargs="?", default="preparer",
                        help="Par défaut, préparer les plans. « etat » vérifie le jeu et l’index en lecture seule.")
    action = parser.parse_args().action
    if action == "etat":
        print(json.dumps(dataset_status(), ensure_ascii=False, indent=2))
        return
    try:
        if action == "generer" or (action == "preparer" and not TARGET.exists()):
            write_dataset(EXAMPLES, TARGET)
            print("Jeu normalisé écrit dans donnees/garage.json.")
        if action != "generer":
            version = index_dataset(TARGET, EXAMPLES)
            print(f"Trois plans indexés dans {database_path()}\nVersion DVC {version}")
        print("Le DWG enseignant est exclu. Son unité déclarée en pouces reste à vérifier.")
    except (OSError, ValueError, ImportError, HistoryError) as error:
        parser.exit(1, f"Import impossible. {error}\n")


if __name__ == "__main__":
    main()
