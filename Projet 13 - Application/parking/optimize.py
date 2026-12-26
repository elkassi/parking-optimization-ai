from dataclasses import dataclass, replace
from itertools import combinations
import math
from time import perf_counter

import numpy as np
from ortools.sat.python import cp_model
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import substring, unary_union
from shapely.strtree import STRtree

from .cad import physical_obstacles
from .models import Analysis, Layout, Plan, PlanError, Road, Settings, Space


LENGTH_EPS = 0.001
AREA_EPS = 0.000_001
V2_GRID_STEP = 0.50
DEFAULT_GRID_STEP = 0.25
TITLES = {"A": "A · Capacité", "B": "B · Circulation", "C": "C · Accès PMR", "D": "D · Compromis"}


def _lines(shape):
    if shape.geom_type == "LineString":
        yield shape
    elif hasattr(shape, "geoms"):
        for part in shape.geoms:
            yield from _lines(part)


def _edges(plan: Plan):
    for line in _lines(plan.boundary.boundary):
        coordinates = list(line.coords)
        for start, end in zip(coordinates, coordinates[1:]):
            if start != end:
                yield LineString([start, end])


def _direction(start, end):
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = math.hypot(dx, dy)
    return (dx / length, dy / length)


def _translate(point, direction, distance):
    return (point[0] + direction[0] * distance, point[1] + direction[1] * distance)


@dataclass(frozen=True)
class Portal:
    anchor: tuple[float, float]
    inward: tuple[float, float]
    width: float


def _portal(plan: Plan, geometry: BaseGeometry, snap=True, obstacles: BaseGeometry | None = None) -> Portal:
    point = geometry.centroid
    edge = min(_edges(plan), key=lambda segment: segment.distance(point))
    along = _direction(*edge.coords)
    normal = (-along[1], along[0])
    projected = edge.interpolate(edge.project(point))
    anchor = (projected.x, projected.y)
    if not plan.boundary.covers(Point(_translate(anchor, normal, 0.025))):
        normal = (-normal[0], -normal[1])
    if not snap and projected.distance(point) > 0.5:
        anchor = (point.x, point.y)
        if obstacles is not None and geometry.geom_type == "LineString" and geometry.length > LENGTH_EPS:
            seg_dir = _direction(geometry.coords[0], geometry.coords[-1])
            n1, n2 = (-seg_dir[1], seg_dir[0]), (seg_dir[1], -seg_dir[0])
            normal = max(
                (n1, n2),
                key=lambda n: (
                    plan.boundary.covers(Point(_translate(anchor, n, 0.25))),
                    obstacles.distance(LineString([anchor, _translate(anchor, n, 1.2)])),
                ),
            )
    width = geometry.length if geometry.geom_type == "LineString" else 0
    return Portal(anchor, normal, width)


def _proposed_pedestrians(plan: Plan, width: float) -> list[Portal]:
    edges = sorted(_edges(plan), key=lambda edge: edge.length, reverse=True)
    positions = [
        edge.interpolate(fraction, normalized=True)
        for edge in edges[:4]
        if edge.length >= width * 2
        for fraction in (0.28, 0.72)
    ]
    return [_portal(plan, position) for position in positions]


