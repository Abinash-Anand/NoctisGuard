"""Features for the sleep model — the SAME code is used for training (pipeline/) and live (sleep_model.py).

Every feature uses only the current epoch and the past ("trailing" windows). A live watch can't see the future,
so a centered window would make the accuracy look better than it can be in real use.

Input: one row per 30-s epoch, in time order, with columns
    t (seconds since the night started), hrMean, hrStd, motionStd, motionMeanAbsDiff, steps
Output: a DataFrame with FEATURE_COLUMNS, same index and length as the input.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

MOVE_THRESHOLD_G = 0.01   # motionStd above this counts as "a movement" (sleepers sit around 0.001 g)
LOG_EPS = 1e-4

FEATURE_COLUMNS = [
    "hr", "hr_std", "motion", "motion_change", "steps",
    "motion_mean_5m", "motion_std_5m", "motion_max_5m", "change_mean_5m", "hr_mean_5m", "hr_std_5m",
    "motion_mean_10m", "motion_std_10m", "motion_max_10m", "change_mean_10m", "hr_mean_10m", "hr_std_10m",
    "hr_z_night", "hr_minus_10m", "min_since_move", "minutes",
]


def build_features(epochs: pd.DataFrame) -> pd.DataFrame:
    df = epochs.reset_index(drop=True)
    idx = pd.to_datetime(df["t"].to_numpy(), unit="s")
    motion = pd.Series(np.log10(df["motionStd"].to_numpy() + LOG_EPS), index=idx)
    change = pd.Series(np.log10(df["motionMeanAbsDiff"].to_numpy() + LOG_EPS), index=idx)
    hr = pd.Series(df["hrMean"].to_numpy(dtype=float), index=idx)

    out: dict[str, np.ndarray] = {
        "hr": hr.to_numpy(),
        "hr_std": df["hrStd"].to_numpy(dtype=float),
        "motion": motion.to_numpy(),
        "motion_change": change.to_numpy(),
        "steps": df["steps"].to_numpy(dtype=float),
    }
    # Trailing time windows (pandas time-based rolling looks back from each row; it never looks ahead).
    for label, window in (("5m", "300s"), ("10m", "600s")):
        m, c, h = motion.rolling(window), change.rolling(window), hr.rolling(window)
        out[f"motion_mean_{label}"] = m.mean().to_numpy()
        out[f"motion_std_{label}"] = m.std().fillna(0.0).to_numpy()
        out[f"motion_max_{label}"] = m.max().to_numpy()
        out[f"change_mean_{label}"] = c.mean().to_numpy()
        out[f"hr_mean_{label}"] = h.mean().to_numpy()
        out[f"hr_std_{label}"] = h.std().fillna(0.0).to_numpy()

    # Heart rate compared with this person's own night so far (expanding = everything up to now).
    mean_so_far = hr.expanding().mean()
    std_so_far = hr.expanding().std().fillna(0.0)
    out["hr_z_night"] = ((hr - mean_so_far) / std_so_far.where(std_so_far > 0, np.nan)).fillna(0.0).clip(-5, 5).to_numpy()
    out["hr_minus_10m"] = (hr - hr.rolling("600s").mean()).to_numpy()

    # Minutes since the last clear movement (capped at 2 h); before any movement, minutes since the start.
    t = df["t"].to_numpy(dtype=float)
    moved = df["motionStd"].to_numpy() > MOVE_THRESHOLD_G
    last_move = pd.Series(np.where(moved, t, np.nan)).ffill().to_numpy()
    since = np.where(np.isnan(last_move), t - t[0], t - last_move) / 60.0
    out["min_since_move"] = np.minimum(since, 120.0)
    out["minutes"] = (t - t[0]) / 60.0

    features = pd.DataFrame(out, index=epochs.index)[FEATURE_COLUMNS]
    assert not features.isna().any().any(), "NaN in features"
    return features


STAGE_TO_CLASS = {0: "wake", 1: "light", 2: "light", 5: "light", 3: "deep"}
CLASSES = ["wake", "light", "deep"]
