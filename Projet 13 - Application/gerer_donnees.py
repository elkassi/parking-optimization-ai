"""Génération et import local du jeu de plans de recette suivi par DVC."""

import argparse
from hashlib import md5
import json
from pathlib import Path

import yaml

from parking.dataset import build_dataset, write_dataset
from parking.history import HistoryError, database_path, register_dataset


ROOT = Path(__file__).resolve().parent
EXAMPLES = ROOT / "exemples"
TARGET = ROOT / "donnees" / "garage.json"


def index_dataset(target: Path, examples: Path) -> str:
    """Vérifier la sortie DVC et les sources avant toute modification de la base."""
    pointer = target.with_suffix(".json.dvc")
    metadata = yaml.safe_load(pointer.read_text(encoding="utf-8"))
    outputs = metadata.get("outs") if isinstance(metadata, dict) else None
    if not isinstance(outputs, list) or len(outputs) != 1 or not isinstance(outputs[0], dict):
        raise ValueError("Le fichier DVC doit décrire un seul jeu de plans.")
    output = outputs[0]
    raw = target.read_bytes()
    # DVC identifie ce fichier par son MD5. Les dessins d’origine utilisent SHA-256.
    checksum = md5(raw, usedforsecurity=False).hexdigest()
    if (output.get("path") != target.name or output.get("size") != len(raw)
            or output.get("hash") != "md5" or output.get("md5") != checksum):
        raise ValueError("Le jeu de plans diffère de la version DVC. Vérifiez les données avant l’import.")
    dataset = json.loads(raw)
    if dataset != build_dataset(examples):
        raise ValueError("Les plans sources ne correspondent pas au jeu normalisé.")
    version = f"md5:{checksum}"
    register_dataset(version, dataset["plans"])
    return version


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("generer", "indexer", "preparer"), nargs="?", default="preparer",
                        help="Par défaut, créer le JSON s’il manque, puis contrôler et indexer les plans.")
    action = parser.parse_args().action
    try:
        if action == "generer" or (action == "preparer" and not TARGET.exists()):
            write_dataset(EXAMPLES, TARGET)
            print("Jeu normalisé écrit dans donnees/garage.json.")
        if action != "generer":
            version = index_dataset(TARGET, EXAMPLES)
            print(f"Trois plans indexés dans {database_path()}\nVersion DVC {version}")
        print("Le DWG enseignant est exclu. Son unité déclarée en pouces reste à vérifier.")
    except (OSError, ValueError, yaml.YAMLError, HistoryError) as error:
        parser.exit(1, f"Import impossible. {error}\n")


if __name__ == "__main__":
    main()
