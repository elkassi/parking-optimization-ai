"""Raccordement adaptatif des accès véhicules étroits et réservation des zones de manœuvre.

Hypothèses géométriques (étude 2D sur un seul niveau, sans validation des pentes) :
- Véhicule particulier de référence : largeur 1,90 m, longueur 4,70 m, bras de balayage
  avant (empattement + porte-à-faux avant) 3,70 m.
- Marge latérale minimale de sécurité en raccordement : 0,30 m de chaque côté, soit une
  largeur minimale utilisable de 2,50 m en passage rectiligne à sens unique / alternat.
- Rayon minimal de braquage sur l'axe du raccordement : 5,00 m, avec surlargeur extérieure
  de balayage avant calculée cinématiquement en fonction de l'angle de déviation.
- Zone de manœuvre réservée à la jonction avec l'allée intérieure (longueur cible 5,00 m
  à pleine largeur d'allée ou enveloppe complète de virage) avant tout placement de places.
- Monte-voitures : distingué d'un ascenseur piéton lorsqu'une gaine d'ascenseur de gabarit
  automobile jouxte un seuil véhicule. Sans documentation explicite de la plateforme, de son
  sens de sortie et de son aire d'attente, le moteur refuse de déduire un passage de la seule
  largeur et signale « Étude spécifique requise ».
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Iterable

from shapely import affinity
from shapely.geometry import LineString, MultiLineString, Point, Polygon, box
from shapely.geometry.base import BaseGeometry
from shapely.ops import substring, unary_union

from .cad import surface
from .models import AccessPath, Feature, Plan, Road, Settings

LENGTH_EPS = 0.001
AREA_EPS = 0.000_001

# Hypothèses documentées du gabarit 2D et du braquage
VEHICLE_WIDTH = 1.90
VEHICLE_LENGTH = 4.70
FRONT_SWEEP_ARM = 3.70
CONNECTOR_SIDE_MARGIN = 0.30
MIN_CONNECTOR_WIDTH = round(VEHICLE_WIDTH + 2 * CONNECTOR_SIDE_MARGIN, 2)  # 2.50 m
MIN_TURN_RADIUS = 5.00
TURN_RADII = (6.00, 5.00)
MANOEUVRE_LENGTH = 5.00
MIN_MANOEUVRE_LENGTH = 3.50
CAR_LIFT_MIN_AREA = 5.50
CAR_LIFT_MIN_SPAN = 3.50
CAR_LIFT_ADJACENCY = 0.75


def HYPOTHESES_ACCES() -> dict:
    return {
        "portee": "Étude géométrique 2D sur un niveau, sans validation des pentes ni de la hauteur libre.",
        "gabarit_vehicule_m": {"largeur": VEHICLE_WIDTH, "longueur": VEHICLE_LENGTH, "bras_avant": FRONT_SWEEP_ARM},
        "marge_laterale_raccordement_m": CONNECTOR_SIDE_MARGIN,
        "largeur_minimale_raccordement_m": MIN_CONNECTOR_WIDTH,
        "rayon_braquage_minimal_axe_m": MIN_TURN_RADIUS,
        "longueur_zone_manoeuvre_cible_m": MANOEUVRE_LENGTH,
    }


def _direction(a: tuple[float, float], b: tuple[float, float]) -> tuple[float, float]:
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy)
    return (dx / length, dy / length) if length > 1e-9 else (1.0, 0.0)


def _translate(pt: tuple[float, float], vec: tuple[float, float], dist: float) -> tuple[float, float]:
    return (pt[0] + vec[0] * dist, pt[1] + vec[1] * dist)


def _lines(shape: BaseGeometry) -> Iterable[LineString]:
    if shape.is_empty:
        return
    if shape.geom_type == "LineString":
        yield shape
    elif hasattr(shape, "geoms"):
        for part in shape.geoms:
            yield from _lines(part)


def _boundary_edges(plan: Plan) -> list[LineString]:
    edges = []
    for line in _lines(plan.boundary.boundary):
        coords = list(line.coords)
        for a, b in zip(coords, coords[1:]):
            if math.dist(a, b) > LENGTH_EPS:
                edges.append(LineString([a, b]))
    return edges


@dataclass(frozen=True)
class PortalInspection:
    portal_id: str
    threshold: LineString
    anchor: tuple[float, float]
    inward: tuple[float, float]
    along: tuple[float, float]
    measured_width: float
    usable_spans: tuple[tuple[float, float], ...]
    max_usable_width: float
    lift_kind: str | None  # None | "monte_voitures"
    lift_id: str | None
    status: str  # "utilisable" | "etude_specifique_requise" | "seuil_trop_etroit" | "seuil_obstrue"
    reason: str


def classify_elevators(plan: Plan) -> dict[str, str]:
    """Distingue un éventuel monte-voitures d'un ascenseur piéton."""
    gates = [f.geometry for f in plan.of_kind("acces_vehicule")]
    result: dict[str, str] = {}
    for elev in plan.of_kind("ascenseur"):
        geom = elev.geometry
        b = geom.bounds
        span = max(b[2] - b[0], b[3] - b[1])
        near_gate = any(geom.distance(g) <= CAR_LIFT_ADJACENCY for g in gates)
        if near_gate and (geom.area >= CAR_LIFT_MIN_AREA or span >= CAR_LIFT_MIN_SPAN):
            result[elev.id] = "monte_voitures"
        else:
            result[elev.id] = "ascenseur_pieton"
    return result