def _road_axes(plan: Plan, settings: Settings):
    entries = [_portal(plan, feature.geometry) for feature in plan.of_kind("acces_vehicule")][:6]
    entries = [entry for entry in entries if not entry.width or entry.width >= settings.aisle_width - LENGTH_EPS]
    if plan.of_kind("acces_vehicule") and not entries:
        return
    if len(entries) >= 2:
        for first, last in combinations(entries, 2):
            length = math.dist(first.anchor, last.anchor)
            if length < 1:
                continue
            yield LineString([first.anchor, last.anchor]), False
            run = min(settings.aisle_width * 1.25, length / 3)
            start = _translate(first.anchor, first.inward, run)
            end = _translate(last.anchor, last.inward, run)
            if math.dist(start, end) > LENGTH_EPS:
                bend = LineString([first.anchor, start, end, last.anchor])
                if bend.is_simple and not bend.equals(LineString([first.anchor, last.anchor])):
                    yield bend, False
        return
    xmin, ymin, xmax, ymax = plan.boundary.bounds
    extent = max(xmax - xmin, ymax - ymin)
    if entries:
        entry = entries[0]
        ray = LineString([entry.anchor, _translate(entry.anchor, entry.inward, extent * 2)])
        for segment in _lines(ray.intersection(plan.boundary)):
            if segment.distance(Point(entry.anchor)) < LENGTH_EPS and segment.length > settings.aisle_width:
                yield substring(segment, 0, segment.length - settings.aisle_width / 2), False
        return
    for fraction in (0.5, 0.38, 0.62):
        y = ymin + (ymax - ymin) * fraction
        x = xmin + (xmax - xmin) * fraction
        for axis in (LineString([(xmin, y), (xmax, y)]), LineString([(x, ymin), (x, ymax)])):
            for segment in _lines(axis.intersection(plan.boundary)):
                if segment.length > settings.aisle_width * 1.5:
                    yield segment, True


def _roads(plan: Plan, settings: Settings, obstacles: BaseGeometry):
    checked = set()
    limit = plan.boundary.buffer(LENGTH_EPS)
    half = settings.aisle_width / 2
    for axis, inferred in _road_axes(plan, settings):
        signature = axis.normalize().wkb
        if signature in checked:
            continue
        checked.add(signature)
        raw = axis.buffer(half, cap_style="flat", join_style="mitre")
        if not inferred and not limit.covers(raw):
            continue
        if inferred:
            interior = substring(axis, half, axis.length - half)
            if not limit.covers(interior.buffer(half, cap_style="flat")):
                continue
        road = raw.intersection(plan.boundary)
        if road.geom_type != "Polygon" or road.intersection(obstacles).area > AREA_EPS:
            continue
        # Exclude the two external openings when measuring side clearance.
        trim = min(axis.length / 4, half)
        core = substring(axis, trim, axis.length - trim).buffer(half, cap_style="flat", join_style="mitre")
        margin = core.distance(plan.boundary.boundary)
        if not obstacles.is_empty:
            margin = min(margin, core.distance(obstacles))
        bends = max(0, len(axis.simplify(0.01).coords) - 2)
        yield Road(axis, road, inferred, margin, bends)


