"""Safety engine: where the person is → level → what the watch does (PLAN.md §6.4, contracts/protocol.md §2, §4).

Pure logic: no I/O, no clock of its own. The caller passes the position, the zones, whether guidance is active
(Sleep Mode armed AND the get-up was a suspected episode AND the person is out of bed), the sim time in seconds,
the clock string and (optionally) the name of the room the person is in. It returns `Effect`s that map 1:1 to
protocol messages:

  watch.command   (to "watch")      PATH_LIGHT / SPEAK / STOP_SPEECH / VIBRATE / SHOW_PROMPT
  caregiver.alert (to "caregiver")
  log.event       (to "ui")         the caller adds the event "id"

Zones have a risk tier (layout field `risk`, default "danger" for kind "danger"):
  caution  approach within guideAt or step inside → "guide" only (gentle, specific guidance; never a caregiver alert)
  danger   within guideAt → "guide", within wakeAt → "wake" (vibration + "Are you awake?"), inside → "breach"
           (caregiver alert, once per episode)
Zones can sit inside each other (a danger core inside a caution room, e.g. the stove inside the kitchen); the engine
always follows the most severe zone. What is said comes from guidance.py (specific, calm, step by step).

Episode lifecycle (called by the sim loop, driven by the sleep gate):
  start_episode(id) → step(...) every tick → end_episode(clock) when the person is back in a green zone,
  or ack_awake(clock) when they press "I'm awake".
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from . import guidance
from .geometry import Point, Zone, distance_to_zone

LEVELS = ("safe", "guide", "wake", "breach")
PROMPT_TEXT = "Are you awake?"
VIBRATE_PATTERN = [200, 100, 200, 100, 400]  # gentle, rising (ms on/off)
DEFAULT_THRESHOLDS = {"stairs": (3.0, 2.0)}   # category → (guideAt, wakeAt); everything else (2.0, 1.0)
ZONE_SWITCH_GAP_S = 4.0   # when a different zone takes over at the same level, wait this long after the last line


@dataclass(frozen=True)
class Effect:
    type: str                 # "watch.command" | "caregiver.alert" | "log.event"
    to: str                   # "watch" | "caregiver" | "ui"
    summary: str
    payload: dict[str, Any] = field(default_factory=dict)


def risk(zone: Zone) -> str:
    """"safe" for green zones; otherwise the zone's `risk` ("caution" | "danger"), default "danger"."""
    if zone.get("kind") == "green":
        return "safe"
    return zone.get("risk", "danger")


def thresholds(zone: Zone) -> tuple[float, float]:
    """(guideAt, wakeAt) for a hazard zone: the zone's own values, else the defaults for its category."""
    g, w = DEFAULT_THRESHOLDS.get(zone.get("category", ""), (2.0, 1.0))
    return float(zone.get("guideAt", g)), float(zone.get("wakeAt", w) or 0.0)


def zone_level(zone: Zone, d: float, margin: float = 0.0) -> str:
    """Level this one zone asks for at distance d (0 = inside). `margin` widens thresholds (hysteresis)."""
    g, w = thresholds(zone)
    if risk(zone) == "caution":
        return "guide" if d <= g + margin else "safe"
    if d <= margin:
        return "breach"
    if d <= w + margin:
        return "wake"
    if d <= g + margin:
        return "guide"
    return "safe"


def _idx(level: str) -> int:
    return LEVELS.index(level)


def _hazards(pos: Point, zones: Iterable[Zone]) -> list[tuple[Zone, float]]:
    return [(z, distance_to_zone(pos, z)) for z in zones if risk(z) != "safe"]


