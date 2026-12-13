"""Model selection, threshold derivation, evaluation and registration.

Protocol (per stage):
  1. Hold out a stratified 20% test set (random_state=42). It is used once, at the end.
  2. On the remaining 80%: 5-fold stratified CV for every candidate -> per-fold metrics
     and out-of-fold (OOF) probabilities.
  3. Select the candidate with the best mean PR-AUC (dropout is the class of interest).
     A more interpretable candidate wins if it is within TIE_TOLERANCE of the best.
  4. Derive risk-band thresholds from the selected model's OOF probabilities:
       high   = lowest cut-off with precision >= HIGH_PRECISION
       medium = highest cut-off with recall    >= MEDIUM_RECALL
  5. Refit the selected model on the full 80% and report test-set metrics, curves,
     subgroup (fairness) metrics and SHAP global importance.
"""
from __future__ import annotations

import platform
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import shap
import sklearn
import xgboost
from sklearn.base import clone
from sklearn.metrics import average_precision_score, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import StratifiedKFold, train_test_split

from app.ml import evaluation as ev
from app.ml.dataset import training_frame
from app.ml.explainability import Explainer
from app.ml.preprocessing import INTERPRETABILITY_ORDER, RANDOM_STATE, candidate_models
from app.ml.schema import FINANCIAL_BINARY, STAGES, stage_features

TEST_SIZE = 0.20
CV_FOLDS = 5
TIE_TOLERANCE = 0.01
HIGH_PRECISION = 0.85
MEDIUM_RECALL = 0.90


def _cv(pipe, X, y) -> tuple[list[dict], np.ndarray]:
    skf = StratifiedKFold(n_splits=CV_FOLDS, shuffle=True, random_state=RANDOM_STATE)
    oof = np.zeros(len(y))
    folds = []
    for tr, va in skf.split(X, y):
        model = clone(pipe).fit(X.iloc[tr], y.iloc[tr])
        p = model.predict_proba(X.iloc[va])[:, 1]
        oof[va] = p
        pred = (p >= 0.5).astype(int)
        folds.append({
            "roc_auc": roc_auc_score(y.iloc[va], p),
            "pr_auc": average_precision_score(y.iloc[va], p),
            "precision@0.5": precision_score(y.iloc[va], pred, zero_division=0),
            "recall@0.5": recall_score(y.iloc[va], pred, zero_division=0),
            "f1@0.5": f1_score(y.iloc[va], pred, zero_division=0),
        })
    return folds, oof


def _summarise(folds: list[dict]) -> dict:
    df = pd.DataFrame(folds)
    return {m: {"mean": float(df[m].mean()), "std": float(df[m].std(ddof=1))} for m in df.columns}


def _select(cv_summary: dict[str, dict]) -> str:
    best = max(cv_summary.values(), key=lambda s: s["pr_auc"]["mean"])["pr_auc"]["mean"]
    for name in INTERPRETABILITY_ORDER:
        if name in cv_summary and cv_summary[name]["pr_auc"]["mean"] >= best - TIE_TOLERANCE:
            return name
    raise RuntimeError("no candidate selected")


def _age_band(age: pd.Series) -> pd.Series:
    return pd.cut(age, bins=[0, 20, 24, 34, 120], labels=["<=20", "21-24", "25-34", "35+"]).astype(str)


