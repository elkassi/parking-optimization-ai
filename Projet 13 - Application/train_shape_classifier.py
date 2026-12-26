"""Entraînement du classifieur de formes OpenCV (Issue #3 / MLflow #6).

Génère des données synthétiques reproductibles (graine fixe = 42), entraîne un
RandomForestClassifier sur des caractéristiques géométriques, puis sauvegarde
models/shape_classifier.joblib et models/shape_classifier.json.
"""
from __future__ import annotations

from datetime import datetime
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support
from sklearn.model_selection import train_test_split

CLASSES = ["mur", "poteau", "porte", "escalier", "autre"]
SEED = 42
MODEL_VERSION = "1.0.0"
BASE_DIR = Path(__file__).resolve().parent
MODELS_DIR = BASE_DIR / "models"
MODEL_PATH = MODELS_DIR / "shape_classifier.joblib"
META_PATH = MODELS_DIR / "shape_classifier.json"

# Caractéristiques géométriques (ordre fixe partagé avec parking/vision.py) :
# [width_m, length_m, aspect_ratio, area_m2, circularity, rectangularity, nb_vertices, nb_steps]
FEATURE_NAMES = [
    "width_m",
    "length_m",
    "aspect_ratio",
    "area_m2",
    "circularity",
    "rectangularity",
    "nb_vertices",
    "nb_steps",
]


def _generer_echantillons(n_par_classe: int = 120, seed: int = SEED) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    X_list: list[list[float]] = []
    y_list: list[str] = []

    for _ in range(n_par_classe):
        # 1. Mur : rectangle très allongé (width <= 0.50, length >= 2.0)
        w = float(rng.uniform(0.12, 0.45))
        l = float(rng.uniform(max(2.0, 8.0 * w), 14.0))
        area = w * l * float(rng.uniform(0.97, 1.0))
        perim = 2.0 * (w + l)
        X_list.append([w, l, l / w, area, 4.0 * np.pi * area / perim**2, area / (w * l), 4.0, 0.0])
        y_list.append("mur")

        # 2. Poteau : carré ou rond (0.20..1.00 m, ratio <= 1.4)
        est_rond = bool(rng.random() < 0.5)
        d = float(rng.uniform(0.25, 0.95))
        if est_rond:
            w = d
            l = d * float(rng.uniform(1.0, 1.08))
            area = np.pi * (d / 2.0) ** 2
            perim = np.pi * d
            nb_v = float(rng.integers(10, 24))
        else:
            w = d
            l = d * float(rng.uniform(1.0, 1.35))
            area = w * l * float(rng.uniform(0.97, 1.0))
            perim = 2.0 * (w + l)
            nb_v = 4.0
        X_list.append([w, l, l / w, area, 4.0 * np.pi * area / perim**2, area / (w * l), nb_v, 0.0])
        y_list.append("poteau")

        # 3. Porte : secteur quart de cercle (rayon 0.70..1.40 m)
        r = float(rng.uniform(0.70, 1.40))
        area = 0.25 * np.pi * r**2
        perim = 2.0 * r + 0.5 * np.pi * r
        X_list.append([r, r, float(rng.uniform(1.0, 1.08)), area, 4.0 * np.pi * area / perim**2, area / (r * r), float(rng.integers(8, 18)), 0.0])
        y_list.append("porte")

        # 4. Escalier : rectangle moyen avec >= 5 marches
        w = float(rng.uniform(0.85, 2.20))
        l = float(rng.uniform(max(1.8, 1.5 * w), 8.5))
        area = w * l * float(rng.uniform(0.97, 1.0))
        perim = 2.0 * (w + l)
        steps = float(rng.integers(5, 16))
        X_list.append([w, l, l / w, area, 4.0 * np.pi * area / perim**2, area / (w * l), 4.0, steps])
        y_list.append("escalier")

        # 5. Autre : symbole ambigu, petit bruit ou forme irrégulière
        w = float(rng.uniform(0.15, 2.80))
        l = w * float(rng.uniform(1.0, 4.5))
        rect = float(rng.uniform(0.35, 0.85))
        area = w * l * rect
        perim = 2.0 * (w + l) * float(rng.uniform(1.05, 1.45))
        nb_v = float(rng.integers(5, 12))
        steps = float(rng.integers(0, 3))
        X_list.append([w, l, l / w, area, 4.0 * np.pi * area / perim**2, rect, nb_v, steps])
        y_list.append("autre")

    return np.asarray(X_list, dtype=float), np.asarray(y_list)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def entrainer_et_sauvegarder() -> dict:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    X, y = _generer_echantillons(n_par_classe=120, seed=SEED)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.25, random_state=SEED, stratify=y
    )

    params = {"n_estimators": 100, "random_state": SEED}
    clf = RandomForestClassifier(**params)
    clf.fit(X_train, y_train)

    y_pred = clf.predict(X_test)
    p_glob, r_glob, f1_glob, _ = precision_recall_fscore_support(
        y_test, y_pred, average="macro", zero_division=0
    )
    p_cls, r_cls, f1_cls, _ = precision_recall_fscore_support(
        y_test, y_pred, labels=CLASSES, average=None, zero_division=0
    )

    par_classe = {
        cls: {
            "precision": round(float(p_cls[i]), 4),
            "rappel": round(float(r_cls[i]), 4),
            "f1": round(float(f1_cls[i]), 4),
        }
        for i, cls in enumerate(CLASSES)
    }

    joblib.dump(clf, MODEL_PATH)
    model_sha256 = _sha256_bytes(MODEL_PATH.read_bytes())
    data_sha256 = _sha256_bytes(
        json.dumps({"X": X_train.tolist(), "y": y_train.tolist()}, sort_keys=True).encode("utf-8")
    )

    metadata = {
        "version": MODEL_VERSION,
        "date": datetime.now().isoformat(timespec="seconds"),
        "algorithme": "RandomForestClassifier",
        "parametres": params,
        "classes": CLASSES,
        "donnees": {
            "sha256": data_sha256,
            "nb_entrainement": int(len(X_train)),
            "nb_test": int(len(X_test)),
            "graine": SEED,
        },
        "metriques": {
            "global": {
                "precision": round(float(p_glob), 4),
                "rappel": round(float(r_glob), 4),
                "f1": round(float(f1_glob), 4),
            },
            "par_classe": par_classe,
        },
        "sha256_modele": model_sha256,
    }
    META_PATH.write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")

    cm = confusion_matrix(y_test, y_pred, labels=CLASSES)
    print(f"Modèle sauvegardé : {MODEL_PATH}")
    print(f"Métadonnées       : {META_PATH}")
    print(f"F1 macro          : {metadata['metriques']['global']['f1']}")
    print("Matrice de confusion (lignes=vrai, cols=prédit) :")
    print(CLASSES)
    print(cm)
    return metadata


if __name__ == "__main__":
    entrainer_et_sauvegarder()