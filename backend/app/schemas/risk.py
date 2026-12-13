from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import APIModel

FollowUpType = Literal["advising_meeting", "tutoring_referral", "financial_support",
                       "wellbeing_referral", "check_in_call", "email", "other"]
FollowUpStatus = Literal["open", "in_progress", "completed", "cancelled"]


class Factor(BaseModel):
    feature: str
    label: str
    value: Any
    display: str | None = None
    contribution: float
    direction: Literal["increases_risk", "reduces_risk"]


class PredictionOut(BaseModel):
    id: str
    student_id: str
    probability: float
    risk_band: Literal["Low", "Medium", "High"]
    stage: str
    model_version: str
    model_type: str | None = None
    thresholds: dict[str, float]
    factors: list[Factor] = []
    explanation_units: str | None = None
    suggested_follow_up: list[str] = []
    run_id: str | None = None
    created_at: datetime
    created_by: str
    disclaimer: str = ("This is an estimate from historical patterns, not a determination. "
                       "Use it only to decide whether to offer support; never to penalise a student.")


class BatchRunOut(BaseModel):
    run_id: str
    scored: int
    skipped: int
    by_band: dict[str, int]
    by_stage: dict[str, int]
    created_at: datetime


class FollowUpCreate(APIModel):
    type: FollowUpType
    notes: str = Field(min_length=3, max_length=4000)
    due_date: date | None = None
    assigned_to: str | None = Field(default=None, description="Email of the responsible staff member")
    prediction_id: str | None = None


class FollowUpUpdate(APIModel):
    status: FollowUpStatus | None = None
    notes: str | None = Field(default=None, min_length=3, max_length=4000)
    outcome: str | None = Field(default=None, max_length=4000)
    due_date: date | None = None
    assigned_to: str | None = None

    @model_validator(mode="after")
    def _outcome_on_close(self) -> "FollowUpUpdate":
        if self.status == "completed" and not self.outcome:
            raise ValueError("Record an outcome when completing a follow-up")
        return self


class FollowUpOut(BaseModel):
    id: str
    student_id: str
    student_number: str | None = None
    student_name: str | None = None
    type: FollowUpType
    status: FollowUpStatus
    notes: str
    outcome: str | None = None
    due_date: date | None = None
    assigned_to: str | None = None
    prediction_id: str | None = None
    created_by: str
    created_at: datetime
    updated_at: datetime


class ThresholdPair(APIModel):
    medium: float = Field(gt=0, lt=1)
    high: float = Field(gt=0, lt=1)

    @model_validator(mode="after")
    def _ordered(self) -> "ThresholdPair":
        if not self.medium < self.high:
            raise ValueError("medium must be lower than high")
        return self


class ThresholdSettings(APIModel):
    enrolment: ThresholdPair
    semester_1: ThresholdPair
