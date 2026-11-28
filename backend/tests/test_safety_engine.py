"""Safety engine: the 3 tests from PLAN.md §11.1."""
from app.watch_side.safety_engine import SafetyEngine

# Same shapes as contracts/layouts.json: stairs top edge at y=6.6 (guide 3.0, wake 2.0),
# kitchen bottom edge at y=1.5 (guide 2.0, wake 1.0).
STAIRS = {"id": "stairs", "name": "Stairs", "kind": "danger", "category": "stairs",
          "x": 5.0, "y": 6.6, "w": 2.0, "h": 1.4, "guideAt": 3.0, "wakeAt": 2.0}
KITCHEN = {"id": "kitchen", "name": "Kitchen Stove", "kind": "danger", "category": "kitchen",
           "x": 10.0, "y": 0.3, "w": 1.7, "h": 1.2, "guideAt": 2.0, "wakeAt": 1.0}


def commands(effects):
    return [e.payload["command"] for e in effects if e.type == "watch.command"]


def logs(effects):
    return [e.payload["type"] for e in effects if e.type == "log.event"]


def walk(engine, zones, points, active=True):
    """Step through points 1 s apart; return (levels, all effects)."""
    levels, effects = [], []
    for t, p in enumerate(points):
        effects += engine.step(p, zones, active=active, now=float(t), clock="00:10:00")
        levels.append(engine.level)
    return levels, effects


def test_right_level_at_each_threshold():
    # Stairs (3.0 / 2.0): walking down the hallway at x=6 toward the stairs' top edge at y=6.6
    eng = SafetyEngine()
    eng.start_episode("ep1")
    levels, effects = walk(eng, [STAIRS], [(6.0, 3.0), (6.0, 3.7), (6.0, 4.7), (6.0, 6.7)])
    assert levels == ["safe", "guide", "wake", "breach"]          # distances 3.6, 2.9, 1.9, 0
    assert commands(effects)[:2] == ["PATH_LIGHT", "SPEAK"]
    assert "VIBRATE" in commands(effects) and "SHOW_PROMPT" in commands(effects)
    assert logs(effects) == ["guide_voice", "wake_prompt", "breach", "caregiver_alerted"]

    # Kitchen (2.0 / 1.0): approaching its bottom edge at y=1.5 from below
    eng = SafetyEngine()
    eng.start_episode("ep1")
    levels, _ = walk(eng, [KITCHEN], [(10.5, 3.7), (10.5, 3.4), (10.5, 2.4), (10.5, 1.0)])
    assert levels == ["safe", "guide", "wake", "breach"]          # distances 2.2, 1.9, 0.9, 0


def test_caregiver_alert_fires_once_per_episode():
    eng = SafetyEngine()
    eng.start_episode("ep1")
    # Reach the stairs, then jiggle in and out of the zone edge for a while.
    path = [(6.0, 4.0), (6.0, 6.7)] + [(6.0, 6.7), (6.0, 6.5), (6.0, 6.8), (6.0, 6.2)] * 10
    _, effects = walk(eng, [STAIRS], path)
    assert sum(e.type == "caregiver.alert" for e in effects) == 1
    assert logs(effects).count("caregiver_alerted") == 1

    # A new episode can alert again.
    eng.end_episode("00:20:00")
    eng.start_episode("ep2")
    _, effects = walk(eng, [STAIRS], [(6.0, 3.0), (6.0, 7.0)])
    assert sum(e.type == "caregiver.alert" for e in effects) == 1


def test_inactive_produces_no_effects():
    eng = SafetyEngine()
    # Not armed / awake trip: walking straight into the stairs does nothing at all.
    levels, effects = walk(eng, [STAIRS, KITCHEN], [(6.0, 3.0), (6.0, 4.5), (6.0, 6.0), (6.0, 7.0)], active=False)
    assert effects == []
    assert levels == ["safe"] * 4
    assert eng.distance == 0.0 and eng.nearest["id"] == "stairs"   # distance is still reported for the UI
