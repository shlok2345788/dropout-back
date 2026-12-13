"""Inference: risk probability, risk band, explanation and suggested human follow-up.

Scores support human-led outreach only. Nothing here triggers an action on a student.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd

from app.ml.dataset import engineer_features
from app.ml.explainability import Explainer
from app.ml.registry import Registry
from app.ml.schema import SEMESTER1_NUMERIC, stage_features

# Raw inputs the semester-1 model needs beyond the enrolment fields.
SEMESTER1_RAW = [f for f in SEMESTER1_NUMERIC if f != "sem1_approval_rate"] + [
    "tuition_fees_up_to_date", "debtor"]

# Suggested follow-ups keyed by a factor that *increases* risk. Wording is advisory.
FOLLOW_UP_GUIDANCE: dict[str, str] = {
    "sem1_units_approved": "Academic advising: review failed or incomplete units and agree a study plan.",
    "sem1_approval_rate": "Academic advising: review failed or incomplete units and agree a study plan.",
    "sem1_grade_avg": "Refer to tutoring or learning-support services for weak modules.",
    "sem1_units_without_evaluations": "Check in on missed assessments; ask whether something is preventing attendance.",
    "sem1_units_evaluations": "Check in on assessment participation.",
    "sem1_units_enrolled": "Confirm the student's current course load is intended and manageable.",
    "tuition_fees_up_to_date": "Financial office: discuss payment plans or hardship support (do not penalise).",
    "debtor": "Financial office: discuss outstanding balance and support options (do not penalise).",
    "scholarship_holder": "Check eligibility for scholarships or bursaries.",
    "age_at_enrollment": "Mature-student support: discuss work/family commitments and flexible options.",
    "daytime_attendance": "Evening students: confirm access to support services outside office hours.",
    "displaced": "Check accommodation and wellbeing support for students living away from home.",
    "admission_grade": "Offer bridging or foundation support early in the programme.",
    "previous_qualification_grade": "Offer bridging or foundation support early in the programme.",
    "course_code": "Programme-level pattern: discuss with the programme coordinator.",
    "application_mode": "Students entering via this route may benefit from an induction check-in.",
}
DEFAULT_FOLLOW_UP = "Schedule a personal check-in with the student's advisor."


@dataclass(frozen=True)
class Thresholds:
    medium: float
    high: float

    def band(self, p: float) -> str:
        if p >= self.high:
            return "High"
        if p >= self.medium:
            return "Medium"
        return "Low"


def choose_stage(record: dict[str, Any]) -> str:
    """Use the semester-1 model only when all first-semester inputs are present."""
    return "semester_1" if all(record.get(f) is not None for f in SEMESTER1_RAW) else "enrolment"


class LoadedModel:
    def __init__(self, version: str, bundle: dict, metadata: dict):
        self.version = version
        self.stage = bundle["stage"]
        self.pipeline = bundle["pipeline"]
        self.model_type = bundle["model_type"]
        self.features = bundle["features"]
        self.metadata = metadata
        self.default_thresholds = Thresholds(**metadata["thresholds"])
        self.explainer = Explainer(self.pipeline, self.model_type, self.stage, bundle["background"])

    def frame(self, records: list[dict[str, Any]]) -> pd.DataFrame:
        return engineer_features(pd.DataFrame(records))[self.features]

    def predict(self, record: dict[str, Any], thresholds: Thresholds | None = None,
                explain: bool = True) -> dict[str, Any]:
        th = thresholds or self.default_thresholds
        X = self.frame([record])
        p = float(self.pipeline.predict_proba(X)[0, 1])
        result: dict[str, Any] = {
            "probability": round(p, 4),
            "risk_band": th.band(p),
            "stage": self.stage,
            "model_version": self.version,
            "model_type": self.model_type,
            "thresholds": {"medium": th.medium, "high": th.high},
        }
        if explain:
            factors = self.explainer.explain_row(X)
            result["factors"] = factors
            result["explanation_units"] = self.explainer.units
            seen, actions = set(), []
            for f in factors:
                if f["direction"] == "increases_risk":
                    text = FOLLOW_UP_GUIDANCE.get(f["feature"], DEFAULT_FOLLOW_UP)
                    if text not in seen:
                        seen.add(text)
                        actions.append(text)
            if th.band(p) != "Low" and not actions:
                actions.append(DEFAULT_FOLLOW_UP)
            result["suggested_follow_up"] = actions[:3]
        return result

    def predict_many(self, records: list[dict[str, Any]], thresholds: Thresholds | None = None) -> list[dict]:
        th = thresholds or self.default_thresholds
        if not records:
            return []
        probs = self.pipeline.predict_proba(self.frame(records))[:, 1]
        return [{"probability": round(float(p), 4), "risk_band": th.band(float(p)),
                 "stage": self.stage, "model_version": self.version} for p in probs]


class ModelStore:
    """Holds the active model per stage; reloadable after retraining/activation."""

    def __init__(self, registry: Registry):
        self.registry = registry
        self.models: dict[str, LoadedModel] = {}

    def reload(self) -> None:
        loaded = {}
        for stage, version in self.registry.active().items():
            loaded[stage] = LoadedModel(version, self.registry.load_bundle(version),
                                        self.registry.load_metadata(version))
        self.models = loaded

    def get(self, stage: str) -> LoadedModel:
        if stage not in self.models:
            raise LookupError(f"No active model for stage '{stage}'. Run training first.")
        return self.models[stage]

    def for_record(self, record: dict[str, Any]) -> LoadedModel:
        return self.get(choose_stage(record))


def validate_thresholds(metadata: dict, medium: float, high: float) -> dict:
    """Precision/recall of proposed cut-offs on the model's held-out test predictions."""
    from app.ml.evaluation import metrics_at

    if not 0 < medium < high < 1:
        raise ValueError("Thresholds must satisfy 0 < medium < high < 1")
    tp = metadata["test_predictions"]
    return {
        "model_version": metadata["version"],
        "test_rows": len(tp["y_true"]),
        "medium": metrics_at(tp["y_true"], tp["proba"], medium),
        "high": metrics_at(tp["y_true"], tp["proba"], high),
    }