def _threshold_line(plan: Plan, feature: Feature, edges: list[LineString]) -> tuple[LineString, tuple[float, float], tuple[float, float], float]:
    geom = feature.geometry
    point = geom.centroid
    edge = min(edges, key=lambda seg: seg.distance(point))
    e_along = _direction(edge.coords[0], edge.coords[-1])
    normal = (-e_along[1], e_along[0])
    proj = edge.interpolate(edge.project(point))
    probe = (proj.x, proj.y)
    if not plan.boundary.covers(Point(_translate(probe, normal, 0.025))):
        normal = (-normal[0], -normal[1])

    if geom.geom_type == "LineString" and geom.length > LENGTH_EPS:
        p0, p1 = geom.coords[0], geom.coords[-1]
        along = _direction(p0, p1)
        n1, n2 = (-along[1], along[0]), (along[1], -along[0])
        mid = ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2)
        if plan.boundary.covers(Point(_translate(mid, n1, 0.05))):
            inward = n1
        elif plan.boundary.covers(Point(_translate(mid, n2, 0.05))):
            inward = n2
        else:
            inward = normal
        return LineString([p0, p1]), inward, along, float(geom.length)

    # Point portal: measure clear edge around projection up to aisle_width
    s = edge.project(point)
    half = min(3.0, edge.length / 2)
    seg = substring(edge, max(0.0, s - half), min(edge.length, s + half))
    p0, p1 = seg.coords[0], seg.coords[-1]
    return LineString([p0, p1]), normal, _direction(p0, p1), float(seg.length)


def _usable_threshold_spans(
    plan: Plan,
    threshold: LineString,
    inward: tuple[float, float],
    obstacles: BaseGeometry,
) -> tuple[tuple[float, float], ...]:
    """Mesure les intervalles réellement libres juste derrière le seuil."""
    total = threshold.length
    if total < LENGTH_EPS:
        return ()
    p0, p1 = threshold.coords[0], threshold.coords[-1]
    shifted = LineString([_translate(p0, inward, 0.08), _translate(p1, inward, 0.08)])
    free_zone = plan.boundary.difference(obstacles.buffer(0.05))
    clear = shifted.intersection(free_zone)
    spans = []
    for seg in _lines(clear):
        a = shifted.project(Point(seg.coords[0]))
        b = shifted.project(Point(seg.coords[-1]))
        lo, hi = min(a, b), max(a, b)
        if hi - lo >= LENGTH_EPS:
            spans.append((round(lo, 4), round(hi, 4)))
    return tuple(sorted(spans))


def inspect_portals(plan: Plan, settings: Settings, obstacles: BaseGeometry) -> list[PortalInspection]:
    edges = _boundary_edges(plan)
    if not edges:
        return []
    elev_types = classify_elevators(plan)
    car_lifts = [f for f in plan.of_kind("ascenseur") if elev_types.get(f.id) == "monte_voitures"]
    inspections: list[PortalInspection] = []

    for feat in plan.of_kind("acces_vehicule")[:6]:
        threshold, inward, along, measured = _threshold_line(plan, feat, edges)
        anchor = (threshold.centroid.x, threshold.centroid.y)
        spans = _usable_threshold_spans(plan, threshold, inward, obstacles)
        max_usable = max((hi - lo for lo, hi in spans), default=0.0)

        near_lift = next((lf for lf in car_lifts if lf.geometry.distance(threshold) <= CAR_LIFT_ADJACENCY), None)
        if near_lift is not None:
            reason = (
                f"Monte-voitures détecté au seuil {feat.id} ({measured:.2f} m, distinct d’un ascenseur piéton) : "
                "dimensions utiles de la plateforme, orientation de sortie et aire de dégagement non documentées "
                "sur le plan 2D. Étude spécifique requise."
            )
            inspections.append(PortalInspection(
                feat.id, threshold, anchor, inward, along, measured, spans, max_usable,
                "monte_voitures", near_lift.id, "etude_specifique_requise", reason,
            ))
            continue

        if measured < MIN_CONNECTOR_WIDTH - LENGTH_EPS:
            reason = (
                f"Seuil véhicule {feat.id} trop étroit ({measured:.2f} m < {MIN_CONNECTOR_WIDTH:.2f} m requis "
                f"pour un véhicule de {VEHICLE_WIDTH:.2f} m avec 2 × {CONNECTOR_SIDE_MARGIN:.2f} m de marge). "
                "Géométrie d’accès invalide."
            )
            inspections.append(PortalInspection(
                feat.id, threshold, anchor, inward, along, measured, spans, max_usable,
                None, None, "seuil_trop_etroit", reason,
            ))
            continue

        if max_usable < MIN_CONNECTOR_WIDTH - LENGTH_EPS:
            reason = (
                f"Seuil véhicule {feat.id} ({measured:.2f} m) obstrué immédiatement à l’entrée "
                f"(ouverture libre {max_usable:.2f} m < {MIN_CONNECTOR_WIDTH:.2f} m)."
            )
            inspections.append(PortalInspection(
                feat.id, threshold, anchor, inward, along, measured, spans, max_usable,
                None, None, "seuil_obstrue", reason,
            ))
            continue

        inspections.append(PortalInspection(
            feat.id, threshold, anchor, inward, along, measured, spans, max_usable,
            None, None, "utilisable", "",
        ))
    return inspections


