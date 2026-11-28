"""Smoke test: the whole backend over a real WebSocket (FastAPI TestClient), at 20Ã— speed. Plain script, not pytest.

Run from backend/:
    ../.venv/Scripts/python tests/smoke_ws.py            check deep_to_stairs + awake_trip (< 60 s)
    ../.venv/Scripts/python tests/smoke_ws.py --record   also re-record contracts/fixtures/*.json and fixtures/api/*.json

Fixture frame times ("t", ms) are in normal-speed time: one `state` message = one 100-ms tick.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

BACKEND = Path(__file__).resolve().parents[1]
FIXTURES = BACKEND.parent / "contracts" / "fixtures"
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("NOCTIS_SIM_SPEEDUP", "20")
os.environ["NOCTIS_HISTORY_DB"] = str(Path(tempfile.mkdtemp(prefix="noctis-smoke-")) / "history.sqlite")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.schemas import SERVER_TYPES  # noqa: E402

ENVELOPE = {"type", "from", "to", "clock", "seq", "summary", "payload"}
EPISODE_LOGS = {"left_bed", "suspected_episode", "awake_trip", "guide_voice", "wake_prompt", "breach",
                "caregiver_alerted", "returned_to_bed", "awake_confirmed", "paused"}
TIMEOUT_S = 60


class Session:
    """Reads one WebSocket connection, checks every envelope, and records frames with normal-speed times."""

    def __init__(self, ws: Any) -> None:
        self.ws = ws
        self.last_seq = 0
        self.ticks = 0
        self.frames: list[dict[str, Any]] = []
        self.recording = False
        self._t0_ticks = 0

    def start(self) -> None:
        self.frames, self.recording, self._t0_ticks = [], True, self.ticks

    def recv(self) -> dict[str, Any]:
        m = self.ws.receive_json()
        assert ENVELOPE <= m.keys(), f"missing envelope fields: {ENVELOPE - m.keys()} in {m}"
        assert m["type"] in SERVER_TYPES, f"type not in the protocol: {m['type']}"
        assert m["seq"] == self.last_seq + 1, f"seq jumped from {self.last_seq} to {m['seq']}"
        self.last_seq = m["seq"]
        if self.recording:
            self.frames.append({"t": (self.ticks - self._t0_ticks) * 100, "msg": m})
        if m["type"] == "state":
            self.ticks += 1
        return m

    def send(self, msg_type: str, payload: dict[str, Any], frm: str = "ui") -> None:
        self.ws.send_json({"type": msg_type, "from": frm, "to": "server", "clock": "", "seq": 0, "summary": "", "payload": payload})

    def until(self, done, what: str) -> None:
        deadline = time.time() + TIMEOUT_S
        while True:
            if done(self.recv()):
                return
            assert time.time() < deadline, f"timed out waiting for {what}"

    def scenario(self, name: str) -> list[dict[str, Any]]:
        """Run a scenario; return the messages it produced (recorded frames if recording)."""
        start = len(self.frames) if self.recording else 0
        if not self.recording:
            self.start()
        self.send("control.scenario", {"name": name})
        seen = {"on": False}

        def finished(m: dict[str, Any]) -> bool:
            if m["type"] == "state":
                if m["payload"]["scenario"]:
                    seen["on"] = True
                elif seen["on"]:
                    return True
            return False

        self.until(finished, f"scenario {name} to finish")
        # Messages still queued from before the request don't belong to this scenario: start at the server's ack.
        frames = self.frames[start:]
        k = next(i for i, f in enumerate(frames)
                 if f["msg"]["type"] == "ack" and f["msg"]["payload"]["for"] == "control.scenario")
        t0 = frames[k]["t"]
        self.frames = self.frames[:start] + [{"t": f["t"] - t0, "msg": f["msg"]} for f in frames[k:]]
        return [f["msg"] for f in self.frames[start:]]


def logs_of(msgs: list[dict[str, Any]]) -> list[str]:
    return [m["payload"]["type"] for m in msgs if m["type"] == "log.event" and m["payload"]["type"] in EPISODE_LOGS]


def first(msgs: list[dict[str, Any]], pred) -> int:
    return next((i for i, m in enumerate(msgs) if pred(m)), -1)


def check_deep_to_stairs(msgs: list[dict[str, Any]], danger: str = "Stairs") -> None:
    logs = logs_of(msgs)
    assert logs == ["left_bed", "suspected_episode", "guide_voice", "wake_prompt", "breach", "caregiver_alerted"], logs
    speak = first(msgs, lambda m: m["type"] == "watch.command" and m["payload"]["command"] == "SPEAK")
    vibrate = first(msgs, lambda m: m["type"] == "watch.command" and m["payload"]["command"] == "VIBRATE")
    prompt = first(msgs, lambda m: m["type"] == "watch.command" and m["payload"]["command"] == "SHOW_PROMPT" and m["payload"]["open"])
    alert = first(msgs, lambda m: m["type"] == "caregiver.alert")
    assert -1 < speak < vibrate < alert and speak < prompt < alert, (speak, vibrate, prompt, alert)
    assert msgs[alert]["payload"]["zoneName"] == danger, msgs[alert]["payload"]
    assert sum(m["type"] == "caregiver.alert" for m in msgs) == 1


def check_awake_trip(msgs: list[dict[str, Any]]) -> None:
    logs = logs_of(msgs)
    assert "awake_trip" in logs and "suspected_episode" not in logs, logs
    assert not any(m["type"] == "watch.command" and m["payload"]["command"] == "SPEAK" for m in msgs), "SPEAK during an awake trip"
    assert not any(m["type"] == "caregiver.alert" for m in msgs), "caregiver alert during an awake trip"


def check_pause_freezes() -> None:
    """B8 (issue #5 C4), checked synchronously on the Simulation itself (no WebSocket timing races):
    pausing mid-walk freezes everything; a drag while paused moves the person and the distance but fires nothing;
    after play the scenario finishes with the full chain."""
    from app.main import PROFILE
    from app.sim_loop import Simulation

    sim = Simulation(PROFILE)
    sim.control("control.scenario", {"name": "deep_to_stairs"})
    outs: list[Any] = []
    for _ in range(3000):   # walk until out of bed in the hallway, before any intervention
        outs += sim.advance()
        if not sim.gate.in_bed and sim.watch.pos[0] > 4.0:
            break
    before = [o.payload["type"] for o in outs if o.type == "log.event"]
    assert before[-2:] == ["left_bed", "suspected_episode"] and sim.engine.level == "safe", (before, sim.engine.level)

    sim.control("control.replay", {"action": "pause"})
    snap = (sim.watch.pos, sim.engine.level, sim.clock(), sim.walk_t, sim.watch.next_index)
    frozen = [o for _ in range(50) for o in sim.advance()]          # 5 s of ticks
    assert (sim.watch.pos, sim.engine.level, sim.clock(), sim.walk_t, sim.watch.next_index) == snap, "something moved while paused"
    assert all(o.type == "state" for o in frozen), {o.type for o in frozen}

    from app.watch_side.safety_engine import display_zone
    target = sim.layout["routes"]["to_danger"][4]
    sim.watch.pos = tuple(target)  # set up a known walkable drag origin
    sim.control("control.move", {"x": target[0], "y": target[1]})                # drag while paused
    after_drag = [o for _ in range(10) for o in sim.advance()]
    st = after_drag[-1].payload
    assert st["truePos"] == {"x": round(target[0],2), "y": round(target[1],2)}
    assert abs(st["distance"] - display_zone(tuple(st["estPos"].values()),sim.layout["zones"])[1]) < .03
    assert all(o.type == "state" for o in after_drag) and st["level"] == "safe", "a drag while paused fired something"

    sim.control("control.replay", {"action": "play"})
    sim.control("control.scenario", {"name": "deep_to_stairs"})      # the drag cancelled the scenario; run it again
    outs = []
    started = False
    for _ in range(4000):
        outs += sim.advance()
        started = started or sim.scenario is not None
        if started and sim.scenario is None:
            break
    logs = [o.payload["type"] for o in outs if o.type == "log.event" and o.payload["type"] in EPISODE_LOGS]
    assert logs[-4:] == ["guide_voice", "wake_prompt", "breach", "caregiver_alerted"], logs

    # Pause mid-walk, then play: the same walk continues and finishes.
    sim.control("control.scenario", {"name": "redirect_works"})
    for _ in range(3000):
        sim.advance()
        if not sim.gate.in_bed and sim.watch.pos[0] > 4.0:
            break
    sim.control("control.replay", {"action": "pause"})
    pos = sim.watch.pos
    for _ in range(30):
        sim.advance()
    assert sim.watch.pos == pos and sim.scenario is not None
    sim.control("control.replay", {"action": "play"})
    outs = []
    for _ in range(4000):
        outs += sim.advance()
        if sim.scenario is None:
            break
    logs = [o.payload["type"] for o in outs if o.type == "log.event" and o.payload["type"] in EPISODE_LOGS]
    assert logs[-1] == "returned_to_bed", logs
    print("ok replay pause freezes everything (5 s paused mid-walk); drag while paused -> distance "
          f"{st['distance']} m, no events; play resumes the same walk")


def check_integration_edges() -> None:
    """Regression checks for shared geometry, atomic pins, reconnect and causal preprocessing."""
    import copy
    import numpy as np
    import pandas as pd
    from unittest.mock import patch
    from app.main import Runtime, PROFILE
    from app.sim_loop import Simulation
    from app.watch_side.collision import move_person
    from pipeline import p1_epochs

    rt = Runtime()
    try:
        original = copy.deepcopy(rt.sim.layout["beacons"])
        payload = {"layoutId": "house", "baseRevision": 0, "beacons": original}
        rt.set_beacons(payload)
        assert rt.sim.beacons_revision == 1
        for bad in [payload, {**payload, "baseRevision": 1, "beacons": original[:2]},
                    {**payload, "baseRevision": 1, "beacons": [{**b, "y": 1} for b in original]},
                    {**payload, "baseRevision": 1, "beacons": [{**original[0], "x": float("nan")}, *original[1:]]}]:
            try:
                rt.set_beacons(bad)
                raise AssertionError("invalid/stale pins accepted")
            except ValueError:
                assert rt.sim.beacons_revision == 1 and rt.sim.layout["beacons"] == original
        before = rt.run_id
        rt.new_run()
        assert rt.run_id != before and rt.sim.beacons_revision == 1
        assert rt.sim.layout["beacons"] == original
        assert len(rt.sim.radio.beacons) == len(original)
    finally:
        rt.history.close()

    for layout_id in ("house", "flat"):
        sim = Simulation(PROFILE, layout_id=layout_id)
        radius = sim.layout["avatarRadiusM"]
        # Long drags cannot tunnel through any furniture/wall from either axis.
        for b in sim.layout["solids"]:
            for axis, size in (("x", "w"), ("y", "h")):
                other, other_size = ("y", "h") if axis == "x" else ("x", "w")
                start = {axis: b[axis]-radius-.1, other: b[other]+b[other_size]/2}
                end = {**start, axis: b[axis]+b[size]+radius+.1}
                isolated = {**sim.layout, "solids": [b]}
                result = move_person((start["x"],start["y"]), (end["x"],end["y"]), isolated)
                assert result[0 if axis == "x" else 1] <= b[axis]-radius+1e-5, b["id"]
        # The full route passes doorways and avoids every expanded obstacle.
        sim.control("control.scenario", {"name":"deep_to_stairs"})
        for _ in range(4000):
            sim.advance()
            x,y = sim.watch.pos
            assert not any(b["x"]-radius+1e-6 < x < b["x"]+b["w"]+radius-1e-6 and
                           b["y"]-radius+1e-6 < y < b["y"]+b["h"]+radius-1e-6 for b in sim.layout["solids"])
            if sim.scenario is None: break
        assert sim.engine.level == "breach"
        snapshot = sim.state().payload
        assert snapshot["episode"]["caregiverAlerted"] and snapshot["gate"]["stageBefore"] == "deep"
        sim.control("control.layout", {"id": "flat" if layout_id == "house" else "house"})
        assert sim.watch.pos == (sim.layout["start"]["x"],sim.layout["start"]["y"])
        sim.control("control.mode", {"mode":"off"})
        sim.control("control.scenario", {"name":"deep_to_stairs"})
        for _ in range(4000):
            outs = sim.advance()
            assert not any(o.type in ("watch.command", "caregiver.alert") for o in outs)
            if sim.scenario is None: break

    # Changing later raw observations must not change earlier feature summaries.
    times = np.arange(360*30, dtype=float)
    keep = ~((times >= 3000) & (times < 3060))
    raw = {"labels":pd.DataFrame({"t":times[::30],"stage":np.full(360,3)}),
           "hr":pd.DataFrame({"t":times[keep],"bpm":60+np.sin(times[keep])}),
           "motion":pd.DataFrame({"t":times[keep],"x":np.sin(times[keep])*.01,"y":np.zeros(sum(keep)),"z":np.ones(sum(keep))}),
           "steps":pd.DataFrame({"t":times[::30],"count":np.zeros(360)})}
    with patch.object(p1_epochs, "read_subject", return_value=raw):
        first,_ = p1_epochs.summarize("synthetic")
    changed = copy.deepcopy(raw)
    changed["hr"].loc[changed["hr"].t >= 3060, "bpm"] = 120
    changed["motion"].loc[changed["motion"].t >= 3060, "x"] = 5
    with patch.object(p1_epochs, "read_subject", return_value=changed):
        second,_ = p1_epochs.summarize("synthetic")
    assert first is not None and second is not None
    pd.testing.assert_frame_equal(first[first.t < 3060], second[second.t < 3060])
    print("ok atomic/revisioned sensors, reset persistence, swept collisions/doorways, Off mode, causal raw preprocessing")


def check_jump_then_walk_by_hand() -> None:
    """B9: control.jump → a checked moment at 1×, then the person is walked by hand (control.move every tick, as arrow
    keys / dragging would). Deep-sleep moment → full chain; awake moment → awake trip, nothing fires. Synchronous."""
    from app.main import PROFILE
    from app.sim_loop import Simulation

    path = Simulation(PROFILE).layout["routes"]["to_danger"]
    steps = []
    for (ax, ay), (bx, by) in zip(path, path[1:]):
        n = max(1, round(((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5 / 0.05))   # 0.05 m per tick = 0.5 m/s
        steps += [(ax + (bx - ax) * i / n, ay + (by - ay) * i / n) for i in range(1, n + 1)]

    def walk(sim: Simulation) -> list[Any]:
        outs: list[Any] = []
        for x, y in steps + [steps[-1]] * 30:      # walk, then stand at the stairs for 3 s
            outs += sim.control("control.move", {"x": x, "y": y})
            outs += sim.advance()
        return outs

    sim = Simulation(PROFILE)
    sim.control("control.jump", {"moment": "deep"})
    st = sim.state().payload
    assert st["replay"]["speed"] == 1.0 and st["replay"]["playing"] and st["gate"]["armed"] and st["gate"]["inBed"], st["replay"]
    assert st["replay"]["epoch"] == sim.moment("deepEpoch") and st["latestPrediction"]["trueStage"] == "deep", st["replay"]
    outs = walk(sim)
    logs = [o.payload["type"] for o in outs if o.type == "log.event" and o.payload["type"] in EPISODE_LOGS]
    assert logs == ["left_bed", "suspected_episode", "guide_voice", "wake_prompt", "breach", "caregiver_alerted"], logs

    sim.control("control.jump", {"moment": "awake"})
    assert sim.state().payload["latestPrediction"]["trueStage"] == "wake"
    outs = walk(sim)
    logs = [o.payload["type"] for o in outs if o.type == "log.event" and o.payload["type"] in EPISODE_LOGS]
    assert logs == ["left_bed", "awake_trip"], logs
    assert not any(o.type == "watch.command" and o.payload["command"] == "SPEAK" for o in outs)
    assert not any(o.type == "caregiver.alert" for o in outs)

    try:
        sim.control("control.jump", {"moment": "lunch"})
        raise AssertionError("unknown moment was accepted")
    except ValueError:
        pass
    sim.control("control.scenario", {"name": "deep_to_stairs"})
    assert sim.replay_speed == 60.0, "a scenario after a jump must restore the 60x replay"
    print("ok jump + walk by hand: deep moment -> full chain; awake moment -> awake trip, nothing fires; speed 1x after jump")


def write_fixture(name: str, frames: list[dict[str, Any]]) -> None:
    text = "[\n" + ",\n".join(json.dumps(f, separators=(",", ":"), ensure_ascii=False) for f in frames) + "\n]\n"
    (FIXTURES / name).write_text(text, encoding="utf-8", newline="\n")
    print(f"  recorded {name}: {len(frames)} frames, {frames[-1]['t'] / 1000:.1f} s")


def write_api(name: str, obj: Any) -> None:
    (FIXTURES / "api" / name).write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--record", action="store_true", help="overwrite contracts/fixtures with real recordings")
    args = parser.parse_args()
    started = time.time()
    check_integration_edges()

    with TestClient(app) as client:
        reset = client.post("/api/reset").json()
        with client.websocket_connect("/ws") as ws:
            s = Session(ws)
            s.start()   # night_start: connect â†’ play â†’ auto-arm
            assert s.recv()["type"] == "hello"
            s.send("control.replay", {"action": "play"})
            armed = {"epoch": None}

            def armed_and_four_more(m: dict[str, Any]) -> bool:
                if m["type"] == "log.event" and m["payload"]["type"] == "auto_armed":
                    armed["epoch"] = s.ticks
                return armed["epoch"] is not None and m["type"] == "watch.epoch" and \
                    sum(f["msg"]["type"] == "watch.epoch" for f in s.frames) >= 46
            s.until(armed_and_four_more, "auto-arm during normal play")
            # Keep hello + the first state at t=0, then start the timeline at the server's ack for "play"
            # (the idle ticks before the server handled "play" are dropped).
            k = next(i for i, f in enumerate(s.frames) if f["msg"]["type"] == "ack" and f["msg"]["payload"]["for"] == "control.replay")
            t0 = s.frames[k]["t"]
            night_start = [{"t": 0, "msg": f["msg"]} for f in s.frames[:2]] + [{"t": f["t"] - t0, "msg": f["msg"]} for f in s.frames[k:]]
            print(f"ok night_start: auto-armed while playing ({sum(f['msg']['type'] == 'watch.epoch' for f in night_start)} epochs)")

            s.start(); msgs = s.scenario("deep_to_stairs"); check_deep_to_stairs(msgs); deep = list(s.frames)
            print("ok deep_to_stairs:", logs_of(msgs))
            s.start(); msgs = s.scenario("awake_trip"); check_awake_trip(msgs); awake = list(s.frames)
            print("ok awake_trip:", logs_of(msgs))

            history = client.get("/api/history").json()
            types = [e["type"] for e in history["events"]]
            assert history["runId"] == reset["runId"] and "caregiver_alerted" in types and "awake_trip" in types, types
            assert all({"id", "type", "clock"} <= e.keys() for e in history["events"])
            print(f"ok /api/history: {len(types)} events in {history['runId']}")

            # B8 (issue #5 C4): pausing the replay freezes the whole simulation.
            # Over the WebSocket: "pause" is accepted and reported in state.
            s.recording = False
            s.send("control.replay", {"action": "pause"})
            s.until(lambda m: m["type"] == "ack" and m["payload"]["for"] == "control.replay" and m["payload"]["ok"], "ack for pause")
            s.until(lambda m: m["type"] == "state" and not m["payload"]["replay"]["playing"], "state with playing = false")
            s.send("control.replay", {"action": "play"})
            check_pause_freezes()
            check_jump_then_walk_by_hand()
            nights = client.get("/api/nights").json()
            cur = next(n for n in nights if n["current"])
            assert set(cur["moments"]) == {"deep", "awake"} and cur["moments"]["deep"]["clock"], cur
            s.send("control.jump", {"moment": "deep"})
            s.until(lambda m: m["type"] == "ack" and m["payload"]["for"] == "control.jump" and m["payload"]["ok"], "ack for control.jump")
            print("ok /api/nights moments:", cur["moments"])

            if args.record:
                print("recording fixtures:")
                s.start(); msgs = s.scenario("redirect_works")
                assert logs_of(msgs)[-1] == "returned_to_bed", logs_of(msgs)
                redirect = list(s.frames)
                s.start(); s.send("control.layout", {"id": "flat"})
                s.scenario("deep_to_stairs"); check_deep_to_stairs([f["msg"] for f in s.frames], danger="Balcony Door")
                flat = list(s.frames)
                s.start(); msgs = s.scenario("awake_trip"); check_awake_trip(msgs)
                flat_awake = list(s.frames)
                s.start(); msgs = s.scenario("redirect_works")
                assert logs_of(msgs)[-1] == "returned_to_bed"
                flat_redirect = list(s.frames)
                from app.sim_loop import Simulation
                from app.main import PROFILE
                from app.schemas import MessageFactory
                flat_initial = Simulation(PROFILE, layout_id="flat").state()
                flat_start = [{"t":0,"msg":MessageFactory(clock=lambda: "23:00:00").make(flat_initial.type,flat_initial.payload,flat_initial.summary)}]
                flat_sim = Simulation(PROFILE, layout_id="flat")
                flat_sim.control("control.scenario", {"name":"deep_to_stairs"})
                for _ in range(4000):
                    flat_sim.advance()
                    if flat_sim.engine.prompt_open: break
                factory = MessageFactory(clock=flat_sim.clock)
                flat_ack = [{"t":0,"msg":factory.make(o.type,o.payload,o.summary,frm=o.frm,to=o.to)} for o in
                            flat_sim.control("watch.ack_awake", {}) + [flat_sim.state()]]
                s.send("control.layout", {"id": "house"})
                s.recording = False
                s.send("control.scenario", {"name": "deep_to_stairs"})
                s.until(lambda m: m["type"] == "state" and m["payload"]["promptOpen"] and m["payload"]["layoutId"] == "house"
                        and (m["payload"]["scenario"] or {}).get("name") == "deep_to_stairs", "the wake prompt in the house scenario")
                s.start(); s.send("watch.ack_awake", {}, frm="watch")
                s.until(lambda m: m["type"] == "ack" and m["payload"]["for"] == "watch.ack_awake", "the ack for 'I'm awake'")
                s.frames, s._t0_ticks = [{"t": 0, "msg": s.frames[-1]["msg"]}], s.ticks   # start the fixture at the ack
                s.until(lambda m: m["type"] == "state" and s.ticks - s._t0_ticks >= 5, "5 ticks after the ack")
                ack = list(s.frames)
                assert "awake_confirmed" in logs_of([f["msg"] for f in ack]), logs_of([f["msg"] for f in ack])
                for name, frames in [("night_start.json", night_start), ("deep_to_stairs.json", deep),
                                     ("awake_trip.json", awake), ("redirect_works.json", redirect),
                                     ("flat_balcony.json", flat), ("ack_awake.json", ack)]:
                    write_fixture(name, frames)
                for name, frames in [("flat_awake.json",flat_awake),("flat_redirect.json",flat_redirect),("flat_start.json",flat_start),("flat_ack.json",flat_ack)]:
                    write_fixture(name, frames)
                write_api("health.json", client.get("/api/health").json())
                write_api("profile.json", client.get("/api/profile").json())
                write_api("nights.json", client.get("/api/nights").json())
                write_api("metrics.json", client.get("/api/metrics").json())
                write_api("history.json", client.get("/api/history").json())
                write_api("reset.json", reset)
                print("  recorded api/*.json")

            # B7: switch to another recorded night (a new run), and the full chain works there too.
            other = next(n["subjectId"] for n in client.get("/api/nights").json() if not n["current"])
            got: dict[str, Any] = {}

            def keep(kind: str):
                def check(m: dict[str, Any]) -> bool:
                    if m["type"] == kind:
                        got[kind] = m
                        return True
                    return False
                return check
            s.recording = False
            s.send("control.night", {"subjectId": other})
            s.until(lambda m: m["type"] == "ack" and m["payload"]["for"] == "control.night" and m["payload"]["ok"], "ack for control.night")
            s.until(keep("hello"), "hello for the new run")
            s.until(keep("state"), "state for the new run")
            assert got["hello"]["payload"]["nightId"] == other, got["hello"]["payload"]
            replay = got["state"]["payload"]["replay"]
            assert replay["nightId"] == other and replay["epoch"] == 0 and not replay["playing"], replay
            assert next(n for n in client.get("/api/nights").json() if n["current"])["subjectId"] == other
            msgs = s.scenario("deep_to_stairs")
            check_deep_to_stairs(msgs)
            s.send("control.night", {"subjectId": "no-such-night"})
            s.until(lambda m: m["type"] == "ack" and m["payload"]["for"] == "control.night" and got.update(bad=m) is None,
                    "ack for the unknown night")
            assert got["bad"]["payload"]["ok"] is False and "unknown night" in got["bad"]["payload"]["error"], got["bad"]["payload"]
            print(f"ok night switch to {other}: new run {got['hello']['payload']['runId']}, deep_to_stairs:", logs_of(msgs))

    print(f"SMOKE OK in {time.time() - started:.1f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