def _footway(
    start: tuple[float, float],
    direction: tuple[float, float],
    portals: list[Portal],
    width: float,
    boundary: BaseGeometry,
    blocked: BaseGeometry,
    *,
    two_bend: bool = False,
    stall_shape: BaseGeometry | None = None,
) -> tuple[BaseGeometry, float] | None:
    outward = _translate(start, direction, width / 2 + 0.12)
    best = None
    sorted_portals = sorted(portals, key=lambda access: math.dist(start, access.anchor))[:4]
    for portal in sorted_portals:
        # The remaining portals are farther away even in a straight line.
        if best and math.dist(start, portal.anchor) > best[1] + LENGTH_EPS:
            break
        if portal.width and portal.width < width - LENGTH_EPS:
            continue
        end = _translate(portal.anchor, portal.inward, width / 2 + 0.12)
        for turn in (None, (end[0], outward[1]), (outward[0], end[1])):
            if turn is not None and best:
                distance = (math.dist(start, outward) + math.dist(outward, turn)
                            + math.dist(turn, end) + math.dist(end, portal.anchor))
                if distance > best[1] + 4 * LENGTH_EPS:
                    continue
            points = [start, outward, *(tuple([turn]) if turn is not None else ()), end, portal.anchor]
            points = [point for index, point in enumerate(points) if not index or math.dist(point, points[index - 1]) > LENGTH_EPS]
            if len(points) < 2:
                continue
            line = LineString(points)
            if (best and best[1] <= line.length) or not line.is_simple:
                continue
            corridor = line.buffer(width / 2, cap_style="flat", join_style="mitre")
            if stall_shape is not None and corridor.intersection(stall_shape).area > AREA_EPS:
                continue
            if boundary.covers(corridor) and (not blocked.intersects(corridor)
                                              or corridor.intersection(blocked).area <= AREA_EPS):
                best = (corridor, line.length)
    if best is not None or not two_bend:
        return best
    for portal in sorted_portals:
        if portal.width and portal.width < width - LENGTH_EPS:
            continue
        end = _translate(portal.anchor, portal.inward, width / 2 + 0.12)
        mids = []
        for delta in (-2.75, -2.0, -1.25, 1.25, 2.0, 2.75, -3.75, 3.75, -5.0, 5.0):
            ym = end[1] + delta
            mids.append(((outward[0], ym), (end[0], ym)))
            xm = end[0] + delta
            mids.append(((xm, outward[1]), (xm, end[1])))
        for t1, t2 in mids:
            raw_pts = [start, outward, t1, t2, end, portal.anchor]
            points = [pt for idx, pt in enumerate(raw_pts) if not idx or math.dist(pt, raw_pts[idx - 1]) > LENGTH_EPS]
            if len(points) < 2:
                continue
            line = LineString(points)
            if (best and best[1] <= line.length) or not line.is_simple:
                continue
            corridor = line.buffer(width / 2, cap_style="flat", join_style="mitre")
            if stall_shape is not None and corridor.intersection(stall_shape).area > AREA_EPS:
                continue
            if boundary.covers(corridor) and (not blocked.intersects(corridor)
                                              or corridor.intersection(blocked).area <= AREA_EPS):
                best = (corridor, line.length)
    return best


