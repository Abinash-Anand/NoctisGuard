"""Sleep gate: the 4 tests from PLAN.md §11.1."""
from app.watch_side.sleep_gate import SleepGate

CLOCK = "00:10:00"


def feed(gate, stages):
    """Add one prediction per stage name ('wake' | 'light' | 'deep'); return all log types."""
    out = []
    for s in stages:
        out += [log["type"] for log in gate.add_prediction(s, 0.7 if s == "deep" else 0.05, CLOCK).logs]
    return out


def get_up(gate, start=1000.0, seconds=3.0):
    """Leave the green zone and stay out for `seconds` (0.1-s ticks); return all log types."""
    out, t = [], start
    while t <= start + seconds:
        out += [log["type"] for log in gate.update_position(False, t, CLOCK).logs]
        t += 0.1
    return out


def test_steady_sleep_auto_arms():
    gate = SleepGate()
    feed(gate, ["wake"] * 5 + ["light"] * 14)                      # 19 epochs: the 10-min window isn't full yet
    assert not gate.armed
    assert feed(gate, ["light"]) == []                             # last 20 epochs: 15/20 = 75% asleep < 80%
    assert not gate.armed
    assert feed(gate, ["light"]) == ["auto_armed"]                 # last 20 epochs: 16/20 = 80% → armed
    assert gate.armed


def test_get_up_from_deep_sleep_is_suspected_episode():
    gate = SleepGate()
    feed(gate, ["light"] * 20 + ["deep"] * 6)
    assert gate.armed
    assert get_up(gate, seconds=1.5) == []                         # still inside the 2-s debounce
    assert get_up(gate, start=1001.6, seconds=1.0) == ["left_bed", "suspected_episode"]
    assert gate.decision == "suspected_episode" and gate.stage_before == "deep" and gate.active


def test_get_up_after_being_awake_is_awake_trip():
    gate = SleepGate()
    feed(gate, ["light"] * 20 + ["wake"] * 5)                      # 2.5 min awake right before getting up
    assert gate.armed
    assert get_up(gate) == ["left_bed", "awake_trip"]
    assert gate.decision == "awake_trip" and not gate.active


def test_wake_predictions_while_out_of_bed_do_not_disarm():
    gate = SleepGate()
    feed(gate, ["light"] * 20 + ["deep"] * 4)
    get_up(gate)
    assert gate.active
    assert feed(gate, ["wake"] * 30) == []                         # walking looks awake: ignored (frozen)
    assert gate.armed and gate.decision == "suspected_episode" and gate.active
    update = gate.update_position(True, 2000.0, CLOCK)             # back in a green zone
    assert update.episode_ended and gate.in_bed and gate.decision == "none"
