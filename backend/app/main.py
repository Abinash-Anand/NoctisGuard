"""FastAPI app: REST endpoints and the /ws WebSocket (contracts/protocol.md).

A background task advances the Simulation every 0.1 s and sends each tick's messages to every connected browser.
Set NOCTIS_SIM_SPEEDUP (default 1) to run faster than real time (the smoke test uses 20).
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
import math
from itertools import combinations
from .device_sim.beacon_radio import BeaconRadio
from .watch_side.positioning import Positioner
from fastapi.responses import FileResponse
from pydantic import ValidationError

from .cloud_side.history import History
from .device_sim.virtual_watch import available_nights, load_night
from .schemas import CLIENT_TYPES, PROTOCOL_VERSION, Envelope, MessageFactory
from .sim_loop import TICK_S, Out, Simulation

APP_DIR = Path(__file__).resolve().parent
REPO_ROOT = APP_DIR.parents[1]
CONTRACTS_DIR = REPO_ROOT / "contracts"
DATA_DIR = APP_DIR.parent / "data"


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


PROFILE: dict[str, Any] = _load_json(APP_DIR / "config" / "profile.json")


class Runtime:
    """Everything that lives while the server runs: the simulation, the history, and the open connections."""

    def __init__(self) -> None:
        self.speedup = float(os.environ.get("NOCTIS_SIM_SPEEDUP", "1"))
        self.history = History()
        self.clients: dict[WebSocket, MessageFactory] = {}
        self.new_run()

    def new_run(self, night_id: str | None = None) -> None:
        """Start a fresh run. Keeps the current layout and noise setting; night = the given one, else the current one."""
        old = getattr(self, "sim", None)
        if night_id is not None and night_id not in available_nights():
            raise ValueError(f"unknown night {night_id!r}; available: {available_nights()}")
        self.sim = Simulation(PROFILE, night_id=night_id or (old.night_id if old else None),
                              layout_id=old.layout["id"] if old else None)
        if old is not None:
            self.sim.radio.set_realistic(old.radio.realistic)
        self.apply_saved_beacons()
        self.run_id = self.history.start_run(self.sim.night_id, self.sim.layout["id"])

    def apply_saved_beacons(self):
        revision, pins = self.history.beacons(self.sim.layout["id"])
        self.sim.beacons_revision = revision
        if pins is not None:
            self.sim.layout["beacons"] = pins
        self.sim.radio = BeaconRadio(self.sim.layout["beacons"], realistic=self.sim.radio.realistic)
        self.sim.watch.radio = self.sim.radio
        self.sim.positioner = Positioner(self.sim.layout)
        self.sim.est = self.sim.positioner.update(self.sim.watch.scan())
        self.sim._frozen_pos = None  # sensor edits must refresh paused distance too

    def set_beacons(self, payload, reset=False):
        if payload.get("layoutId") != self.sim.layout["id"]:
            raise ValueError("layout changed; reopen the sensor editor")
        if payload.get("baseRevision") != self.sim.beacons_revision:
            raise ValueError("stale revision; reopen the sensor editor")
        default = next(l for l in _load_json(CONTRACTS_DIR / "layouts.json") if l["id"] == self.sim.layout["id"])
        pins = default["beacons"] if reset else payload.get("beacons", [])
        if not isinstance(pins, list) or not 3 <= len(pins) <= 24:
            raise ValueError("Use 3 to 24 sensors")
        clean = []
        for b in pins:
            x,y = float(b["x"]),float(b["y"])
            if not all(math.isfinite(v) for v in (x,y)) or not (0 <= x <= default["widthM"] and 0 <= y <= default["heightM"]):
                raise ValueError("sensor outside the home")
            if not isinstance(b["id"],str) or not 1 <= len(b["id"]) <= 80 or not isinstance(b.get("name",b["id"]),str) or not 1 <= len(b.get("name",b["id"])) <= 40:
                raise ValueError("invalid sensor id or name")
            clean.append(dict(id=b["id"],name=b.get("name",b["id"]),x=x,y=y,zoneId=None))
        if len({b["id"] for b in clean}) != len(clean):
            raise ValueError("duplicate sensor ids")
        if max(abs((b["x"]-a["x"])*(c["y"]-a["y"])-(b["y"]-a["y"])*(c["x"]-a["x"]))/2 for a,b,c in combinations(clean,3)) < .5:
            raise ValueError("Spread sensors across the home; they cannot all be in a line")
        revision = self.sim.beacons_revision + 1
        self.history.save_beacons(default["id"], revision, clean)
        self.apply_saved_beacons()

    async def announce_new_run(self) -> None:
        """Tell every connected browser a new run started (protocol: hello on an open connection = clear and start over)."""
        for ws, factory in list(self.clients.items()):
            await self.send(ws, self.hello(factory))
        await self.publish([self.sim.state()])

    def hello(self, factory: MessageFactory) -> dict[str, Any]:
        return factory.make("hello", {"protocolVersion": PROTOCOL_VERSION, "runId": self.run_id, "profile": PROFILE,
                                      "layoutId": self.sim.layout["id"], "nightId": self.sim.night_id},
                            f"connected · protocol v{PROTOCOL_VERSION}")

    async def send(self, ws: WebSocket, message: dict[str, Any]) -> None:
        try:
            await ws.send_json(message)
        except Exception:   # the browser went away mid-send
            self.clients.pop(ws, None)

    async def publish(self, outs: list[Out]) -> None:
        for o in outs:
            if o.type == "log.event":
                self.history.add_event(self.run_id, o.payload)
            for ws, factory in list(self.clients.items()):
                await self.send(ws, factory.make(o.type, o.payload, o.summary, frm=o.frm, to=o.to))

    async def run(self) -> None:
        interval = TICK_S / self.speedup
        while True:
            started = time.perf_counter()
            await self.publish(self.sim.advance())
            await asyncio.sleep(max(0.0, interval - (time.perf_counter() - started)))


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    runtime = Runtime()
    app.state.runtime = runtime
    task = asyncio.create_task(runtime.run())
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        runtime.history.close()


app = FastAPI(title="NoctisGuard backend", version="0.2.0", lifespan=lifespan)


def _rt() -> Runtime:
    # Created in lifespan; created lazily (without the tick loop) if the app runs without lifespan, e.g. TestClient(app).
    if not hasattr(app.state, "runtime"):
        app.state.runtime = Runtime()
    return app.state.runtime


@app.get("/dev", include_in_schema=False)
def dev_console() -> FileResponse:
    """Developer console: watch the backend work without the real front end (not the product UI)."""
    return FileResponse(APP_DIR / "static" / "console.html")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/profile")
def profile() -> dict[str, Any]:
    return PROFILE


@app.get("/api/layouts")
def layouts() -> list[dict[str, Any]]:
    # Read on each request: contracts/layouts.json is the single source of truth, never copied.
    result = _load_json(CONTRACTS_DIR / "layouts.json")
    for layout in result:
        revision, pins = _rt().history.beacons(layout["id"])
        layout["beaconsRevision"] = revision
        if pins is not None:
            layout["beacons"] = pins
    return result


@app.get("/api/nights")
def nights() -> list[dict[str, Any]]:
    sim = _rt().sim
    out = []
    for sid in available_nights():
        night = load_night(sid)
        entry: dict[str, Any] = {"subjectId": sid, "epochs": len(night["epochs"]), "startClock": night["startClock"],
                                 "isDemo": sid in sim.moments, "current": sid == sim.night_id}
        m = sim.moments.get(sid)
        if m:   # the checked moments control.jump goes to (person gets up right after the epoch)
            entry["moments"] = {"deep": {"epoch": m["deepEpoch"], "clock": m["deepClock"]},
                                "awake": {"epoch": m["awakeEpoch"], "clock": m["awakeClock"]}}
        out.append(entry)
    return out


@app.get("/api/metrics")
def metrics() -> dict[str, Any]:
    path = DATA_DIR / "metrics.json"
    return _load_json(path) if path.exists() else {"source": "none"}


@app.get("/api/history")
def history(run: str | None = None) -> dict[str, Any]:
    return _rt().history.events(run)


@app.get("/api/timeline")
def timeline(run: str | None = None):
    rt = _rt()
    if run and run != rt.run_id:
        raise HTTPException(409, "run changed")
    sim, run_id = rt.sim, rt.run_id
    epochs = list(sim.sent)
    samples = sim.model.predict_many(epochs)
    if run_id != rt.run_id:
        raise HTTPException(409, "run changed")
    return {"runId": run_id, "samples": [{**sim.watch.sensor_payload(e), **p, **({"psgStage":e["psgStage"]} if "psgStage" in e else {})} for e,p in zip(epochs,samples)]}

@app.post("/api/reset")
async def reset() -> dict[str, str]:
    rt = _rt()
    rt.new_run()
    await rt.announce_new_run()
    return {"runId": rt.run_id}


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket) -> None:
    await ws.accept()
    rt = _rt()
    factory = MessageFactory(clock=lambda: rt.sim.clock())
    await ws.send_json(rt.hello(factory))
    state = rt.sim.state()
    await ws.send_json(factory.make(state.type, state.payload, state.summary, frm=state.frm, to=state.to))
    rt.clients[ws] = factory
    try:
        while True:
            raw = await ws.receive_text()
            try:
                incoming = Envelope.model_validate(json.loads(raw))
            except (json.JSONDecodeError, ValidationError) as exc:
                await rt.send(ws, factory.ack("invalid", ok=False, error=f"bad message: {exc.__class__.__name__}"))
                continue
            if incoming.type not in CLIENT_TYPES:
                await rt.send(ws, factory.ack(incoming.type, ok=False, error="unknown message type"))
                continue
            if incoming.type == "control.night":   # a new run on another night (handled here: it replaces the simulation)
                try:
                    rt.new_run(str(incoming.payload["subjectId"]))
                except (KeyError, ValueError) as exc:
                    await rt.send(ws, factory.ack(incoming.type, ok=False, error=str(exc) or exc.__class__.__name__))
                    continue
                await rt.send(ws, factory.ack(incoming.type))
                await rt.announce_new_run()
                continue
            try:
                if incoming.type in ("control.beacons", "control.beacons_reset"):
                    rt.set_beacons(incoming.payload, incoming.type.endswith("_reset"))
                    outs = [rt.sim.state()]
                else:
                    outs = rt.sim.control(incoming.type, incoming.payload)
                    if incoming.type == "control.layout":
                        rt.apply_saved_beacons()
                        outs.append(rt.sim.state())
            except (KeyError, TypeError, ValueError) as exc:
                await rt.send(ws, factory.ack(incoming.type, ok=False, error=str(exc) or exc.__class__.__name__))
                continue
            await rt.send(ws, factory.ack(incoming.type))
            await rt.publish(outs)
    except WebSocketDisconnect:
        pass
    finally:
        rt.clients.pop(ws, None)
