"""Floor-plan geometry in meters. Pure functions; zones are dicts shaped like contracts/layouts.json zones.

Coordinates: origin top-left, x to the right, y down. A zone is a rectangle {x, y, w, h} (top-left corner + size).
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from typing import Any

Point = tuple[float, float]
Zone = Mapping[str, Any]


def distance_to_zone(p: Point, zone: Zone) -> float:
    """Distance from a point to the nearest edge of a zone's rectangle; 0 when the point is inside or on the edge."""
    dx = max(zone["x"] - p[0], 0.0, p[0] - (zone["x"] + zone["w"]))
    dy = max(zone["y"] - p[1], 0.0, p[1] - (zone["y"] + zone["h"]))
    return math.hypot(dx, dy)


def inside(p: Point, zone: Zone) -> bool:
    return distance_to_zone(p, zone) == 0.0


def in_any(p: Point, zones: Iterable[Zone], kind: str) -> bool:
    """True if the point is inside any zone of the given kind ("green" or "danger")."""
    return any(z["kind"] == kind and inside(p, z) for z in zones)


def nearest_danger(p: Point, zones: Iterable[Zone]) -> tuple[Zone, float] | None:
    """The nearest danger zone and the distance to its edge, or None if there are no danger zones."""
    best: tuple[Zone, float] | None = None
    for z in zones:
        if z["kind"] != "danger":
            continue
        d = distance_to_zone(p, z)
        if best is None or d < best[1]:
            best = (z, d)
    return best