def _candidates(plan: Plan, settings: Settings, road: Road, obstacles: BaseGeometry,
                usable: BaseGeometry, angle_std: int, include_pmr: bool,
                grid_step: float = DEFAULT_GRID_STEP) -> list[Space]:
    obs_for_portal = obstacles if settings.adaptive_access else None
    portals = [_portal(plan, feature.geometry, snap=False, obstacles=obs_for_portal)
               for feature in plan.of_kind("acces_pieton")]
    if settings.min_pmr and not portals:
        portals = _proposed_pedestrians(plan, settings.pedestrian_width)
    cover = usable.buffer(LENGTH_EPS)
    floor = plan.boundary.buffer(LENGTH_EPS)
    road_cover = road.area.buffer(LENGTH_EPS)
    road_blockers = unary_union([road.area, obstacles])
    blocked = unary_union([
        obstacles,
        *[feature.geometry.buffer(max(0.65, settings.clearance)) for feature in plan.of_kind("porte")],
    ])
    for geometry in (cover, floor, road_cover, road_blockers, blocked):
        shapely.prepare(geometry)
    perimeter = plan.boundary.boundary
    check_obstacles = not obstacles.is_empty
    check_blocked = not blocked.is_empty
    # On straight horizontal/vertical aisles the generated stalls start at
    # the edge and extend strictly outwards, so only their edges can touch.
    straight = (not road.aisles and not road.accesses and len(road.axis.coords) == 2
                and (road.axis.bounds[0] == road.axis.bounds[2] or road.axis.bounds[1] == road.axis.bounds[3]))
    if road.aisles:
        from .multi_aisle import frontages, bay_positions
        segments = frontages(road, settings.aisle_width)
    else:
        coords = list(road.axis.coords)
        segments = zip(coords, coords[1:])
    candidates = []
    seen = set()
    for first, last in segments:
        length = math.dist(first, last)
        if length < settings.width:
            continue
        axis = _direction(first, last)
        for side in (-1, 1):
            normal = (-axis[1] * side, axis[0] * side)
            front = _translate(first, normal, settings.aisle_width / 2)

            def position(x, y):
                return _translate(_translate(front, axis, x), normal, y)

            configurations = [(False, angle_std, settings.width)]
            if settings.min_pmr and include_pmr:
                configurations.append((True, 90, settings.pmr_width))
            for accessible, angle, width in configurations:
                radians = math.radians(angle)
                span = width / math.sin(radians) if angle else settings.depth
                # An oblique stall needs both the rotated rectangular footprint and
                # a triangular apron extending its entrance to the aisle.
                offset = settings.depth * math.cos(radians) if 0 < angle < 90 else 0
                depth = settings.depth * math.sin(radians) if angle else width
                extra = width * math.cos(radians) if 0 < angle < 90 else 0
                inset = extra / math.tan(radians) if extra else 0
                if road.aisles:
                    positions = bay_positions(length, span, settings.clearance, accessible, grid_step)
                else:
                    step = max(span / max(1, round(span / grid_step)), length / 240) if extra else max(grid_step, length / 240)
                    positions = [index * step for index in range(max(0, int((length - span) / step) + 1))]
                    if length > span > 0:
                        positions.append(length - span)
                for at in positions:
                    vertices = [
                        position(at, 0), position(at + span, 0),
                        position(at + span + offset, depth), position(at + offset + inset, depth + extra),
                    ]
                    key = (accessible, tuple(sorted((round(x, 4), round(y, 4)) for x, y in vertices)))
                    if key in seen:
                        continue
                    seen.add(key)
                    shape = Polygon(vertices)
                    if not cover.covers(shape):
                        continue
                    if check_blocked and blocked.intersects(shape) and shape.intersection(blocked).area > AREA_EPS:
                        continue
                    if not straight and shape.intersection(road.area).area > AREA_EPS:
                        continue
                    contact = LineString(vertices[:2])
                    if not road_cover.covers(contact):
                        continue
                    clearance = perimeter.distance(shape)
                    if check_obstacles:
                        clearance = min(clearance, obstacles.distance(shape))
                    strip, walkway, walking_distance = None, None, 0
                    if accessible:
                        strip_bounds = [(at + span - settings.transfer_width, at + span)]
                        if settings.adaptive_access:
                            strip_bounds.append((at, at + settings.transfer_width))
                        matched = False
                        for left, right in strip_bounds:
                            cand_strip = Polygon([
                                position(left, 0), position(right, 0), position(right, depth), position(left, depth),
                            ])
                            access = position((left + right) / 2, depth)
                            route = _footway(
                                access, normal, portals, settings.pedestrian_width, floor, road_blockers,
                                two_bend=settings.adaptive_access,
                                stall_shape=shape if settings.adaptive_access else None,
                            )
                            if route is None or route[0].intersection(shape).area > AREA_EPS:
                                continue
                            cand_walk, cand_dist = route
                            if cand_walk.buffer(LENGTH_EPS).intersection(cand_strip.boundary).length < settings.transfer_width * 0.95:
                                continue
                            strip, walkway, walking_distance = cand_strip, cand_walk, cand_dist
                            matched = True
                            break
                        if not matched:
                            continue
                    setback = max(0., min(at, length - at - span))
                    candidates.append(Space(shape, contact, angle, width, settings.depth, clearance, strip, walkway, walking_distance, setback))
    return candidates


