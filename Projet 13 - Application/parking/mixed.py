"""Prototype isolé d'orientations mixtes (deux rangées d'angles différents).

Chaque côté de la voie (rangée ``sud_ou_droite`` et ``nord_ou_gauche``)
peut recevoir un angle standard distinct (ex. 90° + 60°), tout en
maintenant les places PMR à 90°. Les conflits géométriques et de
cheminement piéton sont calculés globalement sur l'ensemble des rangées.
"""
from __future__ import annotations

from time import perf_counter

from shapely.ops import unary_union

from .cad import physical_obstacles
from .models import Plan, Road, Settings, Space
from .optimize import (
    AREA_EPS,
    DEFAULT_GRID_STEP,
    LENGTH_EPS,
    _candidates,
    _conflicts,
    _layout,
    _roads,
    _Search,
    _solve,
)

DEFAULT_MIXED_PAIRS = ((90, 60), (90, 45), (60, 45))


def _row_side(road: Road, space: Space) -> str:
    """Identifie le côté de la voie auquel appartient une place."""
    p0 = road.axis.coords[0]
    p1 = road.axis.coords[-1]
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    cx, cy = space.shape.centroid.x, space.shape.centroid.y
    cross = dx * (cy - p0[1]) - dy * (cx - p0[0])
    return "rangee_gauche" if cross >= 0 else "rangee_droite"


def _mixed_candidates(
    plan: Plan,
    settings: Settings,
    road: Road,
    obstacles,
    usable,
    angle_left: int,
    angle_right: int,
    grid_step: float = DEFAULT_GRID_STEP,
) -> list[Space]:
    """Génère les candidats de chaque côté avec son propre angle standard."""
    left_all = _candidates(
        plan, settings, road, obstacles, usable, angle_left, include_pmr=True, grid_step=grid_step
    )
    right_all = _candidates(
        plan, settings, road, obstacles, usable, angle_right, include_pmr=False, grid_step=grid_step
    )
    combined: list[Space] = []
    seen = set()
    for space in left_all:
        if space.accessible or _row_side(road, space) == "rangee_gauche":
            key = (space.accessible, space.angle, space.shape.normalize().wkb)
            if key not in seen:
                seen.add(key)
                combined.append(space)
    for space in right_all:
        if not space.accessible and _row_side(road, space) == "rangee_droite":
            key = (space.accessible, space.angle, space.shape.normalize().wkb)
            if key not in seen:
                seen.add(key)
                combined.append(space)
    return combined


def verify_layout_constraints(plan: Plan, settings: Settings, road: Road, spaces: tuple[Space, ...]) -> list[str]:
    """Vérifie explicitement les contraintes géométriques, accès et PMR."""
    errors: list[str] = []
    obstacles = physical_obstacles(plan)
    pedestrians = plan.of_kind("acces_pieton")
    pmr_count = sum(s.accessible for s in spaces)
    if pmr_count < settings.min_pmr:
        errors.append(f"Quota PMR non atteint : {pmr_count} < {settings.min_pmr}.")

    for idx, space in enumerate(spaces):
        if not plan.boundary.buffer(LENGTH_EPS).covers(space.shape):
            errors.append(f"Place #{idx} sort de l'emprise du plan.")
        if not obstacles.is_empty and obstacles.distance(space.shape) < settings.clearance - LENGTH_EPS:
            errors.append(f"Place #{idx} ne respecte pas le dégagement minimal ({settings.clearance} m).")
        if space.shape.intersection(road.area).area > AREA_EPS:
            errors.append(f"Place #{idx} empiète sur la voie.")
        if not road.area.buffer(LENGTH_EPS).covers(space.aisle_contact):
            errors.append(f"Place #{idx} sans contact continu avec la voie.")
        for prev_idx in range(idx):
            other = spaces[prev_idx]
            if space.shape.intersection(other.shape).area > AREA_EPS:
                errors.append(f"Collision entre places #{prev_idx} et #{idx}.")
        if space.accessible:
            if space.angle != 90:
                errors.append(f"Place PMR #{idx} à {space.angle}° au lieu de 90°.")
            if space.strip is None or space.walkway is None:
                errors.append(f"Place PMR #{idx} sans bande de transfert ou cheminement.")
            else:
                if pedestrians and space.walkway.distance(pedestrians[0].geometry) > 0.05:
                    if min(space.walkway.distance(p.geometry) for p in pedestrians) > 0.05:
                        errors.append(f"Cheminement PMR #{idx} non relié à un accès piéton.")
                for other_idx, other in enumerate(spaces):
                    if space.walkway.intersection(other.shape).area > AREA_EPS:
                        errors.append(f"Cheminement PMR #{idx} coupe la place #{other_idx}.")
    return errors


