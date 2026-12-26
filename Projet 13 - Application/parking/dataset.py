"""Jeu d’essai du garage synthétique. Toutes les coordonnées sont en mètres."""

from hashlib import sha256
import json
from math import isclose
from pathlib import Path

from shapely import set_precision, to_geojson
from shapely.geometry.base import BaseGeometry

from .cad import load_plan
from .models import PlanError, Settings


GARAGE = (
    ("01_plan_test_m.dxf", "m"),
    ("02_plan_test_cm.dxf", "cm"),
    ("03_plan_test_mm.dxf", "mm"),
)


def _geometry(geometry: BaseGeometry) -> dict:
    # La grille millimétrique élimine les écarts d’arrondi entre les trois unités.
    if geometry.is_empty or not geometry.is_valid:
        raise PlanError("Le garage contient une géométrie vide ou incorrecte.")
    normalized = set_precision(geometry, 0.001).normalize()
    if normalized.is_empty:
        raise PlanError("Une géométrie disparaît à la précision du millimètre.")
    return json.loads(to_geojson(normalized))


def build_dataset(examples: Path) -> dict:
    """Vérifie les trois encodages du même garage sans inclure les autres dessins."""
    plans = []
    for name, expected_unit in GARAGE:
        data = (examples / name).read_bytes()
        plan = load_plan(name, data, Settings())
        xmin, ymin, xmax, ymax = plan.boundary.bounds
        width, height = xmax - xmin, ymax - ymin
        if plan.source_units != expected_unit:
            raise PlanError(f"Unité inattendue pour {name}. Unité attendue en {expected_unit}.")
        if not (isclose(width, 34, abs_tol=0.001) and isclose(height, 22, abs_tol=0.001)):
            raise PlanError(f"L’emprise de {name} doit mesurer 34 × 22 m à 1 mm près.")
        plans.append({
            "fichier": name,
            "sha256": sha256(data).hexdigest(),
            "unite_source": plan.source_units,
            "largeur_m": round(width, 3),
            "hauteur_m": round(height, 3),
            "emprise_m": _geometry(plan.boundary),
            "elements": [
                {"id": item.id, "categorie": item.kind, "geometrie_m": _geometry(item.geometry)}
                for item in sorted(plan.features, key=lambda item: (item.kind, item.id))
                if item.kind != "emprise"
            ],
        })
    return {"schema": 1, "plans": plans}


def write_dataset(examples: Path, target: Path) -> None:
    """Produit des octets UTF-8 identiques sur Windows et Linux pour le suivi DVC."""
    text = json.dumps(build_dataset(examples), ensure_ascii=False, sort_keys=True, allow_nan=False, indent=2)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((text + "\n").encode("utf-8"))
