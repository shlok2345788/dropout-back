"""SHAP-based explanations, aggregated back to the original (pre-encoding) features."""
from __future__ import annotations

import numpy as np
import pandas as pd
import shap
from sklearn.pipeline import Pipeline

from app.ml.schema import FEATURE_LABELS, STAGES, display_value

LINEAR = {"logistic_regression"}


def _column_owner(transformed_names: list[str], stage: str) -> list[str]:
    """Map each transformed column (e.g. 'cat__course_code_9500') to its source feature."""
    spec = STAGES[stage]
    cats = sorted(spec["categorical"], key=len, reverse=True)
    owners = []
    for name in transformed_names:
        block, _, rest = name.partition("__")
        if block == "cat":
            owners.append(next(c for c in cats if rest.startswith(c + "_")))
        else:
            owners.append(rest)
    return owners


class Explainer:
    def __init__(self, pipeline: Pipeline, model_name: str, stage: str, background: pd.DataFrame):
        self.pipeline = pipeline
        self.stage = stage
        self.prep = pipeline.named_steps["prep"]
        self.model = pipeline.named_steps["model"]
        self.columns = list(self.prep.get_feature_names_out())
        self.owners = _column_owner(self.columns, stage)
        self.features = list(dict.fromkeys(self.owners))
        bg = self.prep.transform(background)
        if model_name in LINEAR:
            self._explainer = shap.LinearExplainer(self.model, shap.maskers.Independent(bg, max_samples=len(bg)))
            self.units = "log-odds"
        else:
            self._explainer = shap.TreeExplainer(self.model)
            # sklearn forests/trees explain probabilities; boosted models explain log-odds.
            self.units = "probability" if model_name in {"random_forest", "decision_tree"} else "log-odds"

    def _raw_shap(self, X: pd.DataFrame) -> np.ndarray:
        Xt = self.prep.transform(X)
        values = self._explainer.shap_values(Xt)
        if isinstance(values, list):          # older shap: one array per class
            values = values[1]
        values = np.asarray(values)
        if values.ndim == 3:                  # (rows, features, classes)
            values = values[:, :, 1]
        return values

    def aggregate(self, X: pd.DataFrame) -> pd.DataFrame:
        """SHAP values per original feature, one row per student."""
        raw = pd.DataFrame(self._raw_shap(X), columns=self.columns)
        return raw.T.groupby(np.array(self.owners), sort=False).sum().T[self.features]

    def global_importance(self, X: pd.DataFrame) -> list[dict]:
        agg = self.aggregate(X)
        imp = agg.abs().mean().sort_values(ascending=False)
        return [{"feature": f, "label": FEATURE_LABELS.get(f, f), "mean_abs_shap": round(float(v), 5)}
                for f, v in imp.items()]

    def explain_row(self, X: pd.DataFrame, top_n: int = 6) -> list[dict]:
        """Top contributing factors for a single student, strongest first."""
        contrib = self.aggregate(X).iloc[0]
        order = contrib.abs().sort_values(ascending=False).index[:top_n]
        out = []
        for f in order:
            value = X.iloc[0][f]
            if isinstance(value, (np.generic,)):
                value = value.item()
            out.append({
                "feature": f,
                "label": FEATURE_LABELS.get(f, f),
                "value": value,
                "display": display_value(f, value),
                "contribution": round(float(contrib[f]), 4),
                "direction": "increases_risk" if contrib[f] > 0 else "reduces_risk",
            })
        return out
