"""B4 — Train the final model, export the held-out demo nights, and find the two demo moments.

Run from backend/:  ../.venv/Scripts/python -m pipeline.p3_export

1. Rank nights that make good demos: long, clear deep sleep early, a real awake period later.
2. Hold out the top candidates; train the final model on everyone else → data/model.joblib.
3. For each held-out night, replay the model's predictions through the real SleepGate and find:
     deepEpoch  : getting up right after this epoch → suspected_episode, and the lab also scored deep sleep
     awakeEpoch : getting up right after this epoch → awake_trip, and the lab also scored the person awake
4. Export nights → data/nights/<id>.json and moments → data/demo_moments.json, with asserts.
"""
from __future__ import annotations

import copy
import datetime as dt
import json

import joblib
import numpy as np
import pandas as pd
import sklearn

from app.watch_side.sleep_gate import SleepGate
from app.watch_side.sleepcore.features import STAGE_TO_CLASS, build_features

from .common import CLASSES, DATA_DIR, FEATURE_COLUMNS, dataset, load_subjects, new_model

N_HELD_OUT = 3
MIN_DEMO_HOURS = 7.5
START_CLOCK = "23:00"


def demo_score(df: pd.DataFrame) -> float:
    """Higher = better demo night: deep sleep in the first third, and a real awake stretch after 2 h."""
    hours = len(df) * 30 / 3600
    if hours < MIN_DEMO_HOURS:
        return -1.0
    first_third = df.iloc[: len(df) // 3]
    deep_early = int((first_third.stage == 3).sum())
    later = (df.t > 2 * 3600) & (df.stage == 0)
    longest_wake = int(later.groupby((~later).cumsum()).sum().max())
    if deep_early < 60 or longest_wake < 5:
        return -1.0
    return deep_early + 10 * min(longest_wake, 10)


def gate_decisions(pred: np.ndarray, p_deep: np.ndarray) -> tuple[list[bool], list[str], int | None]:
    """Replay predictions through a fresh SleepGate (person in bed). For each epoch: armed?, and the decision
    the gate would make if the person got up right after it. Also returns the epoch where it auto-armed."""
    gate, armed, decisions, armed_at = SleepGate(), [], [], None
    for e, (s, p) in enumerate(zip(pred, p_deep)):
        logs = gate.add_prediction(str(s), float(p), "").logs
        if armed_at is None and any(log["type"] == "auto_armed" for log in logs):
            armed_at = e
        probe = copy.deepcopy(gate)
        probe.update_position(False, 0.0, "")
        probe.update_position(False, 3.0, "")
        armed.append(gate.armed)
        decisions.append(probe.decision)
    return armed, decisions, armed_at


def find_moments(df: pd.DataFrame, pred: np.ndarray, armed: list[bool], decisions: list[str],
                 armed_at: int | None) -> tuple[int | None, int | None]:
    true = df.stage.map(STAGE_TO_CLASS).to_numpy()
    n, deep_epoch, awake_epoch = len(df), None, None
    start = (armed_at or 0) + 10
    for e in range(max(start, 90), n // 2):          # ≥ 45 min in, first half of the night
        if (armed[e] and decisions[e] == "suspected_episode" and all(true[e - 2: e + 1] == "deep")
                and np.sum(pred[e - 4: e + 1] == "deep") >= 2):
            deep_epoch = e
            break
    if deep_epoch is not None:
        for e in range(deep_epoch + 120, n):         # at least an hour later
            if armed[e] and decisions[e] == "awake_trip" and all(true[e - 3: e + 1] == "wake"):
                awake_epoch = e
                break
    return deep_epoch, awake_epoch


def clock_at(t_seconds: float) -> str:
    base = dt.datetime(2000, 1, 1, *map(int, START_CLOCK.split(":")))
    return (base + dt.timedelta(seconds=float(t_seconds))).strftime("%H:%M:%S")


def export_night(sid: str, df: pd.DataFrame) -> dict:
    epochs = [{
        "i": i, "t": int(r.t),
        "hrMean": round(float(r.hrMean), 2), "hrStd": round(float(r.hrStd), 3),
        "motionStd": round(float(r.motionStd), 6), "motionMeanAbsDiff": round(float(r.motionMeanAbsDiff), 6),
        "steps": int(r.steps), "trueStage": STAGE_TO_CLASS[int(r.stage)],
        "psgStage": {0:"W",1:"N1",2:"N2",3:"N3",5:"REM"}[int(r.stage)],
    } for i, r in enumerate(df.itertuples(index=False))]
    return {"subjectId": sid, "epochSec": 30, "startClock": START_CLOCK, "epochs": epochs}


def main() -> int:
    subjects = load_subjects()
    ranked = sorted(subjects, key=lambda s: demo_score(subjects[s]), reverse=True)
    candidates = [s for s in ranked if demo_score(subjects[s]) > 0][:N_HELD_OUT]
    assert len(candidates) >= 2, f"need ≥ 2 demo candidates, found {candidates}"
    train_ids = [s for s in subjects if s not in candidates]
    print(f"held out for the demo: {candidates} · training the final model on {len(train_ids)} subjects")

    X, y, groups = dataset({s: subjects[s] for s in train_ids})
    assert not set(groups) & set(candidates), "demo subjects leaked into the training set"
    model = new_model().fit(X, y)
    assert list(model.classes_) == sorted(CLASSES), model.classes_

    nights_dir = DATA_DIR / "nights"
    nights_dir.mkdir(parents=True, exist_ok=True)
    for old in nights_dir.glob("*.json"):
        old.unlink()
    moments = []
    for sid in candidates:
        df = subjects[sid].reset_index(drop=True)
        feats = build_features(df)
        k = len(df) // 3   # trailing-only: features of a prefix == features of the whole night at the same rows
        assert np.allclose(build_features(df.iloc[:k]).to_numpy(), feats.iloc[:k].to_numpy()), "features look ahead"
        proba = pd.DataFrame(model.predict_proba(feats[FEATURE_COLUMNS]), columns=model.classes_)
        pred = proba.idxmax(axis=1).to_numpy()
        armed, decisions, armed_at = gate_decisions(pred, proba["deep"].to_numpy())
        deep_e, awake_e = find_moments(df, pred, armed, decisions, armed_at)
        acc = float(np.mean(pred == df.stage.map(STAGE_TO_CLASS).to_numpy()))
        print(f"{sid}: {len(df)} epochs, accuracy on this night {acc:.2f}, auto-armed at epoch {armed_at} "
              f"({clock_at(df.t[armed_at]) if armed_at is not None else '-'}), deep moment {deep_e}, awake moment {awake_e}")
        (nights_dir / f"{sid}.json").write_text(json.dumps(export_night(sid, df), separators=(",", ":")), encoding="utf-8")
        if deep_e is None or awake_e is None:
            continue
        # Re-check both moments with a fresh gate, exactly as the live system will see them.
        _, dec, _ = gate_decisions(pred[: deep_e + 1], proba["deep"].to_numpy()[: deep_e + 1])
        assert dec[deep_e] == "suspected_episode", (sid, deep_e, dec[deep_e])
        _, dec, _ = gate_decisions(pred[: awake_e + 1], proba["deep"].to_numpy()[: awake_e + 1])
        assert dec[awake_e] == "awake_trip", (sid, awake_e, dec[awake_e])
        moments.append({"subjectId": sid, "deepEpoch": int(deep_e), "awakeEpoch": int(awake_e),
                        "armedEpoch": int(armed_at), "deepClock": clock_at(df.t[deep_e]),
                        "awakeClock": clock_at(df.t[awake_e])})

    assert moments, "no demo night has both a deep-sleep and an awake moment"
    demo = {**moments[0], "others": moments[1:],
            "note": "The person gets up right after deepEpoch / awakeEpoch. Clocks are illustrative (night starts 23:00)."}
    (DATA_DIR / "demo_moments.json").write_text(json.dumps(demo, indent=2) + "\n", encoding="utf-8")
    joblib.dump({"model": model, "features": FEATURE_COLUMNS, "classes": list(model.classes_),
                 "trainedOn": sorted(train_ids), "heldOut": candidates, "sklearn": sklearn.__version__,
                 "preprocessing": "past-only-ffill-v1",
                 "createdAt": dt.datetime.now().isoformat(timespec="seconds")}, DATA_DIR / "model.joblib")
    print("demo_moments.json:", json.dumps(demo))
    print(f"model.joblib written ({len(train_ids)} training subjects, demo subjects excluded)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