def evaluate_mixed_pair(
    plan: Plan,
    settings: Settings,
    angle_left: int,
    angle_right: int,
    *,
    grid_step: float = DEFAULT_GRID_STEP,
    reference_best_capacity: int | None = None,
) -> dict:
    """Évalue une combinaison de deux orientations (gauche / droite)."""
    started = perf_counter()
    obstacles = physical_obstacles(plan)
    usable = plan.boundary.buffer(-settings.clearance).difference(obstacles.buffer(settings.clearance))
    roads = list(_roads(plan, settings, obstacles))[:5]
    best_record = None
    last_status = "Sans solution"

    for road in roads:
        candidates = _mixed_candidates(plan, settings, road, obstacles, usable, angle_left, angle_right, grid_step)
        pmr_candidates = [s for s in candidates if s.accessible]
        if not candidates or len(pmr_candidates) < settings.min_pmr:
            continue
        conflicts = _conflicts(candidates)
        indices, status = _solve(candidates, conflicts, settings)
        last_status = status
        if not indices:
            continue
        cap = len(indices)
        search = _Search(road, candidates, conflicts, [(indices, status)])
        ref_cap = reference_best_capacity or cap
        layout = _layout(search, indices, status, usable, ref_cap, settings)
        errors = verify_layout_constraints(plan, settings, road, layout.spaces)
        row_angles: dict[str, list[int]] = {"rangee_gauche": [], "rangee_droite": []}
        per_space = []
        for idx, sp in enumerate(layout.spaces):
            side = _row_side(road, sp)
            if not sp.accessible:
                row_angles[side].append(sp.angle)
            per_space.append({
                "index": idx,
                "rangee": side,
                "angle_deg": sp.angle,
                "pmr": sp.accessible,
            })
        orientations_par_rangee = {
            side: sorted(set(angles)) for side, angles in row_angles.items()
        }
        record = {
            "paire_angles": [angle_left, angle_right],
            "rangee_gauche_angle_cible": angle_left,
            "rangee_droite_angle_cible": angle_right,
            "valide": not errors,
            "statut": status if not errors else "Invalide",
            "erreurs": errors,
            "capacite": layout.count,
            "pmr": layout.pmr,
            "circulation_sur_100": round(layout.circulation, 2),
            "marche_pmr_m": round(layout.walk, 2) if layout.walk is not None else None,
            "surface_libre_m2": round(layout.residual.area, 2),
            "score_sur_100": round(layout.score, 2),
            "orientations_par_rangee": orientations_par_rangee,
            "orientations_par_place": per_space,
            "limites": [
                "Les places PMR sont maintenues à 90°.",
                "Les trajectoires de braquage entre rangées d'angles différents restent à valider par un professionnel.",
            ],
            "temps_calcul_s": round(perf_counter() - started, 4),
        }
        if best_record is None or (record["valide"], record["capacite"], record["score_sur_100"]) > (
            best_record["valide"], best_record["capacite"], best_record["score_sur_100"]
        ):
            best_record = record

    if best_record is None:
        return {
            "paire_angles": [angle_left, angle_right],
            "rangee_gauche_angle_cible": angle_left,
            "rangee_droite_angle_cible": angle_right,
            "valide": False,
            "statut": "Sans solution" if last_status != "UNKNOWN" else "Délai atteint",
            "erreurs": ["Aucune implantation mixte réalisable pour cette paire d'angles."],
            "capacite": 0,
            "pmr": 0,
            "circulation_sur_100": None,
            "marche_pmr_m": None,
            "surface_libre_m2": None,
            "score_sur_100": None,
            "orientations_par_rangee": {},
            "orientations_par_place": [],
            "limites": ["Les places PMR sont maintenues à 90°."],
            "temps_calcul_s": round(perf_counter() - started, 4),
        }
    return best_record


def study_mixed_orientations(
    plan: Plan,
    settings: Settings,
    pairs: tuple[tuple[int, int], ...] = DEFAULT_MIXED_PAIRS,
    *,
    grid_step: float = DEFAULT_GRID_STEP,
    reference_best_capacity: int | None = None,
) -> list[dict]:
    """Teste chaque paire d'angles dans les deux sens (A/B et B/A)."""
    results = []
    for a, b in pairs:
        if a == b:
            continue
        results.append(
            evaluate_mixed_pair(
                plan, settings, a, b, grid_step=grid_step, reference_best_capacity=reference_best_capacity
            )
        )
        results.append(
            evaluate_mixed_pair(
                plan, settings, b, a, grid_step=grid_step, reference_best_capacity=reference_best_capacity
            )
        )
    return results