def _conflicts(candidates: list[Space]) -> set[tuple[int, int]]:
    shapes = np.asarray([candidate.shape for candidate in candidates], dtype=object)
    tree = STRtree(shapes)
    bounds = shapely.bounds(shapes)
    deficit = (bounds[:, 2] - bounds[:, 0]) * (bounds[:, 3] - bounds[:, 1]) - shapely.area(shapes)

    def overlaps(items, footprints=False):
        first, second = tree.query(items)
        mask = first < second if footprints else first != second
        first, second = first[mask], second[mask]
        # Discard edge-only contacts before computing the actual polygon areas.
        a = (bounds if footprints else shapely.bounds(items))[first]
        b = bounds[second]
        dx = np.minimum(a[:, 2], b[:, 2]) - np.maximum(a[:, 0], b[:, 0])
        dy = np.minimum(a[:, 3], b[:, 3]) - np.maximum(a[:, 1], b[:, 1])
        mask = (dx > 0) & (dy > 0)
        first, second = first[mask], second[mask]
        # Even if all the empty parts of both bounding boxes were in their
        # common area, the rest must overlap. Keep GEOS for borderline cases.
        if footprints:
            lower_bound = dx[mask] * dy[mask] - deficit[first] - deficit[second]
            conflict = lower_bound > AREA_EPS * 2
        else:
            conflict = np.zeros(len(first), dtype=bool)
        test = ~conflict
        areas = shapely.area(shapely.intersection(items[first[test]], shapes[second[test]]))
        conflict[test] = areas > AREA_EPS
        return zip(first[conflict].tolist(), second[conflict].tolist())

    excluded = set(overlaps(shapes, footprints=True))
    paths = np.asarray([candidate.walkway for candidate in candidates], dtype=object)
    excluded.update((min(a, b), max(a, b)) for a, b in overlaps(paths))
    return excluded


def _solve(candidates, conflicts, settings, profile="A", previous=(), minimum=1, capacity=None, area=None):
    """Find a proposal for one road network and one angle. The final scores are evaluated on whole plans."""
    model = cp_model.CpModel()
    selected = [model.new_bool_var(f"p{i}") for i in range(len(candidates))]
    for a, b in sorted(conflicts):
        model.add_at_most_one(selected[a], selected[b])
    total = sum(selected)
    model.add(total >= minimum)
    pmr = sum(flag for flag, item in zip(selected, candidates) if item.accessible)
    if profile == "C":
        model.add(pmr == settings.min_pmr)
    else:
        model.add(pmr >= settings.min_pmr)
    for variant in previous:
        model.add(sum(1 - flag if i in variant else flag for i, flag in enumerate(selected)) >= 2)

    gap = sum(round(min(s.obstacle_distance, 3) * 100) * x for s, x in zip(candidates, selected))
    walk = sum(round(s.walking_distance * 100) * x for s, x in zip(candidates, selected) if s.accessible)
    # A strict lexicographic preference even when the input has many candidates.
    tie_bound = 1 + 301 * len(candidates)
    if profile == "A":
        objective = tie_bound * total + gap - 40 * pmr
    elif profile == "C":
        # The quota is fixed here. Minimizing the sum minimizes the mean.
        objective = (total - (len(candidates) + 1) * walk) * tie_bound + gap
    else:
        half = settings.aisle_width / 2
        setback = model.new_int_var(0, 1000, "recul")
        for space, flag in zip(candidates, selected):
            value = round(1000 * min(space.setback / half, 1))
            if value < 1000:
                model.add(setback <= value).only_enforce_if(flag)
        if profile == "B":
            objective = (setback * (len(candidates) + 1) + total) * tie_bound + gap - 40 * pmr
        else:
            # Approximate 10/(10 + d) locally to propose a compromise, then rescore
            # all the real layouts with the exact expression in _layout.
            footprint = sum(round(100_000 * s.shape.area / area) * x for s, x in zip(candidates, selected))
            objective = (round(400_000 / capacity) * total + 125 * setback + footprint
                         - max(1, round(86 / max(settings.min_pmr, 1))) * walk)
    model.maximize(objective)
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 13
    solver.parameters.max_time_in_seconds = settings.solve_seconds
    status = solver.solve(model)
    if status not in (cp_model.FEASIBLE, cp_model.OPTIMAL):
        return None, solver.status_name(status)
    chosen = frozenset(index for index, flag in enumerate(selected) if solver.value(flag))
    return chosen, solver.status_name(status)