def train_stage(raw: pd.DataFrame, stage: str, dataset_sha256: str, log=print) -> tuple[dict, dict]:
    t0 = time.time()
    labelled, y, enrolled = training_frame(raw)
    features = stage_features(stage)
    X = labelled[features]
    X_tr, X_te, y_tr, y_te, idx_tr, idx_te = train_test_split(
        X, y, labelled.index, test_size=TEST_SIZE, stratify=y, random_state=RANDOM_STATE)
    pos_weight = float((y_tr == 0).sum() / (y_tr == 1).sum())

    log(f"[{stage}] train={len(X_tr)} test={len(X_te)} features={len(features)} "
        f"dropout_rate={y.mean():.3f}")
    candidates = candidate_models(stage, pos_weight)
    cv_summary, oof_by_model = {}, {}
    for name, pipe in candidates.items():
        folds, oof = _cv(pipe, X_tr, y_tr)
        cv_summary[name] = _summarise(folds)
        oof_by_model[name] = oof
        s = cv_summary[name]
        log(f"  {name:20s} PR-AUC {s['pr_auc']['mean']:.3f}±{s['pr_auc']['std']:.3f}  "
            f"ROC-AUC {s['roc_auc']['mean']:.3f}±{s['roc_auc']['std']:.3f}  "
            f"recall@0.5 {s['recall@0.5']['mean']:.3f}  precision@0.5 {s['precision@0.5']['mean']:.3f}")

    chosen = _select(cv_summary)
    oof = oof_by_model[chosen]
    high_t = ev.threshold_for_precision(y_tr, oof, HIGH_PRECISION)
    medium_t = ev.threshold_for_recall(y_tr, oof, MEDIUM_RECALL)
    if medium_t >= high_t:  # keep bands ordered if the two targets overlap
        medium_t = high_t * 0.75
    log(f"  selected: {chosen}; thresholds medium={medium_t:.3f} high={high_t:.3f} (from OOF)")

    final = clone(candidates[chosen]).fit(X_tr, y_tr)
    p_te = final.predict_proba(X_te)[:, 1]

    test = {
        "medium": ev.full_report(y_te, p_te, medium_t),
        "high": ev.full_report(y_te, p_te, high_t),
        "at_0.5": ev.metrics_at(y_te, p_te, 0.5),
        "best_f1_threshold_on_oof": ev.metrics_at(y_te, p_te, ev.best_f1_threshold(y_tr, oof)),
        "curves": ev.curves(y_te, p_te),
    }
    meta_te = labelled.loc[idx_te]
    fairness = {
        "threshold": medium_t,
        "gender": ev.subgroup_report(y_te, p_te, medium_t,
                                     meta_te.gender.map({1: "male", 0: "female"}).reset_index(drop=True)),
        "age_band": ev.subgroup_report(y_te, p_te, medium_t,
                                       _age_band(meta_te.age_at_enrollment).reset_index(drop=True)),
        "scholarship": ev.subgroup_report(y_te, p_te, medium_t,
                                          meta_te.scholarship_holder.map({1: "holder", 0: "non-holder"})
                                          .reset_index(drop=True)),
    }

    background = X_tr.sample(n=min(200, len(X_tr)), random_state=RANDOM_STATE)
    explainer = Explainer(final, chosen, stage, background)
    importance = explainer.global_importance(X_te)

    ablation = None
    if any(f in features for f in FINANCIAL_BINARY):
        reduced = [f for f in features if f not in FINANCIAL_BINARY]
        spec = {k: [f for f in v if f not in FINANCIAL_BINARY] for k, v in STAGES[stage].items()}
        folds, _ = _cv(candidate_models(spec, pos_weight)[chosen], X_tr[reduced], y_tr)
        abl = _summarise(folds)
        ablation = {
            "removed": FINANCIAL_BINARY,
            "cv_pr_auc_without": abl["pr_auc"]["mean"],
            "cv_roc_auc_without": abl["roc_auc"]["mean"],
            "cv_pr_auc_with": cv_summary[chosen]["pr_auc"]["mean"],
            "cv_roc_auc_with": cv_summary[chosen]["roc_auc"]["mean"],
        }
        log(f"  ablation without fee/debt status: PR-AUC {abl['pr_auc']['mean']:.3f} "
            f"(with: {cv_summary[chosen]['pr_auc']['mean']:.3f})")

    p_enrolled = final.predict_proba(enrolled[features])[:, 1]
    version = None  # filled by caller via registry
    metadata = {
        "stage": stage,
        "model_type": chosen,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "training_seconds": round(time.time() - t0, 1),
        "dataset": {
            "name": "UCI 697 Predict Students' Dropout and Academic Success",
            "doi": "10.24432/C5MC89", "license": "CC BY 4.0",
            "sha256": dataset_sha256, "rows_total": int(len(raw)),
            "rows_labelled": int(len(labelled)), "rows_enrolled_unlabelled": int(len(enrolled)),
            "train_rows": int(len(X_tr)), "test_rows": int(len(X_te)),
            "dropout_rate": float(y.mean()),
        },
        "features": features,
        "protocol": {
            "test_size": TEST_SIZE, "cv_folds": CV_FOLDS, "random_state": RANDOM_STATE,
            "selection_metric": "cv_pr_auc_mean", "tie_tolerance": TIE_TOLERANCE,
            "high_threshold_rule": f"precision >= {HIGH_PRECISION} on OOF",
            "medium_threshold_rule": f"recall >= {MEDIUM_RECALL} on OOF",
            "imbalance_handling": "threshold selection on OOF predictions (no class weights, no resampling)",
        },
        "cv": cv_summary,
        "thresholds": {"medium": round(medium_t, 4), "high": round(high_t, 4)},
        "test": test,
        "fairness": fairness,
        "feature_importance": importance,
        "explanation_units": explainer.units,
        "ablation_financial": ablation,
        "enrolled_population": {
            "n": int(len(p_enrolled)),
            "share_medium_or_above": float((p_enrolled >= medium_t).mean()),
            "share_high": float((p_enrolled >= high_t).mean()),
        },
        # Kept so configurable thresholds can be re-validated against held-out data.
        "test_predictions": {"y_true": y_te.astype(int).tolist(),
                             "proba": [round(float(p), 5) for p in p_te]},
        "environment": {"python": platform.python_version(), "sklearn": sklearn.__version__,
                        "xgboost": xgboost.__version__, "shap": shap.__version__,
                        "pandas": pd.__version__, "numpy": np.__version__},
        "version": version,
    }
    bundle = {"pipeline": final, "model_type": chosen, "stage": stage,
              "features": features, "background": background}
    return bundle, metadata
