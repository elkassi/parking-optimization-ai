"""Search connected parking aisles with one transverse feeder.

Project full-width swept strips, not just centerlines. For each feeder, solve
weighted interval scheduling for parallel rows. A final CP-SAT model selects
the actual spaces (including access routes) across the entire footprint.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from itertools import chain, pairwise
from math import atan2, ceil, degrees, pi

from shapely import affinity
from shapely.geometry import LineString, MultiLineString, Point, box
from shapely.ops import unary_union

from .models import Road
from .optimize import AREA_EPS, LENGTH_EPS, _lines, _portal


@dataclass(frozen=True)
class _Lane:
    level: float
    left: float
    right: float
    weight: float


def _parts(g):
    if g.is_empty:
        return
    if hasattr(g, "geoms"):
        for child in g.geoms:
            yield from _parts(child)
    else:
        yield g


def _runs(blocked, position, half, low, high, vertical=False):
    """Free intervals of a strip, including cuts by holes and isolated columns."""
    a, b = position - half, position + half
    strip = box(a, low, b, high) if vertical else box(low, a, high, b)
    spans = []
    for part in _parts(blocked.intersection(strip)):
        x1, y1, x2, y2 = part.bounds
        spans.append((y1, y2) if vertical else (x1, x2))
    start = low
    for lo, hi in sorted(spans):
        if lo - start > LENGTH_EPS:
            yield start, lo
        start = max(hi, start)
    if high - start > LENGTH_EPS:
        yield start, high


def _schedule(rows, pitch):
    """Maximum total usable frontage, reserving space for both sets of bays."""
    levels = [r.level for r in rows]
    score, picks = [0.0], [()]
    for i, row in enumerate(rows):
        pred = bisect_right(levels, row.level - pitch + LENGTH_EPS, 0, i)
        value = score[pred] + row.weight
        if value > score[-1]:
            score.append(value)
            picks.append(picks[pred] + (row,))
        else:
            score.append(score[-1])
            picks.append(picks[-1])
    return score[-1], picks[-1]


def _positions(low, high, extra=()):
    if high < low:
        return []
    n = min(360, max(1, ceil((high - low) / 0.5)))
    return sorted(
        set(
            [low + i * (high - low) / n for i in range(n + 1)]
            + [v for v in extra if low <= v <= high]
        )
    )


def _proposals(boundary, obstacles, s, entries):
    """Work in a local frame where all feeders are vertical."""
    x0, y0, x1, y1 = boundary.bounds
    width = s.aisle_width
    half = width / 2
    pitch = width + 2 * s.depth
    pad = half + s.depth + s.clearance
    if y1 - y0 < pitch + 2 * pad - LENGTH_EPS or x1 - x0 < width + 2 * s.width:
        return
    # The complement of the footprint includes all holes. Avoid numerically
    # coincident road/obstacle boundaries on conversion back to world space.
    forbidden = box(x0, y0, x1, y1).difference(boundary)
    if not obstacles.is_empty:
        forbidden = forbidden.union(obstacles.buffer(0.025, quad_segs=3))
    if entries:
        xs = sorted({pt.x for pt in entries})
    else:
        xs = _positions(x0 + half, x1 - half, [(x0 + x1) / 2])
    extra = [y0 + pad, y1 - pad, (y0 + y1) / 2]
    for k in range(1, int((y1 - y0) / pitch) + 1):
        extra.extend([y0 + pad + k * pitch, y1 - pad - k * pitch])
    # Include the centre of tight gaps between structural post lines.
    for vertical in (False, True):
        if vertical and entries:
            continue
        j = int(not vertical)
        centres = sorted({round(p.centroid.coords[0][j], 3) for p in _parts(obstacles)})
        mids = [(a + b) / 2 for a, b in pairwise(centres) if width < b - a < pitch]
        if vertical:
            xs = sorted(set(xs + mids[:120]))
        else:
            extra.extend(mids[:120])
    levels = _positions(y0 + pad, y1 - pad, extra)
    runs = []
    for y in levels:
        for left, right in _runs(forbidden, y, half, x0, x1):
            if right - left < width + 2 * s.width:
                continue
            # Rows next to diagonal edges may lose a few bays near their ends.
            # Estimate both frontages before expensive exact shape checks.
            frontage = 0.0
            for dy in (-1, 1):
                line = LineString(
                    [(left, y + dy * (pad - 0.01)), (right, y + dy * (pad - 0.01))]
                )
                frontage += line.intersection(boundary).length
            runs.append(_Lane(y, left, right, frontage - 2 * width))
    if len(runs) < 2:
        return
    for x in xs:
        sections = list(
            _lines(LineString([(x, y0 - 1), (x, y1 + 1)]).intersection(boundary))
        )
        for lo, hi in _runs(forbidden, x, half, y0, y1, vertical=True):
            if hi - lo < pitch + width - LENGTH_EPS:
                continue
            seg = next(
                (
                    part
                    for part in sections
                    if part.bounds[1] <= lo + LENGTH_EPS
                    and part.bounds[3] >= hi - LENGTH_EPS
                ),
                None,
            )
            if seg is None:
                continue
            bottom, top = seg.bounds[1], seg.bounds[3]
            # Only an outer opening can extend beyond the full-width strip.
            # Never move a supplied access onto a different edge.
            start = lo - bottom <= half + LENGTH_EPS
            end = top - hi <= half + LENGTH_EPS
            if entries:
                start = start and any(
                    p.distance(Point(x, bottom)) <= LENGTH_EPS for p in entries
                )
                end = end and any(
                    p.distance(Point(x, top)) <= LENGTH_EPS for p in entries
                )
                if len(entries) > 1 and not (start and end):
                    continue
            if not (start or end):
                continue
            eligible = [
                r
                for r in runs
                if lo + half - LENGTH_EPS <= r.level <= hi - half + LENGTH_EPS
                and r.left <= x - half + LENGTH_EPS
                and r.right >= x + half - LENGTH_EPS
                and r.weight > 0
            ]
            score, rows = _schedule(eligible, pitch)
            if len(rows) < 2:
                continue
            first = bottom if start else rows[0].level - half
            last = top if end else rows[-1].level + half
            # Trim the transverse road after the last junction unless it
            # connects to another accessible exterior opening.
            yield score, rows, x, first, last


def _directions(boundary, entries):
    rect = boundary.minimum_rotated_rectangle
    a, b = list(rect.exterior.coords)[:2]
    theta = degrees(atan2(b[1] - a[1], b[0] - a[0])) % 90
    turns = [0.0, 90.0]
    if min(theta, 90 - theta) > 0.1:
        turns.extend([theta, theta + 90])
    for entry in entries:
        dx, dy = entry.inward
        turns.append(degrees(atan2(dy, dx) - pi / 2) % 180)
    return list(dict.fromkeys(round(x, 7) for x in turns))


def networks(plan, settings, obstacles, capacity, limit=4):
    """Yield a bounded, spatially diverse shortlist of connected networks."""
    width = settings.aisle_width
    h = width / 2
    origin = plan.boundary.centroid
    if plan.boundary.geom_type != "Polygon":
        return
    declared = plan.of_kind("acces_vehicule")
    entries = [_portal(plan, f.geometry) for f in declared]
    entries = [e for e in entries if not e.width or e.width >= width - LENGTH_EPS]
    if declared and not entries:
        return
    proposals = []
    rotate = lambda g, t: affinity.rotate(g, t, origin=origin)
    for angle in _directions(plan.boundary, entries):
        bound = rotate(plan.boundary, -angle)
        obs = rotate(obstacles, -angle)
        gates = [rotate(Point(e.anchor), -angle) for e in entries]
        per_direction = []
        for score, rows, x, low, high in _proposals(bound, obs, settings, gates):
            # An upper bound using both sides, no losses for obstacles or PMR.
            upper = sum(
                int(
                    (r.right - r.left - width + LENGTH_EPS)
                    / min(settings.width, settings.pmr_width)
                )
                * 2
                for r in rows
            )
            if upper <= capacity:
                continue
            per_direction.append((score, angle, rows, x, low, high))
        chosen = []
        for cand in sorted(per_direction, key=lambda v: -v[0]):
            if any(
                abs(other[3] - cand[3]) < width and len(other[2]) == len(cand[2])
                for other in chosen
            ):
                continue
            chosen.append(cand)
            if len(chosen) == limit:
                break
        proposals.extend(chosen)
    # Give the best solution of each orientation a chance before trying offsets.
    ordered = sorted(proposals, key=lambda v: -v[0])
    best = {}
    for item in ordered:
        best.setdefault(item[1], item)
    tried = 0
    for _, angle, rows, x, start, end in chain(
        best.values(), (p for p in ordered if p != best[p[1]])
    ):
        feeder = LineString([(x, start), (x, end)])
        axes = [LineString([(r.left, r.level), (r.right, r.level)]) for r in rows]
        lines = [rotate(g, angle) for g in [*axes, feeder]]
        raw = unary_union([l.buffer(h, cap_style="flat") for l in lines])
        area = raw.intersection(plan.boundary)
        if area.geom_type != "Polygon" or area.intersection(obstacles).area > AREA_EPS:
            continue
        if not plan.boundary.buffer(LENGTH_EPS).covers(MultiLineString(lines)):
            continue
        if (
            not entries
            and area.intersection(plan.boundary.exterior).length < width - LENGTH_EPS
        ):
            continue
        if entries and not plan.boundary.buffer(LENGTH_EPS).covers(raw):
            continue
        # Each parking aisle crosses the feeder with a full-width junction.
        if any(a.distance(lines[-1]) > LENGTH_EPS for a in lines[:-1]):
            continue
        margin = area.distance(obstacles) if not obstacles.is_empty else 1.0
        yield Road(
            MultiLineString(lines),
            area,
            not entries,
            margin,
            len(axes),
            tuple(lines[:-1]),
            (lines[-1],),
        )
        tried += 1
        if tried >= limit:
            break


def frontages(road, width):
    """Split parking runs at the edges of the transverse road."""
    feeder = road.connectors[0]
    for lane in road.aisles:
        crossing = lane.intersection(feeder)
        if crossing.geom_type != "Point" or crossing.is_empty:
            continue
        at = lane.project(crossing)
        for start, end in ((0.0, at - width / 2), (at + width / 2, lane.length)):
            if end - start > LENGTH_EPS:
                yield (
                    tuple(lane.interpolate(start).coords[0]),
                    tuple(lane.interpolate(end).coords[0]),
                )


def bay_positions(length, span, clearance, accessible, grid_step):
    """Pack from both ends. Sample PMR offsets separately to reach pedestrian gates."""
    if length < span:
        return ()
    step = max(grid_step, 1.25) if accessible else span
    gap = length - span
    trimmed = min(clearance, gap / 2)
    return sorted(
        {
            round(x, 7)
            for i in range(int(gap / step) + 1)
            for x in (trimmed + i * step, gap - trimmed - i * step)
            if 0 <= x <= gap
        }
    )