def _ordered(spaces):
    return tuple(sorted(spaces, key=lambda space: (
        not space.accessible, round(space.shape.centroid.y, 2), round(space.shape.centroid.x, 2)
    )))


@dataclass
class _Search:
    road: Road
    candidates: list[Space]
    conflicts: set
    selections: list[tuple[frozenset, str]]


def _layout(search, indices, status, usable, capacity, settings):
    road = search.road
    spaces = _ordered(search.candidates[i] for i in indices)
    return _score_layout(road, spaces, status, usable, capacity, settings)


def _score_layout(road, spaces, status, usable, capacity, settings):
    walkway = unary_union([s.walkway for s in spaces if s.accessible])
    taken = unary_union([s.shape for s in spaces])
    residual = usable.difference(unary_union([taken, walkway, road.area]))
    retreat = min(s.setback for s in spaces)
    circulation = (50 * min(1, retreat / (settings.aisle_width / 2))
                   + 25 * min(1, road.margin) + 25 / (1 + road.bends))
    value = Layout("", "", spaces, road, walkway, status, "", residual, circulation, 0.)
    # The unoccupied area is reported separately. Only stall footprints are rewarded,
    # so a circuitous footpath or a longer drive cannot artificially raise the score.
    score = 40 * value.count / capacity + .25 * circulation + 10 * taken.area / usable.area
    if value.walk is not None:
        score += 25 * 10 / (10 + value.walk)
    else:
        score /= .75
    return replace(value, score=score)


def _assign(pool, settings, notes):
    """Keep different plans. If two objectives coincide, say which was given priority."""
    def key(profile, layout):
        if profile == "A":
            return (layout.count, sum(min(s.obstacle_distance, 3) for s in layout.spaces), -layout.pmr)
        if profile == "B":
            return (layout.circulation, layout.count, layout.score)
        if profile == "C":
            return (-layout.walk, layout.count, layout.score)
        return (layout.score, layout.count, layout.circulation)

    output = []
    profiles = list(TITLES)[:settings.variants]
    if not settings.min_pmr and "C" in profiles:
        profiles.remove("C")
        notes.append("L’objectif C nécessite au moins une place PMR.")
    for profile in profiles:
        if not pool:
            notes.append("Il reste trop peu de solutions distinctes pour représenter tous les objectifs.")
            break
        index = max(range(len(pool)), key=lambda i: key(profile, pool[i]))
        layout = pool.pop(index)
        if output and key(profile, layout)[0] < max(key(profile, item)[0] for item in output) - 0.00001:
            notes.append(f"{TITLES[profile]} retient la meilleure solution distincte restante pour cet objectif.")
        number = list(TITLES).index(profile) + 1
        output.append(replace(layout, id=f"variante-{number:02d}", profile=profile, title=TITLES[profile]))
    return tuple(output)


