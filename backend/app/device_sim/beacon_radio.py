"""Simulated Bluetooth beacon radio: what the watch would 'hear' from each stick-on beacon at a given position.

Uses the same path-loss model the positioning code assumes (watch_side/positioning.py), plus optional noise.

- Noise off (default): exact model values, so the demo plays out the same way every run.
- Realistic: two kinds of error, like real BLE indoors:
    fast noise   σ = 3 dB, independent per scan (radio jitter)
    slow drift   σ = 4 dB per beacon, changing over ~5 s (body blocking the signal, reflections). Averaging
                 can't remove it, which is why real beacon positioning is only good to ~1–3 m.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

from ..watch_side.positioning import expected_rssi

FAST_NOISE_DB = 3.0
DRIFT_DB = 4.0
DRIFT_TIME_S = 5.0


class BeaconRadio:
    def __init__(self, beacons: Sequence[Mapping[str, Any]], realistic: bool = False, seed: int = 0,
                 scan_interval_s: float = 0.1) -> None:
        self.beacons = list(beacons)
        self.realistic = realistic
        self.scan_interval_s = scan_interval_s
        self._rng = np.random.default_rng(seed)
        self._drift = np.zeros(len(self.beacons))

    def set_realistic(self, realistic: bool) -> None:
        self.realistic = realistic
        if not realistic:
            self._drift[:] = 0.0

    def _step_drift(self) -> None:
        # Ornstein–Uhlenbeck process: wanders around 0 with std DRIFT_DB and correlation time DRIFT_TIME_S.
        a = math.exp(-self.scan_interval_s / DRIFT_TIME_S)
        self._drift = a * self._drift + DRIFT_DB * math.sqrt(1 - a * a) * self._rng.normal(size=len(self.beacons))

    def scan(self, pos: tuple[float, float]) -> dict[str, float]:
        """One scan: {beaconId: RSSI in dBm}, rounded to 0.1 dB like a real radio reports it."""
        if self.realistic:
            self._step_drift()
        out = {}
        for i, b in enumerate(self.beacons):
            value = float(expected_rssi(math.hypot(b["x"] - pos[0], b["y"] - pos[1])))
            if self.realistic:
                value += self._drift[i] + float(self._rng.normal(0.0, FAST_NOISE_DB))
            out[b["id"]] = round(value, 1)
        return out
