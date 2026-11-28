"""Virtual smartwatch: replays a real recorded night and plays the person's movement through the home.

- Sleep data: one 30-s epoch summary at a time from data/nights/<subject>.json (what a real watch would send).
- Movement: holds the TRUE position (simulation only). It moves by dragging (move_to) or along a scripted path
  (walk_to + tick). The safety logic never sees this position, only what positioning estimates from beacon scans.
"""
from __future__ import annotations

import datetime as dt
import json
import math
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from .beacon_radio import BeaconRadio

NIGHTS_DIR = Path(__file__).resolve().parents[2] / "data" / "nights"
SENSOR_FIELDS = ("hrMean", "hrStd", "motionStd", "motionMeanAbsDiff", "steps")
Point = tuple[float, float]


def load_night(subject_id: str) -> dict[str, Any]:
    return json.loads((NIGHTS_DIR / f"{subject_id}.json").read_text(encoding="utf-8"))


def available_nights() -> list[str]:
    return sorted(p.stem for p in NIGHTS_DIR.glob("*.json"))


class VirtualWatch:
    def __init__(self, night: dict[str, Any], start: Point | dict[str, float], radio: BeaconRadio,
                 walk_speed_mps: float = 0.5) -> None:
        if isinstance(start, dict):           # layouts give {"x": .., "y": ..}
            start = (start["x"], start["y"])
        self.night = night
        self.epochs: list[dict[str, Any]] = night["epochs"]
        self.radio = radio
        self.walk_speed_mps = walk_speed_mps
        self.next_index = 0
        self.pos: Point = (float(start[0]), float(start[1]))
        self._route: list[Point] = []
        h, m = map(int, night.get("startClock", "23:00").split(":")[:2])
        self._clock_base = dt.datetime(2000, 1, 1, h, m)

    # --- the night -------------------------------------------------------------------------
    @property
    def total_epochs(self) -> int:
        return len(self.epochs)

    @property
    def finished(self) -> bool:
        return self.next_index >= len(self.epochs)

    def next_epoch(self) -> dict[str, Any] | None:
        """The next epoch's record (sensor summary + i, t, trueStage), or None when the night is over."""
        if self.finished:
            return None
        epoch = self.epochs[self.next_index]
        self.next_index += 1
        return epoch

    @staticmethod
    def sensor_payload(epoch: dict[str, Any]) -> dict[str, Any]:
        """Protocol `watch.epoch` payload: only what a real watch would know (no lab stage)."""
        return {"epoch": epoch["i"], "t": epoch["t"], **{k: epoch[k] for k in SENSOR_FIELDS}}

    def seek(self, epoch_index: int) -> None:
        self.next_index = max(0, min(int(epoch_index), len(self.epochs)))

    def time_at(self, epoch_index: int) -> float:
        """Night time (seconds since the start) at the beginning of an epoch."""
        if not self.epochs:
            return 0.0
        i = max(0, min(epoch_index, len(self.epochs) - 1))
        return float(self.epochs[i]["t"])

    def clock(self, night_seconds: float) -> str:
        return (self._clock_base + dt.timedelta(seconds=float(night_seconds))).strftime("%H:%M:%S")

    # --- movement ----------------------------------------------------------------------------
    @property
    def walking(self) -> bool:
        return bool(self._route)

    def move_to(self, x: float, y: float) -> None:
        """Drag: jump to a position and cancel any scripted walk."""
        self._route = []
        self.pos = self.move(self.pos, (float(x), float(y))) if hasattr(self, "move") else (float(x), float(y))

    def walk_to(self, path: Sequence[Point], speed_mps: float | None = None) -> None:
        """Walk through the given waypoints, starting from the current position."""
        self._route = [(float(x), float(y)) for x, y in path]
        if speed_mps is not None:
            self.walk_speed_mps = speed_mps

    def tick(self, dt_s: float) -> Point:
        """Advance a scripted walk by dt seconds; returns the true position."""
        remaining = self.walk_speed_mps * dt_s
        while self._route and remaining > 0:
            tx, ty = self._route[0]
            d = math.hypot(tx - self.pos[0], ty - self.pos[1])
            if d <= remaining:
                self.pos, remaining = self.move(self.pos, (tx, ty)) if hasattr(self, "move") else (tx, ty), remaining - d
                self._route.pop(0)
            else:
                f = remaining / d
                target = (self.pos[0] + (tx - self.pos[0]) * f, self.pos[1] + (ty - self.pos[1]) * f)
                self.pos = self.move(self.pos, target) if hasattr(self, "move") else target
                remaining = 0.0
        return self.pos

    def scan(self) -> dict[str, float]:
        """Beacon signal strengths the watch hears right now."""
        return self.radio.scan(self.pos)
