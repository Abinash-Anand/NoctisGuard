"""Estimate where the person is from beacon signal strengths (PLAN.md §6.3). Runs on the watch in production.

Signal model (log-distance path loss, the standard model for BLE beacons):
    rssi(d) = TX_POWER - 10 * PATH_LOSS_N * log10(d)      d in meters, floored at MIN_DISTANCE
In a real deployment TX_POWER and PATH_LOSS_N come from a one-time calibration per home.

Estimate: average each beacon's readings over ~1 s, then grid-search the floor plan (0.1 m steps) for the point whose
expected signal strengths best match the measured ones (least squares, in dB).
"""
from __future__ import annotations

from collections import deque
from collections.abc import Mapping
from typing import Any

import numpy as np

TX_POWER_DBM = -59.0      # signal strength at 1 m
PATH_LOSS_N = 2.2         # indoor path-loss exponent
MIN_DISTANCE_M = 0.1


def expected_rssi(distance_m: np.ndarray | float) -> np.ndarray | float:
    return TX_POWER_DBM - 10.0 * PATH_LOSS_N * np.log10(np.maximum(distance_m, MIN_DISTANCE_M))


class Positioner:
    def __init__(self, layout: Mapping[str, Any], window_scans: int = 10, grid_step_m: float = 0.1) -> None:
        self.beacon_ids = [b["id"] for b in layout["beacons"]]
        bx = np.array([b["x"] for b in layout["beacons"]])
        by = np.array([b["y"] for b in layout["beacons"]])
        xs = np.round(np.arange(0.0, layout["widthM"] + 1e-9, grid_step_m), 3)
        ys = np.round(np.arange(0.0, layout["heightM"] + 1e-9, grid_step_m), 3)
        gx, gy = np.meshgrid(xs, ys)
        self._grid = np.column_stack([gx.ravel(), gy.ravel()])                       # (points, 2)
        d = np.hypot(self._grid[:, :1] - bx[None, :], self._grid[:, 1:] - by[None, :])
        self._expected = expected_rssi(d)                                             # (points, beacons)
        self._recent: dict[str, deque[float]] = {b: deque(maxlen=window_scans) for b in self.beacon_ids}
        self.estimate: tuple[float, float] | None = None

    def reset(self) -> None:
        for q in self._recent.values():
            q.clear()
        self.estimate = None

    def smoothed(self) -> dict[str, float]:
        """Current averaged signal strength per beacon (dBm), as used for the last estimate."""
        return {b: round(float(np.mean(q)), 1) for b, q in self._recent.items() if q}

    def update(self, rssi: Mapping[str, float]) -> tuple[float, float]:
        """Add one scan ({beaconId: dBm}) and return the current position estimate (x, y) in meters."""
        for bid, value in rssi.items():
            if bid in self._recent:
                self._recent[bid].append(float(value))
        heard = [i for i, b in enumerate(self.beacon_ids) if self._recent[b]]
        if not heard:
            raise ValueError("no known beacon in the scan")
        measured = np.array([np.mean(self._recent[self.beacon_ids[i]]) for i in heard])
        err = ((self._expected[:, heard] - measured[None, :]) ** 2).sum(axis=1)
        x, y = self._grid[int(np.argmin(err))]
        self.estimate = (float(x), float(y))
        return self.estimate
