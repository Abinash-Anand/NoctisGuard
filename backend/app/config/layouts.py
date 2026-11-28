"""Loads and validates the home layouts from contracts/layouts.json (the single source of truth — never copied).

Returns plain dicts (the shape in contracts/protocol.md §4), which the safety engine and positioning use directly.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, model_validator

LAYOUTS_FILE = Path(__file__).resolve().parents[3] / "contracts" / "layouts.json"


class _Point(BaseModel):
    x: float
    y: float


class _Rect(BaseModel):
    x: float
    y: float
    w: float
    h: float


class _Room(_Rect):
    name: str


class _Zone(_Rect):
    id: str
    name: str
    kind: Literal["green", "danger"]
    category: Literal["bed", "bathroom", "bathtub", "stairs", "exit", "kitchen", "stove", "balcony", "electronics", "custom"]
    risk: Literal["caution", "danger"] | None = None   # for kind "danger"; omitted = "danger"
    parentId: str | None = None                        # a zone nested inside another (e.g. stove inside kitchen)
    hazard: str | None = None                          # short description for the UI
    guideAt: float | None = None
    wakeAt: float | None = None


class _Beacon(_Point):
    id: str
    zoneId: str | None


class _Layout(BaseModel):
    id: Literal["house", "flat"]
    name: str
    widthM: float
    heightM: float
    bedZoneId: str
    start: _Point
    rooms: list[_Room]
    zones: list[_Zone]
    beacons: list[_Beacon]

    @model_validator(mode="after")
    def _check(self) -> "_Layout":
        zones = {z.id: z for z in self.zones}
        assert len(zones) == len(self.zones), f"{self.id}: duplicate zone ids"
        bed = zones.get(self.bedZoneId)
        assert bed is not None and bed.kind == "green", f"{self.id}: bedZoneId must name a green zone"
        assert bed.x <= self.start.x <= bed.x + bed.w and bed.y <= self.start.y <= bed.y + bed.h, \
            f"{self.id}: start must be inside the bed zone"
        for z in self.zones:
            assert 0 <= z.x and 0 <= z.y and z.x + z.w <= self.widthM and z.y + z.h <= self.heightM, f"{z.id} outside the plan"
            if z.kind == "danger" and z.risk == "caution":
                assert z.guideAt is not None and z.guideAt > 0, f"{z.id}: a caution zone needs guideAt > 0"
            elif z.kind == "danger":
                assert z.guideAt is not None and z.wakeAt is not None and z.guideAt > z.wakeAt > 0, f"{z.id}: needs guideAt > wakeAt > 0"
            else:
                assert z.risk is None, f"{z.id}: green zones have no risk tier"
            if z.parentId is not None:
                parent = zones.get(z.parentId)
                assert parent is not None and parent.id != z.id, f"{z.id}: unknown parent {z.parentId}"
                assert (parent.x - 0.01 <= z.x and z.x + z.w <= parent.x + parent.w + 0.01 and
                        parent.y - 0.01 <= z.y and z.y + z.h <= parent.y + parent.h + 0.01), f"{z.id} must lie inside {parent.id}"
        assert len(self.beacons) >= 3, f"{self.id}: positioning needs at least 3 beacons"
        for b in self.beacons:
            assert 0 <= b.x <= self.widthM and 0 <= b.y <= self.heightM, f"beacon {b.id} outside the plan"
            assert b.zoneId is None or b.zoneId in zones, f"beacon {b.id}: unknown zone {b.zoneId}"
        return self


@lru_cache(maxsize=1)
def load_layouts() -> dict[str, dict[str, Any]]:
    raw = json.loads(LAYOUTS_FILE.read_text(encoding="utf-8"))
    for layout in raw:
        _Layout.model_validate(layout)
    return {layout["id"]: layout for layout in raw}


def get_layout(layout_id: str) -> dict[str, Any]:
    layouts = load_layouts()
    if layout_id not in layouts:
        raise KeyError(f"unknown layout {layout_id!r}; available: {sorted(layouts)}")
    return layouts[layout_id]
