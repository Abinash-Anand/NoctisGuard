"""Sleep gate: is Sleep Mode armed, and was this get-up a suspected sleepwalking episode? (PLAN.md §6.2)

Pure logic: no I/O, no clock of its own. The sim loop feeds it:
  add_prediction(stage, p_deep, clock)       once per 30-s epoch of the replayed night
  update_position(in_green, now, clock)      every position tick (in_green = inside any green zone)
  set_mode(mode, now, clock) / tick(now, clock)
Each call returns a `GateUpdate`: log payloads (the caller adds "id") plus episode start/end flags, so the sim loop
knows when to call SafetyEngine.start_episode / end_episode.

"In bed" in the protocol (`gate.inBed`) means "inside any green zone" (bed or bathroom).
Sleep predictions only count while the person is in a green zone: walking always looks like "wake" on a wrist sensor,
so the decision made when they got up stays frozen until they're back.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any

EPOCH_SEC = 30
MODES = ("auto", "manual_on", "off", "paused")


@dataclass
class GateUpdate:
    logs: list[dict[str, Any]] = field(default_factory=list)
    episode_started: str | None = None   # episode id when a suspected episode starts
    episode_ended: bool = False          # a suspected episode ended by returning to a green zone

    def extend(self, other: "GateUpdate") -> "GateUpdate":
        self.logs += other.logs
        self.episode_started = self.episode_started or other.episode_started
        self.episode_ended = self.episode_ended or other.episode_ended
        return self


class SleepGate:
    def __init__(self, arm_window_min: float = 10, arm_ratio: float = 0.8, leave_debounce_s: float = 2.0,
                 lookback_min: float = 5, awake_before_min: float = 2, disarm_wake_min: float = 10,
                 pause_min: float = 10, deep_p: float = 0.5) -> None:
        self.arm_window = int(arm_window_min * 60 // EPOCH_SEC)        # 20 epochs
        self.arm_ratio = arm_ratio
        self.leave_debounce_s = leave_debounce_s
        self.lookback = int(lookback_min * 60 // EPOCH_SEC)            # 10 epochs
        self.awake_before = int(awake_before_min * 60 // EPOCH_SEC)    # 4 epochs
        self.disarm_window = int(disarm_wake_min * 60 // EPOCH_SEC)    # 20 epochs
        self.pause_s = pause_min * 60
        self.deep_p = deep_p

        self.mode = "auto"
        self.resume_at: float | None = None
        self._mode_before_pause = "auto"
        self.auto_armed = False
        self.decision = "none"           # "none" | "suspected_episode" | "awake_trip"
        self.in_bed = True               # inside any green zone
        self.stage_before: str | None = None
        self._history: list[tuple[str, float]] = []   # (stage, pDeep) per epoch, only while in a green zone
        self._out_since: float | None = None
        self._episode_n = 0
        self.episode_id: str | None = None

    # --- derived state -----------------------------------------------------------------------
    @property
    def armed(self) -> bool:
        """Effective arming: manual ON always arms, OFF/PAUSED never do, AUTO follows the sleep detection."""
        return self.mode == "manual_on" or (self.mode == "auto" and self.auto_armed)

    @property
    def active(self) -> bool:
        """Should the safety engine guide right now?"""
        return self.armed and self.decision == "suspected_episode" and not self.in_bed

    # --- replay jumps / layout switches --------------------------------------------------------
    def fresh_copy(self) -> "SleepGate":
        """Same settings and Sleep Mode, empty sleep history, person in bed. Used when the replay jumps:
        the sim loop re-feeds the predictions up to the new point. Episode numbering continues."""
        g = copy.copy(self)
        g._history, g.auto_armed = [], False
        g.put_in_bed()
        return g

    def put_in_bed(self) -> None:
        """Move the person back into bed without logging (scenario start, layout switch)."""
        self.in_bed, self.decision, self.stage_before, self.episode_id, self._out_since = True, "none", None, None, None

    # --- inputs ------------------------------------------------------------------------------
    def add_prediction(self, stage: str, p_deep: float, clock: str) -> GateUpdate:
        out = GateUpdate()
        if not self.in_bed:
            return out  # frozen while out of bed
        self._history.append((stage, p_deep))
        recent = self._history[-self.arm_window:]
        if self.mode == "auto" and not self.auto_armed and len(recent) == self.arm_window:
            asleep = sum(s != "wake" for s, _ in recent) / len(recent)
            if asleep >= self.arm_ratio:
                self.auto_armed = True
                out.logs.append(_log("auto_armed", clock))
        elif self.auto_armed and len(self._history) >= self.disarm_window:
            if all(s == "wake" for s, _ in self._history[-self.disarm_window:]):
                self.auto_armed = False
                out.logs.append(_log("auto_disarmed", clock))
        return out

    def update_position(self, in_green: bool, now: float, clock: str) -> GateUpdate:
        out = GateUpdate()
        if self.in_bed:
            if in_green:
                self._out_since = None
                return out
            if self._out_since is None:
                self._out_since = now
            if now - self._out_since < self.leave_debounce_s:
                return out
            # Left the green zone for long enough: an excursion starts.
            self.in_bed = False
            self._out_since = None
            if not self.armed:
                self.decision = "none"
                return out  # Sleep Mode not armed: nothing to decide, nothing to log
            self._episode_n += 1
            self.episode_id = f"ep{self._episode_n}"
            out.logs.append(_log("left_bed", clock, episodeId=self.episode_id))
            self.decision, self.stage_before = self._decide()
            out.logs.append(_log(self.decision, clock, episodeId=self.episode_id, stageBefore=self.stage_before))
            if self.decision == "suspected_episode":
                out.episode_started = self.episode_id
            return out

        if in_green:  # back in a safe zone: the excursion ends
            if self.decision == "suspected_episode":
                out.episode_ended = True   # the safety engine logs returned_to_bed with endedBy
            elif self.decision == "awake_trip":
                out.logs.append(_log("returned_to_bed", clock, episodeId=self.episode_id, endedBy="awake_trip"))
            self.in_bed, self.decision, self.stage_before, self.episode_id = True, "none", None, None
        return out

    def set_mode(self, mode: str, now: float, clock: str) -> GateUpdate:
        """mode: "auto" | "manual_on" | "off" | "pause"."""
        out = GateUpdate()
        if mode == "pause":
            if self.mode != "paused":
                self._mode_before_pause = self.mode if self.mode in ("auto", "manual_on") else "auto"
            self.mode, self.resume_at = "paused", now + self.pause_s
            self.decision = "none"
            out.logs.append(_log("paused", clock))
        elif mode == "off":
            self.mode, self.resume_at, self.decision = "off", None, "none"
            out.logs.append(_log("sleep_off", clock))
        elif mode == "manual_on":
            self.mode, self.resume_at = "manual_on", None
            out.logs.append(_log("manual_on", clock))
        elif mode == "auto":
            self.mode, self.resume_at = "auto", None
        else:
            raise ValueError(f"unknown mode: {mode!r}")
        return out

    def tick(self, now: float, clock: str) -> GateUpdate:
        """Call regularly: ends a pause when its 10 minutes are up."""
        out = GateUpdate()
        if self.mode == "paused" and self.resume_at is not None and now >= self.resume_at:
            self.mode, self.resume_at = self._mode_before_pause, None
            out.logs.append(_log("resumed", clock))
        return out

    # --- the get-up decision -------------------------------------------------------------------
    def _decide(self) -> tuple[str, str | None]:
        """Look at the last 5 minutes before getting up.

        awake_trip         if the last ≥ 2 min were all predicted awake (a normal night-time trip),
                           or there's no sign of sleep at all (no deep epoch and < 50% asleep).
        suspected_episode  otherwise. A brief 30–90 s "wake" just before getting up still counts as suspected,
                           because sleepwalking starts with a partial arousal out of deep sleep, which a wrist
                           sensor often scores as wake. With Sleep Mode manually ON and no data yet, guide.
        """
        recent = self._history[-self.lookback:]
        if not recent:
            # No sleep data yet (protocol Stage has no "unknown", so stageBefore is left out)
            return ("suspected_episode", None) if self.mode == "manual_on" else ("awake_trip", None)
        trailing_wake = 0
        for s, _ in reversed(recent):
            if s != "wake":
                break
            trailing_wake += 1
        any_deep = any(s == "deep" or p >= self.deep_p for s, p in recent)
        asleep = sum(s != "wake" for s, _ in recent) / len(recent)
        stage_before = "deep" if any_deep else ("light" if asleep >= 0.5 else "wake")
        if trailing_wake >= self.awake_before or (not any_deep and asleep < 0.5):
            return "awake_trip", stage_before
        return "suspected_episode", stage_before


def _log(event_type: str, clock: str, **fields: Any) -> dict[str, Any]:
    return {"type": event_type, "clock": clock, **{k: v for k, v in fields.items() if v is not None}}