def _annulus_sector(
    center: tuple[float, float],
    r_inner: float,
    r_outer: float,
    a_start: float,
    delta_signed: float,
    steps: int = 18,
) -> Polygon:
    r_in = max(0.05, r_inner)
    outer_pts = [
        (
            center[0] + r_outer * math.cos(a_start + delta_signed * i / steps),
            center[1] + r_outer * math.sin(a_start + delta_signed * i / steps),
        )
        for i in range(steps + 1)
    ]
    inner_pts = [
        (
            center[0] + r_in * math.cos(a_start + delta_signed * i / steps),
            center[1] + r_in * math.sin(a_start + delta_signed * i / steps),
        )
        for i in range(steps, -1, -1)
    ]
    return Polygon(outer_pts + inner_pts)


def build_swept_connector(
    waypoints: list[tuple[float, float]],
    width: float,
    turn_radius: float = MIN_TURN_RADIUS,
    min_entry_straight: float = 0.25,
) -> tuple[LineString, BaseGeometry, Literal["rectiligne", "virage"], float | None] | None:
    """Construit l'axe arrondi et la surface balayée 2D sur tout le parcours."""
    pts: list[tuple[float, float]] = []
    for p in waypoints:
        if not pts or math.dist(pts[-1], p) > LENGTH_EPS:
            pts.append(p)
    if len(pts) < 2:
        return None

    half = max(width / 2, MIN_CONNECTOR_WIDTH / 2)
    if len(pts) == 2:
        line = LineString(pts)
        if line.length < min_entry_straight:
            return None
        return line, line.buffer(half, cap_style="flat", join_style="mitre"), "rectiligne", None

    seg_Count = len(pts) - 1
    seg_lens = [math.dist(pts[i], pts[i + 1]) for i in range(seg_Count)]
    seg_dirs = [_direction(pts[i], pts[i + 1]) for i in range(seg_Count)]

    tangents = [0.0] * len(pts)
    bends = []
    has_real_turn = False

    for i in range(1, len(pts) - 1):
        u_in = seg_dirs[i - 1]
        u_out = seg_dirs[i]
        dot = max(-1.0, min(1.0, u_in[0] * u_out[0] + u_in[1] * u_out[1]))
        delta = math.acos(dot)
        if delta > math.radians(125.0):
            return None
        if delta <= math.radians(3.0):
            bends.append(None)
            continue
        has_real_turn = True
        t = turn_radius * math.tan(delta / 2)
        tangents[i] = t
        cross = u_in[0] * u_out[1] - u_in[1] * u_out[0]
        bends.append((delta, t, 1.0 if cross >= 0 else -1.0))

    # Vérifier que chaque segment droit dispose de la longueur nécessaire aux arcs
    for k in range(seg_Count):
        needed = tangents[k] + tangents[k + 1]
        if k == 0:
            needed += min_entry_straight
        if seg_lens[k] < needed - LENGTH_EPS:
            return None

    curve_pts = [pts[0]]
    swept_parts: list[BaseGeometry] = []
    cursor = pts[0]

    for i in range(1, len(pts) - 1):
        info = bends[i - 1]
        u_in = seg_dirs[i - 1]
        u_out = seg_dirs[i]
        if info is None:
            seg = LineString([cursor, pts[i]])
            if seg.length > LENGTH_EPS:
                swept_parts.append(seg.buffer(half, cap_style="flat"))
                curve_pts.append(pts[i])
                cursor = pts[i]
            continue
        delta, t, sign = info
        t_in = _translate(pts[i], u_in, -t)
        t_out = _translate(pts[i], u_out, t)
        if math.dist(cursor, t_in) > LENGTH_EPS:
            straight_seg = LineString([cursor, t_in])
            swept_parts.append(straight_seg.buffer(half, cap_style="flat"))
            curve_pts.append(t_in)
        n_in = (-u_in[1] * sign, u_in[0] * sign)
        center = _translate(t_in, n_in, turn_radius)
        a0 = math.atan2(t_in[1] - center[1], t_in[0] - center[0])
        delta_signed = sign * delta
        steps = 16
        for step in range(1, steps + 1):
            ang = a0 + delta_signed * step / steps
            curve_pts.append((center[0] + turn_radius * math.cos(ang), center[1] + turn_radius * math.sin(ang)))

        arm = FRONT_SWEEP_ARM * math.sin(min(delta, math.pi / 2))
        r_outer_veh = math.hypot(turn_radius + VEHICLE_WIDTH / 2, arm)
        extra_outer = max(0.0, r_outer_veh - (turn_radius + VEHICLE_WIDTH / 2))
        h_in = half
        h_out = half + extra_outer
        if turn_radius - h_in < 0.30:
            return None
        sector = _annulus_sector(center, turn_radius - h_in, turn_radius + h_out, a0, delta_signed, steps=steps)
        swept_parts.append(sector)
        # Transition douce d'entrée/sortie de virage
        swept_parts.append(Point(t_in).buffer(half, quad_segs=8))
        swept_parts.append(Point(t_out).buffer(half, quad_segs=8))
        cursor = t_out

    if math.dist(cursor, pts[-1]) > LENGTH_EPS:
        tail = LineString([cursor, pts[-1]])
        swept_parts.append(tail.buffer(half, cap_style="flat"))
        curve_pts.append(pts[-1])

    dedup = [curve_pts[0]]
    for p in curve_pts[1:]:
        if math.dist(dedup[-1], p) > 1e-4:
            dedup.append(p)
    if len(dedup) < 2:
        return None
    line = LineString(dedup)
    if not line.is_simple:
        return None
    swept = surface(unary_union(swept_parts))
    if swept.is_empty or swept.geom_type != "Polygon":
        return None
    mode: Literal["rectiligne", "virage"] = "virage" if has_real_turn else "rectiligne"
    return line, swept, mode, (turn_radius if has_real_turn else None)


