"""Shared helpers for the training pipeline (p2, p3)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

from app.watch_side.sleepcore.features import CLASSES, FEATURE_COLUMNS, STAGE_TO_CLASS, build_features

BACKEND = Path(__file__).resolve().parents[1]
EPOCHS_DIR = BACKEND / "data" / "epochs"
DATA_DIR = BACKEND / "data"
SEED = 0


def load_subjects() -> dict[str, pd.DataFrame]:
    files = sorted(EPOCHS_DIR.glob("*.csv"))
    if not files:
        raise SystemExit("No epoch CSVs found. Run: python -m pipeline.p1_epochs")
    return {f.stem: pd.read_csv(f) for f in files}


def dataset(subjects: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
    """Features (per subject, so windows never cross nights), class labels, and subject ids as groups."""
    xs, ys, gs = [], [], []
    for sid, df in subjects.items():
        xs.append(build_features(df))
        ys.append(df["stage"].map(STAGE_TO_CLASS).to_numpy())
        gs.append(np.full(len(df), sid))
    return pd.concat(xs, ignore_index=True)[FEATURE_COLUMNS], np.concatenate(ys), np.concatenate(gs)


def new_model() -> HistGradientBoostingClassifier:
    # Fixed settings, no tuning (nothing is tuned on test or demo subjects).
    return HistGradientBoostingClassifier(class_weight="balanced", max_iter=300, learning_rate=0.05,
                                          max_leaf_nodes=31, l2_regularization=1.0, random_state=SEED)


__all__ = ["CLASSES", "DATA_DIR", "FEATURE_COLUMNS", "dataset", "load_subjects", "new_model"]
