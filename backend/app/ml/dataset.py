"""Loading, validating and feature-engineering student data.

`engineer_features` is the single place derived features are computed. Training and
live inference both call it, so the two cannot drift apart.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from app.ml.schema import (
    PARENT_QUALIFICATION_GROUP,
    PREVIOUS_QUALIFICATION_GROUP,
    RAW_COLUMNS,
)

TARGET_DROPOUT = "Dropout"
TARGET_GRADUATE = "Graduate"
TARGET_ENROLLED = "Enrolled"

# Plausible ranges used for validation. Grades in the source are on 0-200 (admission)
# and 0-20 (semester) scales.
RANGES: dict[str, tuple[float, float]] = {
    "admission_grade": (0, 200),
    "previous_qualification_grade": (0, 200),
    "age_at_enrollment": (15, 80),
    "application_order": (0, 9),
    "sem1_grade_avg": (0, 20),
    "sem2_grade_avg": (0, 20),
    "sem1_units_enrolled": (0, 40),
    "sem1_units_approved": (0, 40),
    "sem1_units_credited": (0, 40),
    "sem1_units_evaluations": (0, 60),
    "sem1_units_without_evaluations": (0, 40),
}
BINARY = ["daytime_attendance", "displaced", "debtor", "tuition_fees_up_to_date",
          "scholarship_holder", "gender"]


@dataclass
class ValidationReport:
    rows: int
    columns: int
    missing_values: int
    duplicate_rows: int
    out_of_range: dict[str, int] = field(default_factory=dict)
    invalid_binary: dict[str, int] = field(default_factory=dict)
    unmapped_codes: dict[str, list[int]] = field(default_factory=dict)
    inconsistent_units: int = 0

    @property
    def ok(self) -> bool:
        return (self.missing_values == 0 and not self.out_of_range
                and not self.invalid_binary and self.inconsistent_units == 0)


def file_sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_raw(path: Path) -> pd.DataFrame:
    """Read the UCI CSV and rename the columns we use."""
    df = pd.read_csv(path, sep=";")
    df.columns = [c.strip() for c in df.columns]  # one header carries a stray tab
    missing = set(RAW_COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"Dataset is missing expected columns: {sorted(missing)}")
    return df[list(RAW_COLUMNS)].rename(columns=RAW_COLUMNS)


def validate(df: pd.DataFrame) -> ValidationReport:
    report = ValidationReport(
        rows=len(df),
        columns=df.shape[1],
        missing_values=int(df.isna().sum().sum()),
        duplicate_rows=int(df.duplicated().sum()),
    )
    for col, (lo, hi) in RANGES.items():
        if col in df:
            n = int(((df[col] < lo) | (df[col] > hi)).sum())
            if n:
                report.out_of_range[col] = n
    for col in BINARY:
        if col in df:
            n = int((~df[col].isin([0, 1])).sum())
            if n:
                report.invalid_binary[col] = n
    for col, table in (("previous_qualification", PREVIOUS_QUALIFICATION_GROUP),
                       ("mother_qualification", PARENT_QUALIFICATION_GROUP),
                       ("father_qualification", PARENT_QUALIFICATION_GROUP)):
        unmapped = sorted(set(df[col].unique()) - set(table))
        if unmapped:
            report.unmapped_codes[col] = [int(c) for c in unmapped]
    # Passed units cannot exceed enrolled + credited units.
    if {"sem1_units_approved", "sem1_units_enrolled", "sem1_units_credited"} <= set(df):
        report.inconsistent_units = int(
            (df.sem1_units_approved > df.sem1_units_enrolled + df.sem1_units_credited).sum()
        )
    return report


def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    """Add grouped categorical levels and derived ratios. Works on 1 or many rows."""
    out = df.copy()
    out["previous_qualification_level"] = (
        out["previous_qualification"].map(PREVIOUS_QUALIFICATION_GROUP).fillna("unknown")
    )
    out["mother_education_level"] = (
        out["mother_qualification"].map(PARENT_QUALIFICATION_GROUP).fillna("unknown")
    )
    out["father_education_level"] = (
        out["father_qualification"].map(PARENT_QUALIFICATION_GROUP).fillna("unknown")
    )
    if "sem1_units_enrolled" in out:
        enrolled = out["sem1_units_enrolled"].astype(float)
        approved = out["sem1_units_approved"].astype(float)
        out["sem1_approval_rate"] = np.where(enrolled > 0, approved / enrolled.where(enrolled > 0, 1), 0.0)
        out["sem1_approval_rate"] = out["sem1_approval_rate"].clip(0, 1)
    # Codes are nominal: treat them as strings so no model reads an order into them.
    for col in ("course_code", "application_mode"):
        out[col] = out[col].astype(int).astype(str)
    return out


def training_frame(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series, pd.DataFrame]:
    """Split into labelled (Dropout=1 / Graduate=0) rows and unlabelled Enrolled rows.

    'Enrolled' means the student was still enrolled at the end of the normal course
    duration; their final outcome is unknown, so they are not used as negatives.
    """
    feats = engineer_features(df)
    labelled = feats[feats.target.isin([TARGET_DROPOUT, TARGET_GRADUATE])].reset_index(drop=True)
    y = (labelled.target == TARGET_DROPOUT).astype(int)
    enrolled = feats[feats.target == TARGET_ENROLLED].reset_index(drop=True)
    return labelled, y, enrolled