def _interior_orientations(plan: Plan, portals: list[PortalInspection]) -> list[float]:
    rect = plan.boundary.minimum_rotated_rectangle
    a, b = list(rect.exterior.coords)[:2]
    theta = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 90
    angles = [0.0, 90.0]
    if min(theta, 90 - theta) > 0.5:
        angles.extend([theta, theta + 90.0])
    for p in portals:
        ang = math.degrees(math.atan2(p.inward[1], p.inward[0])) % 180
        angles.extend([ang, (ang + 90.0) % 180])
    return list(dict.fromkeys(round(v % 180, 4) for v in angles))


def discover_interior_aisles(plan: Plan, settings: Settings, obstacles: BaseGeometry, portals: list[PortalInspection]) -> list[LineString]:
    """Recherche des segments d'allées intérieures à pleine largeur (settings.aisle_width)."""
    width = settings.aisle_width
    half = width / 2
    min_len = max(width, 2 * settings.width + 0.5)
    origin = plan.boundary.centroid
    limit = plan.boundary.buffer(LENGTH_EPS)
    rotate = lambda g, deg: affinity.rotate(g, deg, origin=origin)

    candidates: list[tuple[float, LineString]] = []
    for deg in _interior_orientations(plan, portals):
        bound = rotate(plan.boundary, -deg)
        obs = rotate(obstacles, -deg)
        x0, y0, x1, y1 = bound.bounds
        if y1 - y0 < width + settings.depth - LENGTH_EPS or x1 - x0 < min_len:
            continue
        forbidden = box(x0 - 1, y0 - 1, x1 + 1, y1 + 1).difference(bound)
        if not obs.is_empty:
            forbidden = forbidden.union(obs)

        pad = half + settings.depth + settings.clearance
        ys = set()
        step_y = 0.5
        n_steps = max(1, int(math.ceil((y1 - y0 - width) / step_y)))
        for i in range(n_steps + 1):
            ys.add(round(y0 + half + i * (y1 - y0 - width) / n_steps, 4))
        for extra_y in (y0 + pad, y1 - pad, (y0 + y1) / 2):
            if y0 + half <= extra_y <= y1 - half:
                ys.add(round(extra_y, 4))
        # Milieux entre lignes de poteaux / obstacles
        if not obs.is_empty:
            parts = getattr(obs, "geoms", (obs,))
            cy = sorted({round(p.centroid.y, 3) for p in parts if not p.is_empty})
            for a_y, b_y in zip(cy, cy[1:]):
                if width < b_y - a_y < width + 2 * settings.depth + 2:
                    mid = (a_y + b_y) / 2
                    if y0 + half <= mid <= y1 - half:
                        ys.add(round(mid, 4))

        per_deg: list[tuple[float, LineString]] = []
        for y in sorted(ys):
            strip = box(x0, y - half, x1, y + half)
            blocked = forbidden.intersection(strip)
            spans = []
            for part in getattr(blocked, "geoms", (blocked,)):
                if not part.is_empty:
                    pb = part.bounds
                    spans.append((pb[0], pb[2]))
            cur = x0
            free_runs = []
            for lo, hi in sorted(spans):
                if lo - cur >= min_len:
                    free_runs.append((cur, lo))
                cur = max(cur, hi)
            if x1 - cur >= min_len:
                free_runs.append((cur, x1))

            for lx, rx in free_runs:
                for trim in (0.05, 0.35):
                    lx_in = lx + trim
                    rx_in = rx - trim
                    if rx_in - lx_in < min_len:
                        continue
                    local_line = LineString([(lx_in, y), (rx_in, y)])
                    world_line = rotate(local_line, deg)
                    buf = world_line.buffer(half, cap_style="flat")
                    if not limit.covers(buf) or buf.intersection(obstacles).area > AREA_EPS:
                        continue
                    frontage = 0.0
                    for dy in (-1, 1):
                        probe = LineString([(lx_in, y + dy * (half + settings.depth * 0.85)),
                                            (rx_in, y + dy * (half + settings.depth * 0.85))])
                        frontage += probe.intersection(bound).difference(obs).length
                    if frontage < settings.width:
                        continue
                    per_deg.append(((rx_in - lx_in) + 0.45 * frontage, world_line))
                    break

        chosen_deg: list[tuple[float, LineString]] = []
        for score, ln in sorted(per_deg, key=lambda item: -item[0]):
            if any(ln.hausdorff_distance(other) < width * 0.65 for _, other in chosen_deg):
                continue
            chosen_deg.append((score, ln))
            if len(chosen_deg) >= 8:
                break
        candidates.extend(chosen_deg)

    candidates.sort(key=lambda item: -item[0])
    unique: list[LineString] = []
    for _, ln in candidates:
        if any(ln.hausdorff_distance(other) < 0.75 for other in unique):
            continue
        unique.append(ln)
        if len(unique) >= 18:
            break
    return unique


