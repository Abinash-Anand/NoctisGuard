"""What the watch says: calm, specific, step-by-step guidance (runs on the watch in production).

Sleepwalkers are often open to simple suggestions, so every line follows the same rules:
  - start with the person's name, keep it short, one or two plain instructions at a time
  - say what the hazard is ("the stairs are just ahead") and what to do instead, never just "no"
  - give directions back to the bedroom from the room they are in
  - praise every step in the right direction; firm, safety-first words only at the hazard itself
The safety engine decides WHEN to speak; this module only decides WHAT to say. Pure functions, no I/O.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

# category -> (what the hazard is called, first guidance line, wake line, breach line)
_HAZARDS: dict[str, tuple[str, str, str, str]] = {
    "stairs": ("the stairs",
               "stop here, the stairs are just ahead.",
               "stand still and put a hand on the wall.",
               "stand still and hold the railing."),
    "exit": ("the front door",
             "it's night time, stay inside.",
             "stand still. The door stays closed tonight.",
             "stay inside and step back from the door."),
    "balcony": ("the balcony",
                "stay inside, away from the balcony door.",
                "stand still and hold the door frame.",
                "step back inside and hold the door frame."),
    "stove": ("the stove",
              "step away from the stove.",
              "stand still and keep your hands down.",
              "keep your hands down and step back from the stove."),
    "bathtub": ("the bathtub",
                "careful, step back from the bathtub.",
                "stand still and hold the wall.",
                "stand still and hold the wall."),
    "kitchen": ("the kitchen",
                "the kitchen is closed for the night.",
                "stand still for a moment.",
                "stand still for a moment."),
    "bathroom": ("the bathroom",
                 "walk slowly, the floor can be slippery.",
                 "stand still and hold the wall.",
                 "stand still and hold the wall."),
    "electronics": ("the TV and cables",
                    "leave the TV and cables alone.",
                    "stand still for a moment.",
                    "stand still for a moment."),
}
_DEFAULT = ("this area", "stop here.", "stand still for a moment.", "stand still.")


def hazard_name(zone: Mapping[str, Any] | None) -> str:
    if not zone:
        return "this area"
    return _HAZARDS.get(zone.get("category", ""), _DEFAULT)[0]


def directions(room: str | None) -> str:
    """Directions back to the bedroom from the room the person is in (rooms come from the shared layout)."""
    if not room:
        return "Walk slowly back to your bedroom."
    if room.lower() == "bedroom":
        return "Your bed is right here."
    if room.lower() == "bathroom":
        return "Walk slowly out of the bathroom and back to your bedroom."
    spoken = {"dining": "dining area"}.get(room.lower(), room.lower())
    return f"Walk slowly back through the {spoken} to your bedroom."


def guide_first(name: str, zone: Mapping[str, Any], room: str | None) -> str:
    _, first, _, _ = _HAZARDS.get(zone.get("category", ""), _DEFAULT)
    return f"{name}, {first} Turn around slowly. {directions(room)}"


def guide_repeat(name: str, zone: Mapping[str, Any], room: str | None, turn: int) -> str:
    """Alternates between directions and a gentle reminder, so repeats don't sound like a broken record."""
    if turn % 2 == 0:
        d = directions(room)
        return f"{name}, {d[0].lower()}{d[1:]}"
    return f"{name}, turn around. Your bed is waiting in your bedroom."


def wake(name: str, zone: Mapping[str, Any]) -> str:
    _, _, wake_line, _ = _HAZARDS.get(zone.get("category", ""), _DEFAULT)
    return f"{name}, {wake_line} You're safe. Are you awake?"


def breach(name: str, caregiver: str, zone: Mapping[str, Any]) -> str:
    _, _, _, breach_line = _HAZARDS.get(zone.get("category", ""), _DEFAULT)
    return f"{name}, {breach_line} {caregiver} is coming to help you."


def encourage(name: str) -> str:
    return f"That's it, {name}. Keep walking slowly back to bed."


def returned(name: str) -> str:
    return f"Well done, {name}. Lie down and rest now."


__all__ = ["breach", "directions", "encourage", "guide_first", "guide_repeat", "hazard_name", "returned", "wake"]