def display_zone(pos: Point, zones: Iterable[Zone]) -> tuple[Zone, float] | None:
    """Zone to show when nothing is happening: the nearest danger-tier zone (caution rooms only if there are none)."""
    hz = _hazards(pos, zones)
    danger = [h for h in hz if risk(h[0]) == "danger"] or hz
    return min(danger, key=lambda h: h[1]) if danger else None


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
        self._repeats = 0
        self._spoken_zone: str | None = None   # zone whose own line was last spoken
        self._voiced = self._prompted = self._alerted = False

    # --- episode lifecycle -----------------------------------------------------------------
    def start_episode(self, episode_id: str) -> None:
        self.episode_id = episode_id
        self._voiced = self._prompted = self._alerted = False
        self._last_spoke = None
        self._repeats = 0
        self._spoken_zone = None

    def end_episode(self, clock: str) -> list[Effect]:
        """Person is back in a green zone: clear outputs, praise them if guidance was given, log how it ended."""
        effects = self._clear()
        if self._voiced:
            text = guidance.returned(self.user_name)
            effects.append(self._cmd("SPEAK", f'SPEAK "{text}"', text=text))
            # Not marked as "speaking": nothing should cut this last, calm line short.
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
             now: float, clock: str, room: str | None = None) -> list[Effect]:
        zones = list(zones)
        hazards = _hazards(pos, zones)
        if not active or not hazards:
            shown = display_zone(pos, zones)
            self.nearest, self.distance = shown if shown else (None, None)
            return self._clear()

        cur = self.level
        raw = [(z, d, zone_level(z, d)) for z, d in hazards]
        new = max((lv for _, _, lv in raw), key=_idx)
        if _idx(new) < _idx(cur):   # stepping down needs the hysteresis margin, per zone
            raw = [(z, d, LEVELS[max(_idx(lv), min(_idx(cur), _idx(zone_level(z, d, self.hysteresis_m))))])
                   for z, d, lv in raw]
            new = max((lv for _, _, lv in raw), key=_idx)
        # The zone in charge: most severe level, then the one the person is closest to (being inside a caution room
        # beats being near a danger zone), then danger before caution.
        zone, d, _ = min(raw, key=lambda r: (-_idx(r[2]), round(r[1], 1), 0 if risk(r[0]) == "danger" else 1))
        if new == "safe":
            shown = display_zone(pos, zones)
            self.nearest, self.distance = shown if shown else (zone, d)
        else:
            self.nearest, self.distance = zone, d

        effects: list[Effect] = []
        name, dist = zone["name"], round(d, 2)
        if _idx(new) > _idx(cur):
            if _idx(cur) < 1 <= _idx(new):                       # → guide
                effects.append(self._cmd("PATH_LIGHT", "PATH_LIGHT on (amber)", on=True))
                self.path_light = self._voiced = True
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
            effects.insert(1 if _idx(cur) < 1 else 0, self._speak(now, self._line(new, zone, room)))   # one line, the most urgent
            self._spoken_zone = zone["id"]
        elif new == "safe" and cur != "safe":                    # turned back: lights off, praise the progress
            effects.extend(self._clear(stop_speech=False))
            effects.append(self._speak(now, guidance.encourage(self.user_name)))
        elif _idx(new) < _idx(cur):                              # stepping back down a level: encourage
            effects.append(self._speak(now, guidance.encourage(self.user_name)))   # prompt stays until they're clear
        elif new != "safe" and zone["id"] != self._spoken_zone:   # same level, a different hazard is now in charge:
            if self._last_spoke is None or now - self._last_spoke >= ZONE_SWITCH_GAP_S:   # say its line, not mid-sentence
                effects.append(self._speak(now, self._line(new, zone, room)))
                self._spoken_zone = zone["id"]
        elif new != "safe" and self._last_spoke is not None and now - self._last_spoke >= self.voice_repeat_s:
            self._repeats += 1
            effects.append(self._speak(now, self._line(new, zone, room, repeat=True), repeat=True))
        if new == "safe":
            self._spoken_zone = None
        self.level = new
        return effects

    # --- helpers -------------------------------------------------------------------------------
    def _line(self, level: str, zone: Zone, room: str | None, repeat: bool = False) -> str:
        if level == "breach":
            return guidance.breach(self.user_name, self.caregiver_name, zone)
        if level == "wake":
            return guidance.wake(self.user_name, zone)
        if repeat:
            return guidance.guide_repeat(self.user_name, zone, room, self._repeats)
        return guidance.guide_first(self.user_name, zone, room)

    def _clear(self, stop_speech: bool = True) -> list[Effect]:
        """Turn every output off; returns only the effects actually needed (nothing if already clear)."""
        effects: list[Effect] = []
        if self.path_light:
            effects.append(self._cmd("PATH_LIGHT", "PATH_LIGHT off", on=False))
            self.path_light = False
        if self._speaking and stop_speech:
            effects.append(self._cmd("STOP_SPEECH", "STOP_SPEECH"))
            self._speaking = False
        if self.prompt_open:
            effects.append(self._cmd("SHOW_PROMPT", "SHOW_PROMPT closed", open=False))
            self.prompt_open = False
        self.level = "safe"
        return effects

    def _speak(self, now: float, text: str, repeat: bool = False) -> Effect:
        self._speaking = True
        self._last_spoke = now
        return self._cmd("SPEAK", f'SPEAK "{text}"' + (" (repeat)" if repeat else ""), text=text)

    @staticmethod
    def _cmd(command: str, summary: str, **extra: Any) -> Effect:
        return Effect("watch.command", "watch", summary, {"command": command, **extra})

    @staticmethod
    def _log(event_type: str, clock: str, summary: str, **fields: Any) -> Effect:
        payload = {"type": event_type, "clock": clock, **{k: v for k, v in fields.items() if v is not None}}
        return Effect("log.event", "ui", summary, payload)