def analyse(plan: Plan, settings: Settings, *, grid_step: float = DEFAULT_GRID_STEP) -> Analysis:
    if settings.min_pmr and settings.transfer_width >= settings.pmr_width:
        raise PlanError("La bande de transfert doit être moins large que la place PMR.")
    started = perf_counter()
    obstacles = physical_obstacles(plan)
    usable = plan.boundary.buffer(-settings.clearance).difference(obstacles.buffer(settings.clearance))
    notes = list(plan.warnings)
    if settings.min_pmr and not plan.of_kind("acces_pieton"):
        notes.append("Accès piétons proposés à partir de l’emprise. Confirmez leur position sur le plan réel.")
    angles = (90, 60, 45) if settings.angle == "auto" else (settings.angle,)
    trials = {a: dict(angle_deg=a, meilleure_capacite=0, voies_testees=0, statut="Sans solution") for a in angles}
    searches = []
    statuses = []
    access_diagnostics: list[dict] = []
    adaptive_notes: list[str] = []

    def road_options():
        nonlocal access_diagnostics, adaptive_notes
        direct_plan = plan
        if settings.adaptive_access:
            from .adaptive_access import adaptive_roads, inspect_portals
            inspections = inspect_portals(plan, settings, obstacles)
            gates = plan.of_kind("acces_vehicule")
            if gates:
                # Both direct generators infer entrances when given an empty gate list.
                # If all declared gates are blocked or narrow, skip both generators.
                # The direct generators already check the full lane against obstacles.
                # The extra 5 cm per wall used to position a narrow connector must
                # not disqualify an existing aisle of exactly the requested width.
                direct_gates = tuple(
                    gate for gate, entry in zip(gates, inspections)
                    if entry.status == "utilisable" and entry.measured_width >= settings.aisle_width - LENGTH_EPS
                )
                other = tuple(f for f in plan.features if f.kind != "acces_vehicule")
                direct_plan = replace(plan, features=other + direct_gates) if direct_gates else None
                notes.extend(entry.reason for entry in inspections if entry.reason)

        classic = list(_roads(direct_plan, settings, obstacles))[:5] if direct_plan is not None else []
        yield from classic
        if settings.multi_aisle and direct_plan is not None:
            from .multi_aisle import networks
            best = max(t["meilleure_capacite"] for t in trials.values())
            yield from networks(direct_plan, settings, obstacles, best, limit=3)
        if settings.adaptive_access:
            # If a direct solution was retained, only the portal report is needed.
            use_adaptive = not classic or not any(t["meilleure_capacite"] for t in trials.values())
            ad_roads, access_diagnostics, adaptive_notes = adaptive_roads(
                plan, settings, obstacles, limit=6 if use_adaptive else 0, inspections=inspections
            )
            yield from ad_roads

    for road in road_options():
        reserved = []
        for index, angle in enumerate(angles):
            trial = trials[angle]
            trial["voies_testees"] += 1
            candidates = _candidates(plan, settings, road, obstacles, usable, angle, index == 0,
                                     grid_step=grid_step)
            if index == 0:
                reserved = [s for s in candidates if s.accessible]
            else:
                candidates.extend(reserved)
            if not candidates or len(reserved) < settings.min_pmr:
                continue
            conflicts = _conflicts(candidates)
            indices, status = _solve(candidates, conflicts, settings)
            statuses.append(status)
            if indices:
                if road.aisles and len(indices) <= trial["meilleure_capacite"]:
                    continue
                if len(indices) > trial["meilleure_capacite"]:
                    trial.update(meilleure_capacite=len(indices), statut=status)
                searches.append(_Search(road, candidates, conflicts, [(indices, status)]))
            elif not trial["meilleure_capacite"] and status == "UNKNOWN":
                trial.update(statut="Délai atteint")
    capacity = max(row["meilleure_capacite"] for row in trials.values())
    if not capacity:
        gates = plan.of_kind("acces_vehicule")
        widths = [_portal(plan, feature.geometry).width for feature in gates]
        if settings.adaptive_access:
            for msg in adaptive_notes:
                if msg not in notes:
                    notes.append(msg)
            tested_any = any(row["voies_testees"] > 0 for row in trials.values())
            if "UNKNOWN" in statuses:
                notes.append(
                    f"Le délai de résolution ({settings.solve_seconds:g} s par essai) a expiré avant de trouver "
                    "une implantation complète sur les voies candidates (recherche interrompue, non une géométrie invalide)."
                )
            elif tested_any:
                notes.append(
                    "Raccordement véhicule valide trouvé, mais aucune disposition de places ne respecte "
                    f"simultanément les gabarits, les dégagements et le minimum de {settings.min_pmr} place(s) PMR."
                )
            elif not adaptive_notes:
                notes.append("Aucune implantation réalisable parmi les voies et places candidates. Vérifiez les accès, les unités et les dégagements du plan.")
        else:
            if widths and all(0 < w < settings.aisle_width - LENGTH_EPS for w in widths):
                notes.append(f"Accès véhicule le plus large du dessin ({max(widths):.2f} m) "
                             f"inférieur à la largeur de voie demandée ({settings.aisle_width:.2f} m). "
                             "Le modèle exige la pleine largeur dès l’entrée. "
                             "Vérifiez le raccordement de la rampe ou du monte-voitures.")
            reason = ("Le délai a expiré avant de trouver une implantation." if "UNKNOWN" in statuses
                      else "Aucune implantation réalisable parmi les voies et places candidates.")
            notes.append(reason + " Vérifiez les accès, les unités et les dégagements du plan.")
        return Analysis(plan, settings, usable, (), perf_counter() - started, tuple(notes),
                        tuple(trials.values()), tuple(access_diagnostics))

    # Bound the loss in capacity for alternatives and avoid scoring artificially empty sites.
    minimum = max(1, math.ceil(0.90 * capacity))
    pool = []
    unique = set()

    def retain(search, indices, status):
        identity = frozenset((search.candidates[i].accessible, search.candidates[i].shape.normalize().wkb)
                             for i in indices)
        if identity in unique:
            return
        unique.add(identity)
        pool.append(_layout(search, indices, status, usable, capacity, settings))

    for search in searches:
        if len(search.selections[0][0]) < minimum:
            continue
        for profile in list(TITLES)[1:settings.variants]:
            if profile == "C" and not settings.min_pmr:
                continue
            # Let each objective propose its true best first. When it coincides
            # with an existing plan, also search for a distinct runner-up.
            previous = [item[0] for item in search.selections]
            for excluded in ((), previous):
                selection, status = _solve(search.candidates, search.conflicts, settings, profile,
                                           excluded, minimum, capacity, usable.area)
                statuses.append(status)
                if not selection:
                    break
                if selection not in previous:
                    search.selections.append((selection, status))
                    break
        for indices, status in search.selections:
            retain(search, indices, status)

    # Large networks can hit the time limit on B, C or D. Give the best
    # network one bounded retry per missing profile, excluding known choices.
    # Rank the resulting layouts with the same whole-plan metrics as usual.
    target = settings.variants - int(not settings.min_pmr and settings.variants >= 3)
    if len(pool) < target:
        largest = next((item for item in searches if item.road.aisles
                        and len(item.selections[0][0]) == capacity), None)
        if largest is not None:
            previous = [item[0] for item in largest.selections]
            for _ in range(target - len(pool)):
                indices, status = _solve(largest.candidates, largest.conflicts, settings,
                                         previous=previous, minimum=minimum)
                statuses.append(status)
                if not indices:
                    break
                previous.append(indices)
                retain(largest, indices, status)
    layouts = _assign(pool.copy(), settings, notes)
    if settings.multi_aisle:
        from .circulation import refine
        layouts = refine(plan, settings, obstacles, usable, layouts, pool, notes)
    if any(v.road.accesses for v in layouts):
        notes.append(
            "Accès adaptatif retenu. Les dimensions du raccordement et de la zone de manœuvre "
            "figurent dans chaque variante concernée. Étude 2D sans validation des pentes."
        )
    if any(v.road.aisles for v in layouts):
        notes.append("Les allées sont reliées par une voie transversale. Vérifiez les virages et les manœuvres en bout d’allée.")
    if any(variant.road.inferred for variant in layouts):
        notes.append("Accès véhicules et voie proposés à partir du contour. Confirmez-les sur le plan réel.")
    if "UNKNOWN" in statuses or "FEASIBLE" in statuses:
        notes.append("Temps de recherche limité pour certains essais. Les résultats sont les meilleurs trouvés.")
    return Analysis(plan, settings, usable, layouts, perf_counter() - started, tuple(notes),
                    tuple(trials.values()), tuple(access_diagnostics))
