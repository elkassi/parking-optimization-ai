"""Reconnaissance facultative de symboles CAD par contours OpenCV.

Les seuils sont des heuristiques de dessin en mètres. Les symboles ambigus
restent à classer. Aucun accès n'est déduit de ces formes.
"""
from dataclasses import replace
import math

import cv2
import numpy as np
from shapely.geometry import Polygon
from shapely.strtree import STRtree

from .models import Feature


from pathlib import Path

DEFAULT_MODEL_PATH = Path(__file__).resolve().parent.parent / "models" / "shape_classifier.joblib"
_EXPECTED_FEATURE_COUNT = 8

def _contour(points):
    # Local coordinates preserve sub-centimetre detail in georeferenced drawings.
    coords = np.asarray(points, dtype=float)
    return (coords - coords[0]).astype(np.float32)


def _stairs(shape, rectangle, width, lines):
    """Require a run of evenly spaced, transverse treads inside the footprint."""
    box = cv2.boxPoints(rectangle)
    edges = np.diff(box, axis=0)
    axis = max(edges, key=np.linalg.norm)
    axis /= np.linalg.norm(axis)
    origin = np.asarray(shape.exterior.coords[0])
    steps = []
    for index, line in lines:
        if not 0.85 * width <= line.length <= width + 0.01 or not shape.covers(line):
            continue
        points = np.asarray(line.coords) - origin
        if abs((points[1] - points[0]) @ axis) <= 0.03:
            steps.append((points.mean(axis=0) @ axis, index))
    if len(steps) < 5:
        return set()
    spacing = np.diff(sorted(position for position, _ in steps))
    if not 0.20 <= np.median(spacing) <= 0.40 or np.ptp(spacing) > 0.05:
        return set()
    return {index for _, index in steps}


def _footprint(shape, nearby):
    points = _contour(shape.exterior.coords)
    rectangle = cv2.minAreaRect(points)
    width, length = sorted(rectangle[1])
    if width < 0.09 or width > 3 or length > 100:
        return None, set()
    area = cv2.contourArea(points)
    perimeter = cv2.arcLength(points, True)
    vertices = cv2.approxPolyDP(points, 0.025 * width, True)
    rectangular = len(vertices) == 4 and area >= 0.97 * width * length
    if rectangular and width <= 0.50 and length >= max(2.0, 8 * width):
        return "mur", set()
    if 0.20 <= width <= length <= 1.201 and length / width <= 1.4:
        if rectangular and length <= 1.00:
            return "poteau", set()
        if len(vertices) >= 8 and 4 * math.pi * area / perimeter ** 2 >= 0.96:
            # Le rectangle minimal d'un cercle polygonisé sous-estime son diamètre.
            diameter = 2 * cv2.minEnclosingCircle(points)[1]
            if diameter <= 1.001:
                return "poteau", set()
            if diameter <= 1.201:
                return "grand_cercle", set()
    if rectangular and width >= 0.80 and 1.5 * width <= length <= 10:
        steps = _stairs(shape, rectangle, width, nearby())
        if steps:
            return "escalier", steps
    return None, set()


def _swing(arc, nearby):
    """Pair a quarter-circle with its radial door leaf, never a bare arc."""
    if len(arc.coords) < 7 or not 1.0 <= arc.length <= 2.5:
        return None
    radius = cv2.arcLength(_contour(arc.coords), False) * 2 / math.pi
    points = np.asarray(arc.coords)
    if abs(np.linalg.norm(points[0] - points[-1]) - radius * math.sqrt(2)) > 0.025:
        return None
    for index, leaf in nearby():
        if abs(leaf.length - radius) > 0.025:
            continue
        for tip, hinge in (leaf.coords, list(reversed(leaf.coords))):
            if min(math.dist(tip, points[0]), math.dist(tip, points[-1])) > 0.025:
                continue
            if np.max(np.abs(np.linalg.norm(points - hinge, axis=1) - radius)) < 0.025:
                # Reserve the entire swept sector for the door.
                sector = Polygon([hinge, *arc.coords])
                if sector.is_valid:
                    return index, sector
    return None

