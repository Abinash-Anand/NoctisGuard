"""B4 — Evaluate the sleep model on people it never saw (GroupKFold by subject) → backend/data/metrics.json.

Run from backend/:  ../.venv/Scripts/python -m pipeline.p2_train_eval
"""
from __future__ import annotations

import json

import numpy as np
from sklearn.metrics import balanced_accuracy_score, cohen_kappa_score, confusion_matrix, recall_score
from sklearn.model_selection import GroupKFold

from .common import CLASSES, DATA_DIR, dataset, load_subjects, new_model

N_FOLDS = 5


def main() -> int:
    subjects = load_subjects()
    X, y, groups = dataset(subjects)
    oof = np.empty(len(y), dtype=object)
    for fold, (tr, te) in enumerate(GroupKFold(n_splits=N_FOLDS).split(X, y, groups)):
        overlap = set(groups[tr]) & set(groups[te])
        assert not overlap, f"fold {fold}: subjects in both train and test: {overlap}"
        model = new_model().fit(X.iloc[tr], y[tr])
        oof[te] = model.predict(X.iloc[te])
        print(f"fold {fold}: train {len(set(groups[tr]))} subjects / test {len(set(groups[te]))} subjects, "
              f"test kappa {cohen_kappa_score(y[te], oof[te]):.3f}")

    y, oof = y.astype(str), oof.astype(str)
    awake_true, awake_pred = y == "wake", oof == "wake"
    recall = recall_score(y, oof, labels=CLASSES, average=None)
    metrics = {
        "source": "model",
        "preprocessing": "past-only-ffill-v1",
        "kappa": round(float(cohen_kappa_score(y, oof)), 3),
        "sleepWakeAccuracy": round(float((awake_true == awake_pred).mean()), 3),
        # Optional (protocol §4): plain accuracy is misleading because ~91% of epochs are sleep.
        "sleepWakeBalancedAccuracy": round(float(balanced_accuracy_score(awake_true, awake_pred)), 3),
        "sleepWakeBaseline": round(float(max(awake_true.mean(), 1 - awake_true.mean())), 3),
        "recall": {c: round(float(r), 3) for c, r in zip(CLASSES, recall)},
        "labels": CLASSES,
        "confusion": confusion_matrix(y, oof, labels=CLASSES).tolist(),
        "nSubjects": len(subjects),
        "evalMethod": f"GroupKFold({N_FOLDS}) by subject",
    }
    (DATA_DIR / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")

    # Context for honest reporting (printed, logged; not part of the protocol).
    majority_sleep_wake = max(awake_true.mean(), 1 - awake_true.mean())
    print("\nmetrics.json:", json.dumps(metrics))
    print(f"context: {len(y)} epochs · class shares " +
          ", ".join(f"{c} {np.mean(y == c):.1%}" for c in CLASSES))
    print(f"context: sleep-vs-wake balanced accuracy {balanced_accuracy_score(awake_true, awake_pred):.3f} "
          f"(always-'asleep' baseline accuracy {majority_sleep_wake:.3f}) · 3-class balanced accuracy "
          f"{balanced_accuracy_score(y, oof):.3f} (chance 0.333)")
    print("context: confusion rows = true, columns = predicted, order", CLASSES)
    for c, row in zip(CLASSES, metrics["confusion"]):
        print(f"   {c:>5}: {row}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