def _portal_starts(portal: PortalInspection, conn_width: float) -> list[tuple[float, float]]:
    """Positions candidates du raccordement le long de l'ouverture libre du seuil."""
    half = conn_width / 2
    p0 = portal.threshold.coords[0]
    starts: list[tuple[float, float]] = []
    for lo, hi in portal.usable_spans:
        if hi - lo < conn_width - LENGTH_EPS:
            continue
        mid = (lo + hi) / 2
        offsets = [mid]
        if hi - lo - conn_width >= 0.35:
            offsets.extend([lo + half + 0.05, hi - half - 0.05])
        for s in offsets:
            pt = _translate(p0, portal.along, min(max(s, lo + half), hi - half))
            if all(math.dist(pt, prev) > 0.20 for prev in starts):
                starts.append(pt)
    return starts


def _try_connect_single(
    plan: Plan,
    settings: Settings,
    obstacles: BaseGeometry,
    portal: PortalInspection,
    aisle: LineString,
) -> tuple[Road | None, str]:
    """Tente de relier un seuil à une allée intérieure (rectiligne, L ou baïonnette)."""
    w_aisle = settings.aisle_width
    half_aisle = w_aisle / 2
    limit = plan.boundary.buffer(LENGTH_EPS)
    aisle_buf = aisle.buffer(half_aisle, cap_style="flat")

    max_w = min(portal.max_usable_width, w_aisle - 0.05 if portal.measured_width < w_aisle else w_aisle)
    raw_widths = [max_w, 4.20, 3.60, 3.00, MIN_CONNECTOR_WIDTH]
    widths = []
    for w in sorted({round(min(max_w, max(MIN_CONNECTOR_WIDTH, v)), 2) for v in raw_widths}, reverse=True):
        if MIN_CONNECTOR_WIDTH - LENGTH_EPS <= w <= portal.max_usable_width + LENGTH_EPS:
            if not widths or widths[-1] - w >= 0.25:
                widths.append(w)

    saw_turn_attempt = False
    saw_straight_attempt = False

    # Tester les deux orientations de parcours de l'allée (E0->E1 et E1->E0)
    orientations = [aisle, LineString([aisle.coords[-1], aisle.coords[0]])]

    for w_conn in widths:
        for start in _portal_starts(portal, w_conn):
            inward = portal.inward
            lateral = (-inward[1], inward[0])

            # 1) Raccordements en bout d'allée (rectiligne, virage en L, ou baïonnette de contournement)
            for oriented in orientations:
                e0 = oriented.coords[0]
                e1 = oriented.coords[-1]
                total_len = oriented.length
                man_len = min(MANOEUVRE_LENGTH, max(MIN_MANOEUVRE_LENGTH, total_len * 0.28))
                if total_len - man_len < max(settings.width * 2, w_aisle * 0.8):
                    continue
                j_pt = oriented.interpolate(man_len)
                junction = (j_pt.x, j_pt.y)
                parking_aisle = substring(oriented, man_len, total_len)
                u_aisle = _direction(e0, e1)

                dot_align = inward[0] * u_aisle[0] + inward[1] * u_aisle[1]
                # Associer chaque trajectoire à l'abscisse où débutent les places sur l'allée
                waypoint_specs: list[tuple[list[tuple[float, float]], float, float]] = []

                entry_p = _translate(start, inward, 0.80)
                pre_j = _translate(junction, u_aisle, -0.80)
                if dot_align > 0.75:
                    saw_straight_attempt = True
                    waypoint_specs.append(([start, e0], 0.0, man_len))
                    waypoint_specs.append(([start, entry_p, pre_j, junction], 0.0, man_len))
                    # Baïonnette S-curve vers une allée parallèle décalée (ex. poteau bloquant l'axe droit)
                    rel_x = (e0[0] - start[0]) * u_aisle[0] + (e0[1] - start[1]) * u_aisle[1]
                    for d1 in (1.9, 2.6):
                        p1 = _translate(start, inward, d1)
                        for dx_mid in (5.5, 7.5):
                            s_join = max(0.0, d1 + dx_mid - rel_x)
                            s_end = s_join + 2.4
                            s_park = s_end + MIN_MANOEUVRE_LENGTH
                            if total_len - s_park >= max(settings.width * 2, w_aisle * 0.8):
                                j1 = oriented.interpolate(s_join)
                                j2 = oriented.interpolate(s_end)
                                waypoint_specs.append(([start, p1, (j1.x, j1.y), (j2.x, j2.y)], s_join, s_park))

                # B. Virage en L (intersection de la droite issue du seuil et de l'axe de l'allée prolongé)
                saw_turn_attempt = True
                denom = inward[0] * u_aisle[1] - inward[1] * u_aisle[0]
                if abs(denom) > 0.15:
                    dx, dy = e0[0] - start[0], e0[1] - start[1]
                    t_in = (dx * u_aisle[1] - dy * u_aisle[0]) / denom
                    if t_in > 1.2:
                        corner = _translate(start, inward, t_in)
                        waypoint_specs.append(([start, corner, junction], 0.0, man_len))

                # C. Contournement oblique vers une allée non parallèle
                for d_run in (2.2, 3.8, 5.5):
                    p1 = _translate(start, inward, d_run)
                    if abs(denom) > 0.15:
                        proj_s = oriented.project(Point(p1))
                        t_s = min(total_len * 0.45, max(man_len, proj_s + 2.5))
                        if total_len - t_s >= max(settings.width * 2, w_aisle * 0.8):
                            target = oriented.interpolate(t_s)
                            waypoint_specs.append(([start, p1, (target.x, target.y)], max(0.0, t_s - man_len), t_s))

                # Privilégier les raccordements directs qui préservent la plus grande longueur d'allée utile
                waypoint_specs.sort(key=lambda item: item[2])
                for wps, m_start, m_end in waypoint_specs:
                    cur_parking_aisle = substring(oriented, m_end, total_len)
                    radii = (MIN_TURN_RADIUS,) if len(wps) == 2 else TURN_RADII
                    for rad in radii:
                        built = build_swept_connector(wps, w_conn, turn_radius=rad)
                        if built is None:
                            continue
                        path_line, conn_area, mode, used_r = built
                        if not limit.covers(conn_area) or conn_area.intersection(obstacles).area > AREA_EPS:
                            continue
                        man_strip = substring(oriented, m_start, m_end).buffer(half_aisle, cap_style="flat")
                        tail_len = min(1.6, path_line.length * 0.4)
                        tail_flare = substring(path_line, path_line.length - tail_len, path_line.length).buffer(
                            (w_conn + w_aisle) / 4, cap_style="round"
                        )
                        man_raw = surface(unary_union([man_strip, tail_flare])).intersection(plan.boundary)
                        if not limit.covers(man_raw) or man_raw.intersection(obstacles).area > AREA_EPS:
                            continue
                        man_area = surface(man_raw.difference(conn_area))
                        if man_area.area < w_aisle * 1.5:
                            man_area = man_raw

                        parking_buf = cur_parking_aisle.buffer(half_aisle, cap_style="flat")
                        if conn_area.intersection(parking_buf).area > w_conn * 0.75:
                            continue
                        full_road = surface(unary_union([conn_area, man_raw, parking_buf])).intersection(plan.boundary)
                        if full_road.geom_type != "Polygon" or full_road.intersection(obstacles).area > AREA_EPS:
                            continue
                        if full_road.distance(portal.threshold) > 0.15:
                            continue
                        margin = parking_buf.distance(plan.boundary.boundary)
                        if not obstacles.is_empty:
                            margin = min(margin, full_road.distance(obstacles))
                        bends = (1 if mode == "virage" else 0)
                        acc = AccessPath(
                            portal_id=portal.portal_id,
                            threshold=portal.threshold,
                            path=path_line,
                            connector_area=conn_area.intersection(plan.boundary),
                            manoeuvre_area=man_area,
                            portal_width=portal.measured_width,
                            connector_width=w_conn,
                            aisle_width=w_aisle,
                            mode=mode,
                            turn_radius=used_r,
                        )
                        return Road(
                            axis=cur_parking_aisle,
                            area=full_road,
                            inferred=False,
                            margin=margin,
                            bends=bends,
                            aisles=(),
                            connectors=(),
                            accesses=(acc,),
                        ), "ok"

            # 2) Jonction en T sur le flanc d'une allée intérieure perpendiculaire/oblique
            u_aisle = _direction(aisle.coords[0], aisle.coords[-1])
            denom = inward[0] * u_aisle[1] - inward[1] * u_aisle[0]
            if abs(denom) > 0.5:
                saw_turn_attempt = True
                ray = LineString([start, _translate(start, inward, 200.0)])
                hit = ray.intersection(aisle)
                if hit.geom_type == "Point" and not hit.is_empty:
                    s_hit = aisle.project(hit)
                    if half_aisle + 1.0 <= s_hit <= aisle.length - half_aisle - 1.0:
                        t_pt = (hit.x, hit.y)
                        # Tester un raccordement droit en T (avec évasement de braquage) ET un virage arrondi
                        # 2a. Virage arrondi vers l'une des deux directions de l'allée
                        for target_s in (min(aisle.length, s_hit + MIN_TURN_RADIUS + 1.5),
                                         max(0.0, s_hit - MIN_TURN_RADIUS - 1.5)):
                            if abs(target_s - s_hit) < MIN_TURN_RADIUS * 0.8:
                                continue
                            tgt = aisle.interpolate(target_s)
                            for rad in TURN_RADII:
                                built = build_swept_connector([start, t_pt, (tgt.x, tgt.y)], w_conn, turn_radius=rad)
                                if built is None:
                                    continue
                                path_line, conn_area, mode, used_r = built
                                if not limit.covers(conn_area) or conn_area.intersection(obstacles).area > AREA_EPS:
                                    continue
                                mouth = substring(
                                    aisle,
                                    max(0.0, min(s_hit, target_s) - 1.0),
                                    min(aisle.length, max(s_hit, target_s) + 1.0),
                                ).buffer(half_aisle + 0.06, cap_style="flat")
                                man_raw = surface(mouth.intersection(conn_area.buffer(2.2))).intersection(plan.boundary)
                                if man_raw.is_empty or man_raw.intersection(obstacles).area > AREA_EPS:
                                    continue
                                full_road = surface(unary_union([conn_area, man_raw, aisle_buf])).intersection(plan.boundary)
                                if full_road.geom_type != "Polygon" or full_road.intersection(obstacles).area > AREA_EPS:
                                    continue
                                if full_road.distance(portal.threshold) > 0.15:
                                    continue
                                man_area = man_raw
                                margin = aisle_buf.distance(plan.boundary.boundary)
                                if not obstacles.is_empty:
                                    margin = min(margin, full_road.distance(obstacles))
                                acc = AccessPath(
                                    portal_id=portal.portal_id,
                                    threshold=portal.threshold,
                                    path=path_line,
                                    connector_area=conn_area.intersection(plan.boundary),
                                    manoeuvre_area=man_area,
                                    portal_width=portal.measured_width,
                                    connector_width=w_conn,
                                    aisle_width=w_aisle,
                                    mode="virage",
                                    turn_radius=used_r,
                                )
                                return Road(
                                    axis=aisle,
                                    area=full_road,
                                    inferred=False,
                                    margin=margin,
                                    bends=1,
                                    aisles=(),
                                    connectors=(),
                                    accesses=(acc,),
                                ), "ok"

    if saw_turn_attempt and not saw_straight_attempt:
        return None, "virage_sans_degagement"
    return None, "transition_bloquee"


