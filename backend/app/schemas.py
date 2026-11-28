"""Message envelope and helpers for the WebSocket protocol (contracts/protocol.md §1)."""
from __future__ import annotations

from typing import Any, Callable, Literal

from pydantic import BaseModel, ConfigDict, Field

PROTOCOL_VERSION = 1

Party = Literal["watch", "server", "caregiver", "ui"]

# Message types from contracts/protocol.md §2 (backend → front end) and §3 (front end → backend).
SERVER_TYPES = frozenset({
    "hello", "state", "watch.epoch", "server.prediction", "watch.command",
    "caregiver.alert", "log.event", "ack",
})
CLIENT_TYPES = frozenset({
    "control.move", "control.scenario", "control.mode", "control.replay",
    "control.layout", "control.noise", "control.beacons", "control.beacons_reset", "control.night", "control.jump", "watch.ack_awake",
})


class Envelope(BaseModel):
    """Every message in both directions. `from` is a Python keyword, so the field is `from_` with alias `from`."""

    model_config = ConfigDict(populate_by_name=True)

    type: str
    from_: Party = Field(alias="from")
    to: Party
    clock: str = ""
    seq: int = 0
    summary: str = ""
    payload: dict[str, Any] = Field(default_factory=dict)

    def to_wire(self) -> dict[str, Any]:
        return self.model_dump(by_alias=True)


class MessageFactory:
    """Builds backend messages for one connection, with `seq` increasing by 1 per message."""

    def __init__(self, clock: Callable[[], str]) -> None:
        self._seq = 0
        self._clock = clock

    def make(self, type: str, payload: dict[str, Any], summary: str,
             frm: Party = "server", to: Party = "ui") -> dict[str, Any]:
        if type not in SERVER_TYPES:
            raise ValueError(f"not a backend message type in the protocol: {type!r}")
        self._seq += 1
        return Envelope(type=type, from_=frm, to=to, clock=self._clock(), seq=self._seq,
                        summary=summary, payload=payload).to_wire()

    def ack(self, for_type: str, ok: bool = True, error: str | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {"for": for_type, "ok": ok}
        if error:
            payload["error"] = error
        return self.make("ack", payload, f"ack {for_type}" + ("" if ok else f" (error: {error})"))
