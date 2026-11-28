"""Scripted demo scenarios (the front end's demo buttons, and the smoke test).

Each scenario: jump in the replay to a checked moment from data/demo_moments.json, play the last LEAD_EPOCHS epochs
at normal replay speed (so the timeline shows the sleep before getting up), then walk a fixed path at 0.5 m/s.
The paths are the same ones the contract fixtures use.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .sim_loop import Out, Simulation

LEAD_EPOCHS = 10
SETTLE_S = 1.0

PATHS: dict[str, dict[str, list[tuple[float, float]]]] = {
    "house": {
        "to_danger": [(5.0, 2.0), (6.0, 3.0), (6.0, 7.2)],                                    # down the hallway onto the stairs
        "redirect": [(5.0, 2.0), (6.0, 3.0), (6.0, 4.0), (6.0, 3.0), (5.0, 2.0), (1.6, 1.5)],  # turns back inside the guide band
    },
    "flat": {
        "to_danger": [(4.0, 1.8), (5.0, 2.0), (6.6, 0.4)],                                    # into the balcony door
        "redirect": [(4.0, 1.8), (5.5, 1.9), (4.0, 1.8), (1.5, 1.4)],
    },
}
DANGER_NAME = {"house": "the stairs", "flat": "the Balcony Door"}

# name → (which moment to jump to, which path, step text while walking)
SCENARIOS: dict[str, tuple[str, str, str]] = {
    "deep_to_stairs": ("deepEpoch", "to_danger", "Getting up from deep sleep and walking to {danger}"),
    "awake_trip": ("awakeEpoch", "to_danger", "Getting up after being awake and walking to {danger}"),
    "redirect_works": ("deepEpoch", "redirect", "Getting up from deep sleep; the voice turns them around"),
}
JUMP_TEXT = {"deepEpoch": "Jumping to a deep-sleep moment", "awakeEpoch": "Jumping to an awake moment"}


class Scenario:
    def __init__(self, name: str, sim: "Simulation") -> None:
        if name not in SCENARIOS:
            raise ValueError(f"unknown scenario {name!r}; choose from {sorted(SCENARIOS)}")
        self.name = name
        self.moment_key, self.path_key, walk_text = SCENARIOS[name]
        self.moment = sim.moment(self.moment_key)
        self.walk_text = walk_text.format(danger=DANGER_NAME[sim.layout["id"]])
        self.phase = "jump"
        self.step_text = JUMP_TEXT[self.moment_key]
        self._settle_until = 0.0

    def info(self) -> dict[str, Any]:
        return {"name": self.name, "step": self.step_text}

    def step(self, sim: "Simulation") -> list["Out"]:
        out: list[Out] = []
        if self.phase == "jump":
            out += sim.seek(max(0, self.moment - LEAD_EPOCHS + 1))
            sim.playing = True
            self.phase = "play"
        elif self.phase == "play":
            if sim.watch.next_index > self.moment:      # the moment's epoch has been sent: get up now
                sim.watch.walk_to(PATHS[sim.layout["id"]][self.path_key], speed_mps=0.5)
                self.step_text = self.walk_text
                self.phase = "walk"
        elif self.phase == "walk":
            if not sim.watch.walking:
                self._settle_until = sim.walk_t + SETTLE_S
                self.phase = "settle"
        elif self.phase == "settle" and sim.walk_t >= self._settle_until:
            sim.scenario = None
        return out