def adaptive_roads(
    plan: Plan,
    settings: Settings,
    obstacles: BaseGeometry,
    limit: int = 6,
) -> tuple[list[Road], list[dict], list[str]]:
    """Génère les voies avec accès adaptatif et retourne diagnostics et observations."""
    inspections = inspect_portals(plan, settings, obstacles)
    diagnostics = [
        {
            "seuil_id": p.portal_id,
            "largeur_seuil_m": round(p.measured_width, 2),
            "largeur_libre_seuil_m": round(p.max_usable_width, 2),
            "largeur_allee_demandee_m": round(settings.aisle_width, 2),
            "type_acces": p.lift_kind or "seuil_ou_rampe",
            "statut": p.status,
            "etude_specifique_requise": p.status == "etude_specifique_requise",
            "message": p.reason,
        }
        for p in inspections
    ]
    notes: list[str] = []
    if not inspections:
        return [], diagnostics, notes

    usable_portals = [p for p in inspections if p.status == "utilisable"]
    for p in inspections:
        if p.reason:
            notes.append(p.reason)

    if not usable_portals:
        return [], diagnostics, notes

    interior_aisles = discover_interior_aisles(plan, settings, obstacles, usable_portals)
    if not interior_aisles:
        msg = (
            f"Aucune allée intérieure libre de {settings.aisle_width:.2f} m ne peut s’inscrire "
            "entre les limites et les obstacles fixes du plan."
        )
        notes.append(msg)
        for d in diagnostics:
            if d["statut"] == "utilisable":
                d["statut"] = "aucune_allee_interieure"
                d["message"] = msg
        return [], diagnostics, notes

    roads: list[Road] = []
    reasons_by_portal: dict[str, set[str]] = {p.portal_id: set() for p in usable_portals}

    for portal in usable_portals:
        for aisle in interior_aisles:
            road, reason = _try_connect_single(plan, settings, obstacles, portal, aisle)
            if road is not None:
                if all(road.axis.hausdorff_distance(r.axis) > 0.6 for r in roads):
                    roads.append(road)
                if len(roads) >= limit:
                    break
            else:
                reasons_by_portal[portal.portal_id].add(reason)
        if len(roads) >= limit:
            break

    # Si multi_aisle est actif, tester aussi un réseau d'allées parallèles desservies par une voie raccordée
    if settings.multi_aisle and roads and len(interior_aisles) >= 3:
        w_aisle = settings.aisle_width
        half_aisle = w_aisle / 2
        pitch = w_aisle + 2 * settings.depth - 0.5
        limit_poly = plan.boundary.buffer(LENGTH_EPS)
        multi_roads: list[Road] = []
        for feeder_road in list(roads)[:3]:
            feeder = feeder_road.axis
            if feeder.geom_type != "LineString":
                continue
            u_f = _direction(feeder.coords[0], feeder.coords[-1])
            perp_lanes: list[tuple[float, LineString]] = []
            for cand in interior_aisles:
                u_c = _direction(cand.coords[0], cand.coords[-1])
                if abs(u_f[0] * u_c[0] + u_f[1] * u_c[1]) > 0.25:
                    continue
                hit = cand.intersection(feeder)
                if hit.geom_type == "Point" and not hit.is_empty:
                    proj = feeder.project(hit)
                    perp_lanes.append((proj, cand))
            perp_lanes.sort(key=lambda item: item[0])
            chosen_lanes: list[LineString] = []
            last_proj = -1e9
            for proj, lane in perp_lanes:
                if proj - last_proj >= pitch:
                    chosen_lanes.append(lane)
                    last_proj = proj
            if len(chosen_lanes) >= 2:
                lanes_buf = unary_union([ln.buffer(half_aisle, cap_style="flat") for ln in chosen_lanes])
                full_area = surface(unary_union([feeder_road.area, lanes_buf])).intersection(plan.boundary)
                if full_area.geom_type == "Polygon" and full_area.intersection(obstacles).area <= AREA_EPS and limit_poly.covers(lanes_buf):
                    margin = full_area.distance(obstacles) if not obstacles.is_empty else 1.0
                    multi_roads.append(Road(
                        axis=MultiLineString([*chosen_lanes, feeder]),
                        area=full_area,
                        inferred=False,
                        margin=margin,
                        bends=feeder_road.bends + len(chosen_lanes),
                        aisles=tuple(chosen_lanes),
                        connectors=(feeder,),
                        accesses=feeder_road.accesses,
                    ))
        roads = (multi_roads + roads)[:limit + 2]

    if not roads:
        for portal in usable_portals:
            causes = reasons_by_portal[portal.portal_id]
            if "virage_sans_degagement" in causes and "transition_bloquee" not in causes:
                msg = (
                    f"Dégagement insuffisant dans le virage de raccordement depuis le seuil {portal.portal_id} "
                    f"({portal.measured_width:.2f} m) : la surface balayée (rayon ≥ {MIN_TURN_RADIUS:.2f} m) "
                    f"intersecte les obstacles ou les limites avant d’atteindre l’allée de {settings.aisle_width:.2f} m."
                )
                code = "virage_sans_degagement"
            else:
                msg = (
                    f"Raccordement bloqué derrière le seuil {portal.portal_id} ({portal.measured_width:.2f} m) : "
                    f"les obstacles ou l’emprise empêchent la transition et la zone de manœuvre vers une allée "
                    f"intérieure de {settings.aisle_width:.2f} m."
                )
                code = "transition_bloquee"
            notes.append(msg)
            for d in diagnostics:
                if d["seuil_id"] == portal.portal_id:
                    d["statut"] = code
                    d["message"] = msg
    else:
        connected_ids = {acc.portal_id for r in roads for acc in r.accesses}
        for d in diagnostics:
            if d["seuil_id"] in connected_ids:
                best_acc = next(acc for r in roads for acc in r.accesses if acc.portal_id == d["seuil_id"])
                d["statut"] = "raccorde"
                d["largeur_raccordement_m"] = round(best_acc.connector_width, 2)
                d["mode_raccordement"] = best_acc.mode
                d["rayon_braquage_m"] = round(best_acc.turn_radius, 2) if best_acc.turn_radius else None
                d["message"] = (
                    f"Seuil {best_acc.portal_id} ({best_acc.portal_width:.2f} m) raccordé en mode "
                    f"{best_acc.mode} (largeur utile {best_acc.connector_width:.2f} m) à une allée "
                    f"intérieure de {best_acc.aisle_width:.2f} m avec zone de manœuvre réservée."
                )

    return roads, diagnostics, notes
