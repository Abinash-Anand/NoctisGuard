"""Safety engine: distance to danger → level → effects (PLAN.md §6.4, contracts/protocol.md §2).

Pure logic: no I/O, no clock of its own. The caller passes the position, the zones, whether guidance is active
(Sleep Mode armed AND the get-up was a suspected episode AND the person is out of bed), the sim time in seconds,
and the clock string. It returns a list of `Effect`s that map 1:1 to protocol messages:

  watch.command   (to "watch")      PATH_LIGHT / SPEAK / STOP_SPEECH / VIBRATE / SHOW_PROMPT
  caregiver.alert (to "caregiver")
  log.event       (to "ui")         the caller adds the event "id"

Episode lifecycle (called by the sim loop, driven by the sleep gate):
  start_episode(id) → step(...) every tick → end_episode(clock) when the person is back in a green zone,
  or ack_awake(clock) when they press "I'm awake".
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from .geometry import Point, Zone, nearest_danger

LEVELS = ("safe", "guide", "wake", "breach")
VOICE_LINE = "Stop. Turn around. Walk back to bed."
PROMPT_TEXT = "Are you awake?"
VIBRATE_PATTERN = [200, 100, 200, 100, 400]  # gentle, rising (ms on/off)
DEFAULT_THRESHOLDS = {"stairs": (3.0, 2.0)}   # category → (guideAt, wakeAt); everything else (2.0, 1.0)


@dataclass(frozen=True)
class Effect:
    type: str                 # "watch.command" | "caregiver.alert" | "log.event"
    to: str                   # "watch" | "caregiver" | "ui"
    summary: str
    payload: dict[str, Any] = field(default_factory=dict)


def thresholds(zone: Zone) -> tuple[float, float]:
    """(guideAt, wakeAt) for a danger zone: the zone's own values, else the defaults for its category."""
    g, w = DEFAULT_THRESHOLDS.get(zone.get("category", ""), (2.0, 1.0))
    return float(zone.get("guideAt", g)), float(zone.get("wakeAt", w))


def _level_for(d: float, guide_at: float, wake_at: float, margin: float = 0.0) -> str:
    if d <= margin:
        return "breach"
    if d <= wake_at + margin:
        return "wake"
    if d <= guide_at + margin:
        return "guide"
    return "safe"


def _idx(level: str) -> int:
    return LEVELS.index(level)


