"""B3 — Sleep-Accel raw files → one CSV of 30-s epoch summaries per subject.

Run from backend/:  ../.venv/Scripts/python -m pipeline.p1_epochs

For each subject:
  - epochs are the 30-s label windows [t, t+30) from labels/<id>_labeled_sleep.txt (t = seconds from study start)
  - sensor files also contain days of data before the study (negative times); only the labeled range is used
  - label 4 (older-style deepest stage) → 3 (N3); label -1 (unscored) is dropped
  - per epoch: hrMean, hrStd, motionStd, motionMeanAbsDiff, steps (+ hrFilled / motionFilled flags)
Writes backend/data/epochs/<id>.csv and one plot backend/pipeline/out/night_<id>.png.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

BACKEND = Path(__file__).resolve().parents[1]
RAW = BACKEND / "pipeline" / "raw" / "motion-and-heart-rate-from-a-wrist-worn-wearable-and-labeled-sleep-from-polysomnography-1.0.0"
OUT_EPOCHS = BACKEND / "data" / "epochs"
OUT_PLOTS = BACKEND / "pipeline" / "out"

EPOCH_SEC = 30
MIN_HOURS = 3.0          # nights shorter than this are skipped
MAX_FILLED = 0.20        # skip a subject if more than 20% of epochs have no HR or no motion samples
VALID_STAGES = {0, 1, 2, 3, 5}
FEATURES = ["hrMean", "hrStd", "motionStd", "motionMeanAbsDiff", "steps"]
STAGE_NAMES = {0: "Wake", 1: "N1", 2: "N2", 3: "N3 (deep)", 5: "REM"}


def read_subject(sid: str) -> dict[str, pd.DataFrame]:
    return {
        "labels": pd.read_csv(RAW / "labels" / f"{sid}_labeled_sleep.txt", sep=" ", header=None, names=["t", "stage"]),
        "hr": pd.read_csv(RAW / "heart_rate" / f"{sid}_heartrate.txt", header=None, names=["t", "bpm"]),
        "motion": pd.read_csv(RAW / "motion" / f"{sid}_acceleration.txt", sep=" ", header=None, names=["t", "x", "y", "z"]),
        "steps": pd.read_csv(RAW / "steps" / f"{sid}_steps.txt", header=None, names=["t", "count"]),
    }


def epoch_index(t: pd.Series, start: float) -> pd.Series:
    return np.floor((t - start) / EPOCH_SEC).astype("int64")


def summarize(sid: str) -> tuple[pd.DataFrame | None, str]:
    """Returns (epochs dataframe, "") or (None, reason it was skipped)."""
    d = read_subject(sid)
    lab = d["labels"].sort_values("t").reset_index(drop=True)
    start, end = float(lab.t.iloc[0]), float(lab.t.iloc[-1]) + EPOCH_SEC
    hours = (end - start) / 3600
    if hours < MIN_HOURS:
        return None, f"night only {hours:.1f} h (< {MIN_HOURS} h)"

    ep = pd.DataFrame({"epoch": epoch_index(lab.t, start), "t": lab.t, "stage": lab.stage})
    n = int(ep.epoch.max()) + 1

    # --- heart rate: per-epoch mean/std; empty epochs interpolated in time ---------------------
    hr = d["hr"][(d["hr"].t >= start) & (d["hr"].t < end)].sort_values("t")
    hr_e = hr.assign(epoch=epoch_index(hr.t, start)).groupby("epoch").bpm.agg(["mean", "std"])
    hr_mean = hr_e["mean"].reindex(range(n))
    hr_filled = hr_mean.isna()
    centers = start + (np.arange(n) + 0.5) * EPOCH_SEC
    if len(hr) >= 2:
        hr_mean = pd.Series(np.where(hr_filled, np.interp(centers, hr.t, hr.bpm), hr_mean), index=range(n))
    hr_std = hr_e["std"].reindex(range(n)).fillna(0.0)

    # --- motion: magnitude in g; std per epoch; mean |change| of 1-second averages -------------
    # (1-second averages make the "change" feature independent of the recording rate, which is
    #  ~50 Hz for most subjects but 10 Hz for some.)
    mo = d["motion"][(d["motion"].t >= start) & (d["motion"].t < end)].sort_values("t")
    mag = np.sqrt(mo.x ** 2 + mo.y ** 2 + mo.z ** 2)
    mo = pd.DataFrame({"t": mo.t.to_numpy(), "mag": mag.to_numpy()})
    motion_std = mo.assign(epoch=epoch_index(mo.t, start)).groupby("epoch").mag.std().reindex(range(n))
    per_sec = mo.groupby(np.floor(mo.t)).mag.mean()
    sec_change = per_sec.diff().abs().dropna()
    motion_mad = sec_change.groupby(epoch_index(pd.Series(sec_change.index, index=sec_change.index), start)).mean().reindex(range(n))
    motion_filled = motion_std.isna() | motion_mad.isna()

    # --- steps: counts whose timestamp falls inside the epoch ----------------------------------
    st = d["steps"][(d["steps"].t >= start) & (d["steps"].t < end)]
    steps = st.groupby(epoch_index(st.t, start))["count"].sum().reindex(range(n)).fillna(0)

    filled_share = float((hr_filled | motion_filled).mean())
    if filled_share > MAX_FILLED:
        return None, f"{filled_share:.0%} of epochs lack heart-rate or motion samples (> {MAX_FILLED:.0%})"

    feats = pd.DataFrame({
        "hrMean": hr_mean, "hrStd": hr_std,
        "motionStd": motion_std.interpolate(limit_direction="both"),
        "motionMeanAbsDiff": motion_mad.interpolate(limit_direction="both"),
        "steps": steps, "hrFilled": hr_filled, "motionFilled": motion_filled,
    })
    out = ep.join(feats, on="epoch")
    out["stage"] = out["stage"].replace({4: 3})
    out = out[out.stage != -1].reset_index(drop=True)

    assert not out[FEATURES].isna().any().any(), f"{sid}: NaN in feature columns"
    assert set(out.stage.unique()) <= VALID_STAGES, f"{sid}: unexpected stages {sorted(set(out.stage.unique()) - VALID_STAGES)}"
    assert len(out) * EPOCH_SEC / 3600 >= MIN_HOURS * 0.9, f"{sid}: too few scored epochs"
    return out, ""


def plot_night(sid: str, df: pd.DataFrame, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    hours = df.t / 3600
    order = [0, 5, 1, 2, 3]  # top-to-bottom: Wake, REM, N1, N2, N3
    level = df.stage.map({s: -i for i, s in enumerate(order)})
    fig, ax = plt.subplots(3, 1, figsize=(12, 7), sharex=True, gridspec_kw={"height_ratios": [1, 1, 1.3]})
    ax[0].plot(hours, df.hrMean, lw=0.8, color="#E5484D")
    ax[0].set_ylabel("Heart rate\n(bpm)")
    ax[1].plot(hours, df.motionStd, lw=0.8, color="#6E9BFF")
    ax[1].set_ylabel("Motion\n(std of |a|, g)")
    ax[1].set_yscale("log")
    ax[2].step(hours, level, where="post", lw=1.0, color="#3FB68B")
    ax[2].fill_between(hours, -4.4, 0.4, where=df.stage == 3, step="post", color="#F5A524", alpha=0.25, label="Deep (N3)")
    ax[2].set_yticks([-i for i in range(len(order))], [STAGE_NAMES[s] for s in order])
    ax[2].set_xlabel("Hours since the sleep study started")
    ax[2].legend(loc="upper right")
    fig.suptitle(f"Sleep-Accel subject {sid}: Apple Watch heart rate + motion vs lab-scored sleep stages")
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=110)
    plt.close(fig)


def main() -> int:
    if not RAW.exists():
        print(f"Dataset not found at {RAW}. Run: bash scripts/get-data.sh", file=sys.stderr)
        return 1
    OUT_EPOCHS.mkdir(parents=True, exist_ok=True)
    ids = sorted(p.name.split("_")[0] for p in (RAW / "labels").glob("*_labeled_sleep.txt"))
    kept: dict[str, pd.DataFrame] = {}
    for sid in ids:
        df, reason = summarize(sid)
        if df is None:
            print(f"SKIP {sid}: {reason}")
            continue
        df.to_csv(OUT_EPOCHS / f"{sid}.csv", index=False)
        kept[sid] = df
        filled = int((df.hrFilled | df.motionFilled).sum())
        print(f"ok   {sid}: {len(df):4d} epochs, {len(df) * EPOCH_SEC / 3600:4.1f} h, deep {int((df.stage == 3).sum()):3d}, filled {filled}")

    # Where in the night does deep sleep happen? (thirds of each subject's own night)
    thirds = np.zeros(3)
    for df in kept.values():
        pos = (df.t - df.t.min()) / (df.t.max() - df.t.min() + EPOCH_SEC)
        thirds += np.bincount(np.minimum((pos[df.stage == 3] * 3).astype(int), 2), minlength=3)
    share = thirds / thirds.sum()
    print(f"\nkept {len(kept)}/{len(ids)} subjects · {sum(len(d) for d in kept.values())} epochs")
    print(f"deep-sleep epochs by third of the night: first {share[0]:.0%}, middle {share[1]:.0%}, last {share[2]:.0%}")

    plot_id = max(kept, key=lambda s: int((kept[s].stage == 3).sum()))
    plot_night(plot_id, kept[plot_id], OUT_PLOTS / f"night_{plot_id}.png")
    print(f"plot: pipeline/out/night_{plot_id}.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
