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
    if 0.20 <= width <= length <= 1.00 and length / width <= 1.4:
        circular = len(vertices) >= 8 and 4 * math.pi * area / perimeter ** 2 >= 0.96
        if rectangular or circular:
            return "poteau", set()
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


def infer_shapes(unknown: list[Feature], boundary) -> tuple[list[Feature], list[Feature]]:
    """Return tentative obstacles and the unexplained entities, retaining source layers."""
    segments = [i for i, item in enumerate(unknown)
                if item.geometry.geom_type == "LineString" and len(item.geometry.coords) == 2]
    tree = STRtree([unknown[i].geometry for i in segments])
    inferred, used = [], set()
    for index, item in enumerate(unknown):
        shape = item.geometry
        if index in used or not boundary.covers(shape) or shape.equals(boundary):
            continue

        def nearby():
            for found in tree.query(shape, predicate="dwithin", distance=0.025):
                other = segments[found]
                if other not in used and unknown[other].layer == item.layer:
                    yield other, unknown[other].geometry

        if shape.geom_type == "Polygon" and not shape.interiors:
            kind, evidence = _footprint(shape, nearby)
            if kind is None:
                continue
        elif shape.geom_type == "LineString":
            door = _swing(shape, nearby)
            if not door or not boundary.covers(door[1]):
                continue
            leaf, shape = door
            kind, evidence = "porte", {leaf}
        else:
            continue
        inferred.append(replace(item, kind=kind, geometry=shape, inferred=True))
        used.update({index, *evidence})
    return inferred, [item for i, item in enumerate(unknown) if i not in used]
