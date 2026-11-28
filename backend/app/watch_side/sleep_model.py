"""Live sleep-stage prediction (runs on the watch in production).

predict(epochs_so_far) builds the trailing features (sleepcore/features.py, the same code used in training) from
every epoch the watch has sent so far and classifies the latest one. predict_many() does the same for a whole
stretch at once; it gives identical results because features never look ahead. It's used when the replay jumps.

If data/model.joblib is missing, the model falls back to an "oracle" that returns the lab-scored stage with
source "oracle", and the UI must say "Lab-scored stage (model pending)" (contracts/protocol.md §2).
"""
from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pandas as pd

from .sleepcore.features import FEATURE_COLUMNS, build_features

MODEL_FILE = Path(__file__).resolve().parents[2] / "data" / "model.joblib"
SENSOR_COLUMNS = ["t", "hrMean", "hrStd", "motionStd", "motionMeanAbsDiff", "steps"]
_ONE_HOT = {"wake": (1.0, 0.0, 0.0), "light": (0.0, 1.0, 0.0), "deep": (0.0, 0.0, 1.0)}


class SleepModel:
    def __init__(self, path: Path = MODEL_FILE) -> None:
        self._model = None
        if path.exists():
            import joblib
            bundle = joblib.load(path)
            assert bundle["features"] == FEATURE_COLUMNS, "model was trained with different features"
            self._model = bundle["model"]
            self.held_out: list[str] = bundle.get("heldOut", [])
        else:
            self.held_out = []

    @property
    def source(self) -> str:
        return "model" if self._model is not None else "oracle"

    def predict(self, epochs_so_far: Sequence[dict[str, Any]]) -> dict[str, Any]:
        """Prediction for the LAST epoch in the list (everything before it is the past)."""
        return self.predict_many(epochs_so_far, start=len(epochs_so_far) - 1)[0]

    def predict_many(self, epochs: Sequence[dict[str, Any]], start: int = 0) -> list[dict[str, Any]]:
        """Predictions for epochs[start:], each using only epochs up to itself."""
        if not epochs or start >= len(epochs):
            return []
        if self._model is None:
            return [self._oracle(e) for e in epochs[start:]]
        df = pd.DataFrame([{k: e[k] for k in SENSOR_COLUMNS} for e in epochs])
        feats = build_features(df).iloc[start:][FEATURE_COLUMNS]
        proba = pd.DataFrame(self._model.predict_proba(feats), columns=self._model.classes_)
        out = []
        for e, (_, row) in zip(epochs[start:], proba.iterrows()):
            stage = str(row.idxmax())
            out.append({"epoch": e["i"], "stage": stage, "pWake": round(float(row["wake"]), 3),
                        "pLight": round(float(row["light"]), 3), "pDeep": round(float(row["deep"]), 3),
                        "trueStage": e["trueStage"], "source": "model"})
        return out

    @staticmethod
    def _oracle(e: dict[str, Any]) -> dict[str, Any]:
        w, l, d = _ONE_HOT[e["trueStage"]]
        return {"epoch": e["i"], "stage": e["trueStage"], "pWake": w, "pLight": l, "pDeep": d,
                "trueStage": e["trueStage"], "source": "oracle"}
