"""FastAPI app: REST endpoints and the /ws WebSocket (contracts/protocol.md).

B1 scope: health, profile, layouts, and a WebSocket that says hello and acks every message.
The simulation loop, history and the remaining endpoints arrive in B6.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from .schemas import CLIENT_TYPES, PROTOCOL_VERSION, Envelope, MessageFactory

APP_DIR = Path(__file__).resolve().parent
REPO_ROOT = APP_DIR.parents[1]
CONTRACTS_DIR = REPO_ROOT / "contracts"
START_CLOCK = "23:00:00"  # replay clock before the night starts (protocol: illustrative clock time)


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


PROFILE: dict[str, Any] = _load_json(APP_DIR / "config" / "profile.json")
RUN_ID = f"run-{int(time.time())}"

app = FastAPI(title="NoctisGuard backend", version="0.1.0")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/profile")
def profile() -> dict[str, Any]:
    return PROFILE


@app.get("/api/layouts")
def layouts() -> list[dict[str, Any]]:
    # Read on each request: contracts/layouts.json is the single source of truth, never copied.
    return _load_json(CONTRACTS_DIR / "layouts.json")


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket) -> None:
    await ws.accept()
    msgs = MessageFactory(clock=lambda: START_CLOCK)
    await ws.send_json(msgs.make(
        "hello",
        {"protocolVersion": PROTOCOL_VERSION, "runId": RUN_ID, "profile": PROFILE,
         "layoutId": PROFILE["layout"], "nightId": ""},
        f"connected · protocol v{PROTOCOL_VERSION}",
    ))
    try:
        while True:
            raw = await ws.receive_text()
            try:
                incoming = Envelope.model_validate(json.loads(raw))
            except (json.JSONDecodeError, ValidationError) as exc:
                await ws.send_json(msgs.ack("invalid", ok=False, error=f"bad message: {exc.__class__.__name__}"))
                continue
            if incoming.type not in CLIENT_TYPES:
                await ws.send_json(msgs.ack(incoming.type, ok=False, error="unknown message type"))
                continue
            await ws.send_json(msgs.ack(incoming.type))
    except WebSocketDisconnect:
        return
