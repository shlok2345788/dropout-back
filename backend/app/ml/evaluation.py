"""Metrics, threshold derivation and subgroup reporting."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.calibration import calibration_curve
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)


def metrics_at(y_true, proba, threshold: float) -> dict:
    y_true = np.asarray(y_true)
    pred = (np.asarray(proba) >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, pred, labels=[0, 1]).ravel()
    return {
        "threshold": round(float(threshold), 4),
        "accuracy": float(accuracy_score(y_true, pred)),
        "precision": float(precision_score(y_true, pred, zero_division=0)),
        "recall": float(recall_score(y_true, pred, zero_division=0)),
        "f1": float(f1_score(y_true, pred, zero_division=0)),
        "flagged_share": float(pred.mean()),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
    }


def full_report(y_true, proba, threshold: float) -> dict:
    y_true = np.asarray(y_true)
    pred = (np.asarray(proba) >= threshold).astype(int)
    return {
        "roc_auc": float(roc_auc_score(y_true, proba)),
        "pr_auc": float(average_precision_score(y_true, proba)),
        "brier": float(brier_score_loss(y_true, proba)),
        "base_rate": float(y_true.mean()),
        "at_threshold": metrics_at(y_true, proba, threshold),
        "classification_report": classification_report(
            y_true, pred, target_names=["Graduate", "Dropout"], output_dict=True, zero_division=0),
    }


def threshold_for_precision(y_true, proba, min_precision: float) -> float:
    """Lowest threshold whose precision is >= min_precision (max recall at that precision)."""
    precision, _, thresholds = precision_recall_curve(y_true, proba)
    ok = np.where(precision[:-1] >= min_precision)[0]
    if len(ok) == 0:
        return float(thresholds[-1])
    return float(thresholds[ok[0]])


def threshold_for_recall(y_true, proba, min_recall: float) -> float:
    """Highest threshold whose recall is still >= min_recall."""
    _, recall, thresholds = precision_recall_curve(y_true, proba)
    ok = np.where(recall[:-1] >= min_recall)[0]
    if len(ok) == 0:
        return float(thresholds[0])
    return float(thresholds[ok[-1]])


def best_f1_threshold(y_true, proba) -> float:
    precision, recall, thresholds = precision_recall_curve(y_true, proba)
    f1 = 2 * precision[:-1] * recall[:-1] / np.clip(precision[:-1] + recall[:-1], 1e-9, None)
    return float(thresholds[int(np.nanargmax(f1))])


def curves(y_true, proba, points: int = 50) -> dict:
    """Down-sampled ROC / PR / calibration curves for charts."""
    fpr, tpr, _ = roc_curve(y_true, proba)
    prec, rec, _ = precision_recall_curve(y_true, proba)

    def thin(a, b):
        idx = np.unique(np.linspace(0, len(a) - 1, min(points, len(a))).astype(int))
        return [{"x": round(float(a[i]), 4), "y": round(float(b[i]), 4)} for i in idx]

    frac_pos, mean_pred = calibration_curve(y_true, proba, n_bins=10, strategy="quantile")
    return {
        "roc": thin(fpr, tpr),
        "pr": thin(rec, prec),
        "calibration": [{"predicted": round(float(p), 4), "observed": round(float(o), 4)}
                        for p, o in zip(mean_pred, frac_pos)],
    }


def subgroup_report(y_true, proba, threshold: float, groups: pd.Series) -> list[dict]:
    """Recall / precision / false-positive rate per subgroup (fairness check)."""
    y_true = np.asarray(y_true)
    proba = np.asarray(proba)
    rows = []
    for name in sorted(groups.dropna().unique(), key=str):
        mask = (groups == name).to_numpy()
        if mask.sum() < 30:
            continue
        yt, pp = y_true[mask], proba[mask]
        pred = (pp >= threshold).astype(int)
        negatives = max(int((yt == 0).sum()), 1)
        rows.append({
            "group": str(name),
            "n": int(mask.sum()),
            "dropout_rate": float(yt.mean()),
            "recall": float(recall_score(yt, pred, zero_division=0)),
            "precision": float(precision_score(yt, pred, zero_division=0)),
            "false_positive_rate": float(((pred == 1) & (yt == 0)).sum() / negatives),
            "roc_auc": float(roc_auc_score(yt, pp)) if len(np.unique(yt)) == 2 else None,
        })
    return rows
