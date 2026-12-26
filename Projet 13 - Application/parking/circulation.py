"""Improve manoeuvring space on parallel, perpendicular parking rows."""

from dataclasses import dataclass, replace
from math import dist, floor

from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

from .models import Space
from .multi_aisle import _parts, frontages


@dataclass(frozen=True)
class Run:
    """A clear interval along a single side of a row, in local metres."""

    start: tuple
    axis: tuple
    normal: tuple
    length: float
    lo: float
    hi: float

    def point(self, x, y):
        return (
            self.start[0] + x * self.axis[0] + y * self.normal[0],
            self.start[1] + x * self.axis[1] + y * self.normal[1],
        )

    def rectangle(self, a, b, depth):
        return Polygon(
            [
                self.point(a, 0),
                self.point(b, 0),
                self.point(b, depth),
                self.point(a, depth),
            ]
        )

    def capacity(self, w):
        return floor((self.hi - self.lo + 1e-8) / w)

    def setback(self, count, w):
        # For this many bays, the tightest of the two end constraints
        # and the total frontage determines the largest symmetric setback.
        span = count * w
        return min(
            self.hi - span, self.length - self.lo - span, (self.length - span) / 2
        )

    def place(self, count, settings, perimeter, obstacles):
        w, depth = settings.width, settings.depth
        x = max(self.lo, min(self.hi - count * w, (self.length - count * w) / 2))
        for i in range(count):
            a, b = x + i * w, x + (i + 1) * w
            shape = self.rectangle(a, b, depth)
            clearance = perimeter.distance(shape)
            if not obstacles.is_empty:
                clearance = min(clearance, obstacles.distance(shape))
            yield Space(
                shape,
                LineString([self.point(a, 0), self.point(b, 0)]),
                90,
                w,
                depth,
                clearance,
                setback=max(0, min(a, self.length - b)),
            )


def _runs(road, free, settings):
    """Project unavailable areas across the full depth, including holes."""
    # Remove floating point slivers where a rotated frontage touches the road.
    free = free.buffer(1e-8, join_style="mitre")
    for a, b in frontages(road, settings.aisle_width):
        length = dist(a, b)
        axis = ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
        for side in (1, -1):
            normal = (-side * axis[1], side * axis[0])
            start = tuple(u + v * settings.aisle_width / 2 for u, v in zip(a, normal))
            row = Run(start, axis, normal, length, 0, length)
            mask = row.rectangle(0, length, settings.depth).difference(free)
            spans = []
            for part in _parts(mask):
                if part.geom_type != "Polygon" or part.area < 1e-8:
                    continue
                bounds = [
                    (x - start[0]) * axis[0] + (y - start[1]) * axis[1]
                    for x, y in part.exterior.coords
                ]
                spans.append((max(0, min(bounds)), min(length, max(bounds))))
            cursor = 0.0
            for left, right in sorted(spans) + [(length, length)]:
                if left - cursor >= settings.width - 1e-8:
                    yield replace(row, lo=cursor, hi=left)
                cursor = max(cursor, right)


def _allocate(runs, width, target, capacity, max_setback):
    """The nth bay of a run is possible at any setback up to its threshold.

    Sorting the thresholds gives the max-min allocation. Extra bays that
    do not reduce the limiting clearance are retained, up to the reference.
    """
    events = sorted(
        (
            (min(max_setback, r.setback(n, width)), i)
            for i, r in enumerate(runs)
            for n in range(1, r.capacity(width) + 1)
        ),
        reverse=True,
    )
    if len(events) < target or target <= 0:
        return []
    limit = events[target - 1][0]
    counts = [0] * len(runs)
    for value, i in events[:capacity]:
        if value < limit - 1e-8:
            break
        counts[i] += 1
    return counts


def refine(plan, settings, obstacles, usable, layouts, pool, notes):
    """Keep A, C and D intact. Repack only standard 90° bays in B."""
    from .optimize import LENGTH_EPS, _conflicts, _ordered, _score_layout

    if len(layouts) < 2 or not layouts[0].road.aisles:
        return layouts
    a, b = layouts[:2]
    minimum = (a.count * settings.circulation_retention + 99) // 100
    fixed = {
        frozenset(p.shape.normalize().wkb for p in l.spaces)
        for l in layouts
        if l is not b
    }

    def rank(l):
        return (l.circulation, l.count, l.score)

    # Keep the best eligible original, including angled configurations.
    contenders = [
        l
        for l in pool
        if l.count >= minimum
        and frozenset(p.shape.normalize().wkb for p in l.spaces) not in fixed
    ]
    best = max(contenders, key=rank, default=None)
    seen = set()
    doors = [
        f.geometry.buffer(max(0.65, settings.clearance)) for f in plan.of_kind("porte")
    ]
    # Repacking often touches rounded corners exactly. Use fine arcs and
    # check the true distance below, within the same 1 mm CAD tolerance.
    inset = max(0.0, settings.clearance - 0.9 * LENGTH_EPS)
    cover = plan.boundary.buffer(-inset, quad_segs=128).difference(
        obstacles.buffer(settings.clearance, quad_segs=128)
    )
    for source in sorted(pool, key=lambda l: -l.count):
        road = source.road
        if not road.aisles or any(
            not p.accessible and p.angle != 90 for p in source.spaces
        ):
            continue
        reserved = [p for p in source.spaces if p.accessible]
        key = (road.axis.wkb, tuple(p.shape.wkb for p in reserved), source.walkway.wkb)
        if key in seen:
            continue
        seen.add(key)
        cap = min([settings.aisle_width / 2] + [s.setback for s in reserved])
        blocked = unary_union(
            [road.area, source.walkway, *doors, *(p.shape for p in reserved)]
        )
        free = cover.difference(blocked)
        runs = list(_runs(road, free, settings))
        counts = _allocate(
            runs, settings.width, minimum - len(reserved), a.count - len(reserved), cap
        )
        if not counts:
            continue
        spaces = reserved + [
            p
            for run, n in zip(runs, counts)
            for p in run.place(n, settings, plan.boundary.boundary, obstacles)
        ]
        if (
            len(spaces) < minimum
            or frozenset(p.shape.normalize().wkb for p in spaces) in fixed
        ):
            continue
        if any(
            p.shape.difference(free).area > 1e-6 for p in spaces if not p.accessible
        ):
            continue
        if any(s.obstacle_distance < settings.clearance - LENGTH_EPS for s in spaces):
            continue
        if _conflicts(spaces):
            continue
        if any(
            not any(
                abs(p.aisle_contact.distance(line) - settings.aisle_width / 2) < 0.001
                for p in spaces
            )
            for line in road.aisles
        ):
            continue
        candidate = _score_layout(
            road, _ordered(spaces), "FEASIBLE", usable, a.count, settings
        )
        if best is None or rank(candidate) > rank(best):
            best = candidate
    if best is None:
        notes.append(
            f"Pas de gain de circulation distinct avec {minimum} places ou plus. "
            f"La variante B initiale conserve {b.count} places."
        )
        return layouts
    result = replace(best, profile=b.profile, title=b.title, id=b.id)
    if result.circulation <= a.circulation:
        notes.append("Aucun gain de circulation par rapport à A au seuil demandé.")
    return (a, result, *layouts[2:])
