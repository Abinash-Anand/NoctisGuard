"""The simulation: virtual watch → beacon radio → positioning → sleep gate → safety engine → messages.

`Simulation` is synchronous and deterministic: every `advance()` moves time forward one tick (0.1 s) and returns the
messages that tick produced. main.py runs it 10 times a second and sends the messages to every browser.

Two clocks:
  walk_t   seconds of "real" time; always +0.1 per tick (debounce, voice repeats, walking)
  night_t  the replay clock (seconds since the night started, shown as 23:00 + night_t). It runs at the replay speed
           (60× by default) while the person lies in bed, and at 1× while they're moving or out of bed, so walking
           and the clock match (contracts/protocol.md, `state.replay.speed`).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .cloud_side.notifier import CaregiverNotifier
from .config.layouts import get_layout
from .device_sim.beacon_radio import BeaconRadio
from .device_sim.virtual_watch import VirtualWatch, available_nights, load_night
from .scenarios import Scenario
from .watch_side.collision import move_person
from copy import deepcopy
from .watch_side.geometry import in_any, inside
from .watch_side.safety_engine import display_zone
from .watch_side.positioning import Positioner
from .watch_side.safety_engine import Effect, SafetyEngine
from .watch_side.sleep_gate import GateUpdate, SleepGate
from .watch_side.sleep_model import SleepModel

TICK_S = 0.1
DEFAULT_REPLAY_SPEED = 60.0
MOMENTS_FILE = Path(__file__).resolve().parents[1] / "data" / "demo_moments.json"

GATE_SUMMARIES = {
    "auto_armed": "Sleep Mode armed automatically (steady sleep detected)",
    "auto_disarmed": "Sleep Mode disarmed (awake in bed for 10 min)",
    "manual_on": "Sleep Mode switched on manually",
    "sleep_off": "Sleep Mode switched off",
    "paused": "Sleep Mode paused for 10 min",
    "resumed": "Sleep Mode resumed",
    "left_bed": "Left the bed",
    "suspected_episode": "Got up from sleep: suspected sleepwalking",
    "awake_trip": "Awake before getting up: normal trip, no guidance",
    "returned_to_bed": "Back in a safe zone (awake trip)",
}


@dataclass
class Out:
    """One outgoing message before it gets its per-connection envelope (seq, clock)."""
    type: str
    frm: str
    to: str
    summary: str
    payload: dict[str, Any] = field(default_factory=dict)


def load_moments() -> dict[str, dict[str, Any]]:
    """{subjectId: {deepEpoch, awakeEpoch, ...}} from data/demo_moments.json (default night first)."""
    if not MOMENTS_FILE.exists():
        return {}
    raw = json.loads(MOMENTS_FILE.read_text(encoding="utf-8"))
    out = {raw["subjectId"]: raw}
    for other in raw.get("others", []):
        out[other["subjectId"]] = other
    return out


class Simulation:
    def __init__(self, profile: dict[str, Any], night_id: str | None = None, layout_id: str | None = None,
                 model: SleepModel | None = None) -> None:
        self.profile = profile
        self.moments = load_moments()
        nights = available_nights()
        if not nights:
            raise RuntimeError("no nights in backend/data/nights; run the pipeline (p1, p2, p3) first")
        self.night_id = night_id or next(iter(self.moments), nights[0])
        self.night = load_night(self.night_id)
        self.model = model or SleepModel()
        self.layout = deepcopy(get_layout(layout_id or profile.get("layout", "house")))
        self.beacons_revision = 0
        self.radio = BeaconRadio(self.layout["beacons"])
        self.watch = VirtualWatch(self.night, self.layout["start"], self.radio)
        self.watch.move = lambda a, b: move_person(a, b, self.layout)
        self.positioner = Positioner(self.layout)
        self.est = self.positioner.update(self.watch.scan())
        self.gate = SleepGate()
        self.engine = SafetyEngine(profile["userName"], profile["caregiver"]["name"])
        self.notifier = CaregiverNotifier(profile["caregiver"])
        self.walk_t = 0.0
        self.night_t = self._first_epoch_t()
        self.playing = False
        self.replay_speed = DEFAULT_REPLAY_SPEED
        self.sent: list[dict[str, Any]] = []          # epochs the watch has sent so far
        self.latest_prediction: dict[str, Any] | None = None
        self.scenario: Scenario | None = None
        self._log_n = 0
        self._frozen_pos = self.watch.pos   # last position seen while paused (re-estimate only after a drag)

    # --- clock / info -----------------------------------------------------------------------
    def _first_epoch_t(self) -> float:
        # The night can start with unscored (dropped) epochs, so the first kept epoch may begin after t = 0.
        return float(self.night["epochs"][0]["t"]) if self.night["epochs"] else 0.0

    def room_at(self, pos: tuple[float, float]) -> str | None:
        """Name of the layout room containing a position (for spoken directions), or None if it isn't in one."""
        for r in self.layout.get("rooms", []):
            if inside(pos, r):
                return r["name"]
        return None

    def clock(self) -> str:
        return self.watch.clock(self.night_t)

    def moment(self, key: str) -> int:
        m = self.moments.get(self.night_id)
        if not m:
            raise ValueError(f"no demo moments for night {self.night_id}")
        return int(m[key])

    @property
    def current_speed(self) -> float:
        return 1.0 if (self.watch.walking or not self.gate.in_bed) else self.replay_speed

    # --- one tick -----------------------------------------------------------------------------
    def advance(self) -> list[Out]:
        if not self.playing:
            return self._frozen_tick()
        out: list[Out] = []
        self.walk_t += TICK_S
        if self.scenario:
            out += self.scenario.step(self)

        if not self.watch.finished:
            self.night_t += TICK_S * self.current_speed
            while not self.watch.finished and self.night_t >= self.watch.epochs[self.watch.next_index]["t"] + 30:
                out += self._send_epoch()
        if self.watch.finished:
            self.playing = False

        self.watch.tick(TICK_S)
        self.est = self.positioner.update(self.watch.scan())
        clock, zones = self.clock(), self.layout["zones"]
        out += self._effects(self.engine.step(self.est, zones, self.gate.active, self.walk_t, clock, self.room_at(self.est)))
        out += self._gate(self.gate.update_position(in_any(self.est, zones, "green"), self.walk_t, clock))
        out += self._gate(self.gate.tick(self.night_t, clock))
        out.append(self.state())
        return out

    def _frozen_tick(self) -> list[Out]:
        """Replay paused (issue #5 C4): nothing advances. No walking, no scenario, no walk-clock timers (debounce,
        voice repeats), no epochs, no interventions. A drag while paused still moves the person: the estimate and the
        displayed nearest zone/distance follow at once, but the level and the gate only react after `play`."""
        if self.watch.pos != self._frozen_pos:
            self._frozen_pos = self.watch.pos
            self.positioner.reset()
            self.est = self.positioner.update(self.watch.scan())
            found = display_zone(self.est, self.layout["zones"])
            self.engine.nearest, self.engine.distance = found if found else (None, None)
        return [self.state()]

    def _send_epoch(self) -> list[Out]:
        epoch = self.watch.next_epoch()
        assert epoch is not None
        self.sent.append(epoch)
        payload = self.watch.sensor_payload(epoch)
        out = [Out("watch.epoch", "watch", "server",
                   f"epoch {epoch['i']} · HR {epoch['hrMean']:.0f} bpm · motion {epoch['motionStd']:.4f} g", payload)]
        pred = self.model.predict(self.sent)
        out.append(self._prediction_out(pred))
        out += self._gate(self.gate.add_prediction(pred["stage"], pred["pDeep"], self.clock()))
        return out

    def _prediction_out(self, pred: dict[str, Any], prefix: str = "") -> Out:
        epoch = next((e for e in self.sent if e["i"] == pred["epoch"]), None)
        if epoch:
            pred = {**pred, "t": epoch["t"], **({"psgStage": epoch["psgStage"]} if "psgStage" in epoch else {})}
        self.latest_prediction = pred
        if pred["source"] == "oracle":
            text = f"lab-scored stage = {pred['stage']} (model pending)"
        else:
            p = max(pred["pWake"], pred["pLight"], pred["pDeep"])
            text = f"stage = {pred['stage']} (p={p:.2f}) · lab: {pred['trueStage']}"
        return Out("server.prediction", "server", "watch", prefix + text, pred)

    # --- turning engine/gate output into messages ----------------------------------------------
    def _effects(self, effects: list[Effect]) -> list[Out]:
        out = []
        for e in effects:
            payload = dict(e.payload)
            if e.type == "log.event":
                payload = self._with_id(payload)
            elif e.type == "caregiver.alert":
                payload = self.notifier.notify(payload)
            out.append(Out(e.type, "server", e.to, e.summary, payload))
        return out

    def _gate(self, update: GateUpdate) -> list[Out]:
        out = []
        for log in update.logs:
            summary = GATE_SUMMARIES.get(log["type"], log["type"])
            if log["type"] == "suspected_episode" and log.get("stageBefore"):
                summary = f"Got up from {log['stageBefore']} sleep: suspected sleepwalking"
            out.append(Out("log.event", "server", "ui", summary, self._with_id(log)))
        if update.episode_started:
            self.engine.start_episode(update.episode_started)
        if update.episode_ended:
            out += self._effects(self.engine.end_episode(self.clock()))
        return out

    def _with_id(self, payload: dict[str, Any]) -> dict[str, Any]:
        self._log_n += 1
        return {"id": f"ev{self._log_n}", **payload}

    # --- state snapshot -------------------------------------------------------------------------
    def state(self) -> Out:
        zone, dist = self.engine.nearest, self.engine.distance
        r2 = lambda v: round(float(v), 2)  # noqa: E731
        payload = {
            "layoutId": self.layout["id"],
            "beacons": self.layout["beacons"], "beaconsRevision": self.beacons_revision,
            "episode": {"id": self.engine.episode_id, "voiceIssued": self.engine._voiced, "promptIssued": self.engine._prompted, "caregiverAlerted": self.engine._alerted} if self.engine.episode_id else None,
            "truePos": {"x": r2(self.watch.pos[0]), "y": r2(self.watch.pos[1])},
            "estPos": {"x": r2(self.est[0]), "y": r2(self.est[1])},
            "rssi": self.positioner.smoothed(),   # what the watch "heard" (1-s average per beacon)
            "level": self.engine.level,
            "nearestZone": {"id": zone["id"], "name": zone["name"]} if zone else None,
            "distance": r2(dist) if dist is not None else None,
            "gate": {"armed": self.gate.armed, "decision": self.gate.decision, "inBed": self.gate.in_bed, "stageBefore": self.gate.stage_before},
            "mode": self._mode(),
            "replay": {"nightId": self.night_id, "playing": self.playing, "speed": self.current_speed,
                       "epoch": max(0, self.watch.next_index - 1), "totalEpochs": self.watch.total_epochs},
            "latestPrediction": self.latest_prediction,
            "noise": self.radio.realistic,
            "scenario": self.scenario.info() if self.scenario else None,
            "pathLight": self.engine.path_light,
            "promptOpen": self.engine.prompt_open,
        }
        return Out("state", "server", "ui", "state", payload)

    def _mode(self) -> dict[str, Any]:
        mode: dict[str, Any] = {"status": self.gate.mode}
        if self.gate.mode == "paused" and self.gate.resume_at is not None:
            mode["resumeAt"] = self.watch.clock(self.gate.resume_at)
        return mode

    # --- jumps -----------------------------------------------------------------------------------
    def seek(self, target: int) -> list[Out]:
        """Jump so that `target` is the next epoch to play. Rebuilds the sleep history from the model's predictions
        for every earlier epoch (identical to having played them, because features never look ahead)."""
        target = max(0, min(int(target), self.watch.total_epochs))
        out = self._effects(self.engine.step(self.est, [], False, self.walk_t, self.clock()))  # clear outputs
        self.engine.episode_id = None   # the person is teleported back to bed: no "returned" log
        was_armed = self.gate.armed
        self.gate = self.gate.fresh_copy()
        epochs = self.watch.epochs[:target]
        preds = self.model.predict_many(epochs)
        for p in preds:
            self.gate.add_prediction(p["stage"], p["pDeep"], "")   # silent rebuild
        self.sent = list(epochs)
        self.watch.seek(target)
        self.night_t = float(epochs[-1]["t"] + 30) if epochs else self._first_epoch_t()
        self.watch._route = []
        self.watch.pos = (self.layout["start"]["x"], self.layout["start"]["y"])
        self.positioner.reset()
        self.est = self.positioner.update(self.watch.scan())
        for p in preds:   # fill the front end's timeline with the jumped-over stretch
            out.append(self._prediction_out(p, prefix="⏩ "))
        if self.gate.armed != was_armed:
            log = {"type": "auto_armed" if self.gate.armed else "auto_disarmed", "clock": self.clock()}
            out.append(Out("log.event", "server", "ui", GATE_SUMMARIES[log["type"]], self._with_id(log)))
        return out

    # --- controls from the front end (contracts/protocol.md §3) ------------------------------------
    def control(self, msg_type: str, p: dict[str, Any]) -> list[Out]:
        clock = self.clock()
        if msg_type == "control.move":
            import math
            if not all(math.isfinite(float(p[k])) for k in ("x", "y")):
                raise ValueError("position must be finite")
            x = min(max(float(p["x"]), 0.0), self.layout["widthM"])
            y = min(max(float(p["y"]), 0.0), self.layout["heightM"])
            self.scenario = None
            self.watch.move_to(x, y)
            return []
        if msg_type == "control.scenario":
            self.scenario = Scenario(str(p["name"]), self)
            self.playing = True   # a scenario starts the replay (and unfreezes a paused one)
            self.replay_speed = DEFAULT_REPLAY_SPEED   # e.g. after control.jump left the night at 1×
            return []
        if msg_type == "control.mode":
            mode = str(p["mode"])
            if mode not in ("auto", "manual_on", "off", "pause"):
                raise ValueError(f"unknown mode {mode!r}")
            return self._gate(self.gate.set_mode(mode, self.night_t, clock))
        if msg_type == "control.replay":
            action = str(p["action"])
            if action == "play":
                self.playing = not self.watch.finished
            elif action == "pause":
                self.playing = False
            elif action == "seek":
                self.scenario = None
                return self.seek(int(p["epoch"]))
            elif action == "speed":
                self.replay_speed = min(max(float(p["speed"]), 1.0), 600.0)
            else:
                raise ValueError(f"unknown replay action {action!r}")
            return []
        if msg_type == "control.jump":
            # Jump to a checked moment of this night, back in bed, and slow the night to real time (1×), so the moment
            # is still current when the person is walked out of bed by hand (arrow keys / drag → control.move).
            moment = str(p["moment"])
            if moment not in ("deep", "awake"):
                raise ValueError(f"unknown moment {moment!r}; use 'deep' or 'awake'")
            self.scenario = None
            out = self.seek(self.moment("deepEpoch" if moment == "deep" else "awakeEpoch") + 1)
            self.replay_speed = 1.0
            self.playing = True
            return out
        if msg_type == "control.layout":
            return self._switch_layout(str(p["id"]))
        if msg_type == "control.noise":
            self.radio.set_realistic(bool(p["realistic"]))
            self.positioner.reset()
            self._frozen_pos = None
            return []
        if msg_type == "watch.ack_awake":
            out = self._effects(self.engine.ack_awake(clock))
            return out + self._gate(self.gate.set_mode("pause", self.night_t, clock))
        raise ValueError(f"unhandled message type {msg_type!r}")

    def _switch_layout(self, layout_id: str) -> list[Out]:
        layout = deepcopy(get_layout(layout_id))
        out = self._effects(self.engine.step(self.est, [], False, self.walk_t, self.clock()))  # clear outputs
        self.engine.episode_id = None
        self.scenario = None
        self.layout = layout
        self.radio = BeaconRadio(layout["beacons"], realistic=self.radio.realistic)
        self.watch.radio = self.radio
        self.watch._route = []
        self.watch.pos = (layout["start"]["x"], layout["start"]["y"])
        self.positioner = Positioner(layout)
        self.est = self.positioner.update(self.watch.scan())
        self.gate.put_in_bed()
        return out