class SafetyEngine:
    def __init__(self, user_name: str = "Alex", caregiver_name: str = "Sam",
                 hysteresis_m: float = 0.3, voice_repeat_s: float = 6.0) -> None:
        self.user_name = user_name
        self.caregiver_name = caregiver_name
        self.hysteresis_m = hysteresis_m
        self.voice_repeat_s = voice_repeat_s
        # Outputs (also reported in `state`)
        self.level = "safe"
        self.nearest: Zone | None = None
        self.distance: float | None = None
        self.path_light = False
        self.prompt_open = False
        # Episode bookkeeping
        self.episode_id: str | None = None
        self._speaking = False
        self._last_spoke: float | None = None
        self._voiced = self._prompted = self._alerted = False

    # --- episode lifecycle -----------------------------------------------------------------
    def start_episode(self, episode_id: str) -> None:
        self.episode_id = episode_id
        self._voiced = self._prompted = self._alerted = False
        self._last_spoke = None

    def end_episode(self, clock: str) -> list[Effect]:
        """Person is back in a green zone: clear outputs and log how the episode ended."""
        effects = self._clear()
        ended_by = "caregiver" if self._alerted else "prompt" if self._prompted else "voice" if self._voiced else None
        payload: dict[str, Any] = {"episodeId": self.episode_id}
        if ended_by:
            payload["endedBy"] = ended_by
        effects.append(self._log("returned_to_bed", clock,
                                 f"Back in a safe zone (strongest intervention issued: {ended_by or 'none'})", **payload))
        self.episode_id = None
        return effects

    def ack_awake(self, clock: str) -> list[Effect]:
        """'I'm awake' pressed on the watch: clear everything and end the episode."""
        effects = self._clear()
        effects.append(self._log("awake_confirmed", clock, "Person confirmed they are awake", episodeId=self.episode_id))
        self.episode_id = None
        return effects

    # --- main step ---------------------------------------------------------------------------
    def step(self, pos: Point, zones: Sequence[Zone] | Iterable[Zone], active: bool,
             now: float, clock: str) -> list[Effect]:
        found = nearest_danger(pos, zones)
        self.nearest, self.distance = (found if found else (None, None))
        if not active or found is None:
            return self._clear()

        zone, d = found
        g, w = thresholds(zone)
        cur = self.level
        new = _level_for(d, g, w)
        if _idx(new) < _idx(cur):  # stepping down needs the hysteresis margin
            held = _level_for(d, g, w, self.hysteresis_m)
            new = LEVELS[max(_idx(new), min(_idx(cur), _idx(held)))]

        effects: list[Effect] = []
        name, dist = zone["name"], round(d, 2)
        if _idx(new) > _idx(cur):
            if _idx(cur) < 1 <= _idx(new):                       # → guide
                effects.append(self._cmd("PATH_LIGHT", "PATH_LIGHT on (amber)", on=True))
                self.path_light = True
                effects.append(self._speak(now, f'SPEAK "{VOICE_LINE}"'))
                self._voiced = True
                effects.append(self._log("guide_voice", clock, f"Calm voice: {name} {d:.1f} m away",
                                         episodeId=self.episode_id, zoneName=name, distance=dist))
            if _idx(cur) < 2 <= _idx(new):                       # → wake
                effects.append(self._cmd("VIBRATE", "VIBRATE gentle, rising", pattern=list(VIBRATE_PATTERN)))
                effects.append(self._cmd("SHOW_PROMPT", f'SHOW_PROMPT "{PROMPT_TEXT}"', open=True, text=PROMPT_TEXT))
                self.prompt_open = self._prompted = True
                effects.append(self._log("wake_prompt", clock, f"Wake prompt: {name} {d:.1f} m away",
                                         episodeId=self.episode_id, zoneName=name, distance=dist))
            if new == "breach" and not self._alerted:            # → breach (alert once per episode)
                self._alerted = True
                effects.append(self._log("breach", clock, f"Reached {name}",
                                         episodeId=self.episode_id, zoneName=name, distance=0.0))
                effects.append(Effect("caregiver.alert", "caregiver",
                                      f"ALERT {self.caregiver_name}: {self.user_name} is at the {name}",
                                      {"userName": self.user_name, "caregiverName": self.caregiver_name,
                                       "zoneId": zone["id"], "zoneName": name, "clock": clock}))
                effects.append(self._log("caregiver_alerted", clock, f"Caregiver {self.caregiver_name} alerted",
                                         episodeId=self.episode_id, zoneName=name))
        elif new == "safe" and cur != "safe":
            effects.extend(self._clear())
        elif new != "safe" and self._last_spoke is not None and now - self._last_spoke >= self.voice_repeat_s:
            effects.append(self._speak(now, f'SPEAK "{VOICE_LINE}" (repeat)'))
        self.level = new
        return effects

    # --- helpers -------------------------------------------------------------------------------
    def _clear(self) -> list[Effect]:
        """Turn every output off; returns only the effects actually needed (nothing if already clear)."""
        effects: list[Effect] = []
        if self.path_light:
            effects.append(self._cmd("PATH_LIGHT", "PATH_LIGHT off", on=False))
            self.path_light = False
        if self._speaking:
            effects.append(self._cmd("STOP_SPEECH", "STOP_SPEECH"))
            self._speaking = False
        if self.prompt_open:
            effects.append(self._cmd("SHOW_PROMPT", "SHOW_PROMPT closed", open=False))
            self.prompt_open = False
        self.level = "safe"
        return effects

    def _speak(self, now: float, summary: str) -> Effect:
        self._speaking = True
        self._last_spoke = now
        return self._cmd("SPEAK", summary, text=VOICE_LINE)

    @staticmethod
    def _cmd(command: str, summary: str, **extra: Any) -> Effect:
        return Effect("watch.command", "watch", summary, {"command": command, **extra})

    @staticmethod
    def _log(event_type: str, clock: str, summary: str, **fields: Any) -> Effect:
        payload = {"type": event_type, "clock": clock, **{k: v for k, v in fields.items() if v is not None}}
        return Effect("log.event", "ui", summary, payload)