def infer_shapes(
    unknown: list[Feature],
    boundary,
    *,
    use_model: bool = True,
    stats: dict | None = None,
) -> tuple[list[Feature], list[Feature]]:
    """Return tentative obstacles and the unexplained entities, retaining source layers."""
    model_available = load_shape_classifier() is not None
    calls = 0
    retained = 0
    segments = [i for i, item in enumerate(unknown)
                if item.geometry.geom_type == "LineString" and len(item.geometry.coords) == 2]
    tree = STRtree([unknown[i].geometry for i in segments])
    inferred, used = [], set()
    large_circles = []
    columns = {}
    for index, item in enumerate(unknown):
        shape = item.geometry
        if index in used or not boundary.covers(shape) or shape.equals(boundary):
            continue

        def nearby():
            for found in tree.query(shape, predicate="dwithin", distance=0.025):
                other = segments[found]
                if other not in used and unknown[other].layer == item.layer:
                    yield other, unknown[other].geometry

        source = "regle"
        confidence = None
        if shape.geom_type == "Polygon" and not shape.interiors:
            kind, evidence = _footprint(shape, nearby)
            if kind is None and use_model:
                # Repli / assistance par le modèle RandomForest si disponible
                feats = _extract_polygon_features(shape)
                if feats is not None:
                    if model_available:
                        calls += 1
                    ml_label, ml_conf = predict_shape_features(feats)
                    if ml_label in {"mur", "poteau", "porte", "escalier"} and ml_conf is not None and ml_conf >= 0.80:
                        kind, evidence = ml_label, set()
                        source, confidence = "modele", ml_conf
                        retained += 1
            if kind is None:
                continue
            if kind == "grand_cercle":
                large_circles.append((index, item))
                continue
            if kind == "poteau":
                columns.setdefault(item.layer, []).append(shape)
        elif shape.geom_type == "LineString":
            door = _swing(shape, nearby)
            if not door or not boundary.covers(door[1]):
                continue
            leaf, shape = door
            kind, evidence = "porte", {leaf}
        else:
            continue
        inferred.append(replace(item, kind=kind, geometry=shape, inferred=True, source=source, confidence=confidence))
        used.update({index, *evidence})

    for index, item in large_circles:
        peers = columns.get(item.layer, ())
        if len(peers) < 2:
            continue
        circular = next((p for p in peers if 4 * math.pi * p.area / p.length**2 >= 0.96
                         and p.disjoint(item.geometry)), None)
        if circular is not None and any(p.disjoint(circular) and p.disjoint(item.geometry) for p in peers):
            inferred.append(replace(item, kind="poteau", inferred=True, source="regle", confidence=None))
            used.add(index)
    if stats is not None:
        if not model_available:
            status = "absent"
        elif calls > 0:
            status = "utilise"
        else:
            status = "disponible_non_appele"
        stats.update({
            "mode_actif": "modele" if use_model else "regles",
            "modele_disponible": model_available,
            "modele_statut": status,
            "appels_modele": calls,
            "predictions_retenues": retained,
        })
    return inferred, [item for i, item in enumerate(unknown) if i not in used]

def load_shape_classifier(model_path: str | Path | None = None):
    """Charge le classifieur joblib s'il existe et est valide, sinon None (repli règles)."""
    path = Path(model_path) if model_path is not None else DEFAULT_MODEL_PATH
    if not path.is_file():
        return None
    try:
        import joblib

        model = joblib.load(path)
        if not hasattr(model, "predict"):
            return None
        return model
    except Exception:
        return None


def predict_shape_features(
    features: list[float] | tuple[float, ...] | np.ndarray,
    model_path: str | Path | None = None,
) -> tuple[str | None, float | None]:
    """Prédit (classe, confiance) à partir des 8 caractéristiques géométriques.

    Retourne (None, None) si le modèle est absent, corrompu ou si l'entrée est invalide.
    """
    model = load_shape_classifier(model_path)
    if model is None:
        return None, None
    try:
        arr = np.asarray(features, dtype=float)
        if arr.ndim != 1 or arr.shape[0] != _EXPECTED_FEATURE_COUNT or not np.all(np.isfinite(arr)):
            return None, None
        X = arr.reshape(1, -1)
        label = str(model.predict(X)[0])
        confidence = None
        if hasattr(model, "predict_proba"):
            proba = np.asarray(model.predict_proba(X)[0], dtype=float)
            confidence = round(float(np.max(proba)), 4)
        return label, confidence
    except Exception:
        return None, None


def _extract_polygon_features(shape: Polygon, nb_steps: int = 0) -> list[float] | None:
    """Extrait les 8 caractéristiques géométriques attendues par shape_classifier."""
    if shape.geom_type != "Polygon" or shape.interiors:
        return None
    points = _contour(shape.exterior.coords)
    rectangle = cv2.minAreaRect(points)
    width, length = sorted(rectangle[1])
    if width <= 0 or length <= 0:
        return None
    area = float(cv2.contourArea(points))
    perimeter = float(cv2.arcLength(points, True))
    if perimeter <= 0:
        return None
    vertices = cv2.approxPolyDP(points, 0.025 * width, True)
    circularity = 4.0 * math.pi * area / (perimeter ** 2)
    rectangularity = area / (width * length)
    return [
        float(width),
        float(length),
        float(length / width),
        area,
        circularity,
        rectangularity,
        float(len(vertices)),
        float(nb_steps),
    ]
