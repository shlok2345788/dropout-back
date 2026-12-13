"""Preprocessing pipelines and candidate estimators.

Every candidate is a single sklearn Pipeline (preprocessor + estimator), so the fitted
artefact carries its own preprocessing and inference cannot diverge from training.
"""
from __future__ import annotations

from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier
from xgboost import XGBClassifier

from app.ml.schema import STAGES

RANDOM_STATE = 42


def build_preprocessor(spec: dict[str, list[str]], scale_numeric: bool) -> ColumnTransformer:
    numeric = StandardScaler() if scale_numeric else "passthrough"
    return ColumnTransformer(
        transformers=[
            ("num", numeric, spec["numeric"]),
            ("bin", "passthrough", spec["binary"]),
            # Rare categories (<20 students) are grouped so they don't get unstable weights;
            # unseen categories at inference time encode as all zeros instead of failing.
            ("cat", OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=20,
                                  sparse_output=False), spec["categorical"]),
        ],
        verbose_feature_names_out=True,
    )


def candidate_models(stage_or_spec: str | dict, pos_weight: float) -> dict[str, Pipeline]:
    """Candidates ordered from most to least interpretable (used for tie-breaking).

    Class imbalance (~39% dropout among labelled rows) is moderate. It is handled by
    choosing decision thresholds on out-of-fold predictions, not by class weights or
    resampling: re-weighting inflated predicted probabilities (measured: 0.42 predicted vs
    0.25 observed), and the app displays probabilities, so they must stay calibrated.
    """
    spec = STAGES[stage_or_spec] if isinstance(stage_or_spec, str) else stage_or_spec
    return {
        "logistic_regression": Pipeline([
            ("prep", build_preprocessor(spec, scale_numeric=True)),
            ("model", LogisticRegression(C=1.0, max_iter=2000)),
        ]),
        "decision_tree": Pipeline([
            ("prep", build_preprocessor(spec, scale_numeric=False)),
            ("model", DecisionTreeClassifier(max_depth=5, min_samples_leaf=30,
                                             random_state=RANDOM_STATE)),
        ]),
        "random_forest": Pipeline([
            ("prep", build_preprocessor(spec, scale_numeric=False)),
            ("model", RandomForestClassifier(n_estimators=400, min_samples_leaf=5, n_jobs=-1,
                                             random_state=RANDOM_STATE)),
        ]),
        "gradient_boosting": Pipeline([
            ("prep", build_preprocessor(spec, scale_numeric=False)),
            ("model", GradientBoostingClassifier(n_estimators=300, learning_rate=0.05,
                                                 max_depth=3, subsample=0.8,
                                                 random_state=RANDOM_STATE)),
        ]),
        "xgboost": Pipeline([
            ("prep", build_preprocessor(spec, scale_numeric=False)),
            ("model", XGBClassifier(n_estimators=400, learning_rate=0.05, max_depth=4,
                                    subsample=0.8, colsample_bytree=0.8, min_child_weight=5,
                                    eval_metric="logloss",
                                    random_state=RANDOM_STATE, n_jobs=-1)),
        ]),
    }


INTERPRETABILITY_ORDER = ["logistic_regression", "decision_tree", "random_forest",
                          "gradient_boosting", "xgboost"]
