"""Dataset analysis (EDA) -> reports/dataset_report.md and reports/dataset_report.json.

Usage:  python -m scripts.analyze_dataset
"""
from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd

from app.ml.dataset import engineer_features, file_sha256, load_raw, validate
from app.ml.schema import COURSES

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "raw" / "uci_dropout_697.csv"
OUT = ROOT / "reports"


def iqr_outliers(s: pd.Series) -> int:
    q1, q3 = s.quantile([0.25, 0.75])
    iqr = q3 - q1
    return int(((s < q1 - 1.5 * iqr) | (s > q3 + 1.5 * iqr)).sum())


def main() -> None:
    OUT.mkdir(exist_ok=True)
    raw = load_raw(DATA)
    val = validate(raw)
    df = engineer_features(raw)
    df["is_dropout"] = (df.target == "Dropout").astype(int)
    labelled = df[df.target != "Enrolled"]

    numeric = ["admission_grade", "previous_qualification_grade", "age_at_enrollment",
               "sem1_grade_avg", "sem1_units_enrolled", "sem1_units_approved", "sem1_approval_rate"]
    numeric_summary = {
        c: {"mean_dropout": float(labelled.loc[labelled.is_dropout == 1, c].mean()),
            "mean_graduate": float(labelled.loc[labelled.is_dropout == 0, c].mean()),
            "iqr_outliers": iqr_outliers(df[c])}
        for c in numeric
    }
    by_course = (df.groupby("course_code")
                 .agg(students=("target", "size"),
                      dropout=("is_dropout", "sum"),
                      enrolled=("target", lambda s: int((s == "Enrolled").sum())))
                 .reset_index())
    by_course["name"] = by_course.course_code.astype(int).map(COURSES)
    by_course["dropout_rate"] = by_course.dropout / by_course.students
    by_course = by_course.sort_values("dropout_rate", ascending=False)

    binary_rates = {}
    for c in ["tuition_fees_up_to_date", "debtor", "scholarship_holder", "displaced", "daytime_attendance"]:
        binary_rates[c] = {str(k): {"n": int(v.size), "dropout_rate_all": float(v.mean())}
                           for k, v in df.groupby(c).is_dropout}

    zero_units = df[df.sem1_units_enrolled == 0].target.value_counts().to_dict()
    corr = labelled[numeric + ["is_dropout"]].corr(method="spearman")["is_dropout"].drop("is_dropout")

    report = {
        "file": DATA.relative_to(ROOT).as_posix(),
        "sha256": file_sha256(DATA),
        "validation": asdict(val) | {"ok": val.ok},
        "target_counts": df.target.value_counts().to_dict(),
        "labelled_dropout_rate": float(labelled.is_dropout.mean()),
        "numeric_summary": numeric_summary,
        "spearman_with_dropout": {k: float(v) for k, v in corr.items()},
        "binary_dropout_rates": binary_rates,
        "zero_sem1_units_by_target": zero_units,
        "by_course": by_course.to_dict(orient="records"),
    }
    (OUT / "dataset_report.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")

    lines = [
        "# Dataset report: UCI 697 Predict Students' Dropout and Academic Success", "",
        f"- File: `{report['file']}`  (SHA-256 `{report['sha256'][:16]}…`)",
        f"- Rows: {val.rows}, columns used: {val.columns}",
        f"- Missing values: {val.missing_values}; duplicate rows: {val.duplicate_rows}",
        f"- Out-of-range values: {val.out_of_range or 'none'}; invalid binaries: {val.invalid_binary or 'none'}",
        f"- Unmapped qualification codes: {val.unmapped_codes or 'none'}",
        f"- Rows with passed units > enrolled + credited: {val.inconsistent_units}",
        f"- Validation passed: **{val.ok}**", "",
        "## Target", "",
        "| Outcome | Students |", "|---|---|",
        *[f"| {k} | {v} |" for k, v in report["target_counts"].items()], "",
        f"Dropout share among labelled (Dropout + Graduate) rows: {report['labelled_dropout_rate']:.1%}. "
        "Moderate imbalance; handled with class weights, not resampling. "
        "`Enrolled` students have no final outcome and are excluded from training.", "",
        "## Numeric features (labelled rows)", "",
        "| Feature | Mean (dropout) | Mean (graduate) | Spearman ρ with dropout | IQR outliers (all rows) |",
        "|---|---|---|---|---|",
        *[f"| {c} | {s['mean_dropout']:.2f} | {s['mean_graduate']:.2f} | "
          f"{report['spearman_with_dropout'][c]:+.3f} | {s['iqr_outliers']} |"
          for c, s in numeric_summary.items()], "",
        "Outliers are kept: values are within valid ranges (e.g. mature students aged 35-70, "
        "students with no sem-1 enrolment) and are real cases the model must handle.", "",
        "## Binary features: dropout rate (all rows)", "",
        "| Feature | Value | Students | Dropout rate |", "|---|---|---|---|",
        *[f"| {c} | {k} | {v['n']} | {v['dropout_rate_all']:.1%} |"
          for c, d in binary_rates.items() for k, v in d.items()], "",
        "## Leakage review", "",
        "- **2nd-semester results** are excluded: they are recorded close to the outcome.",
        "- **Tuition fees up to date / Debtor**: the source does not document when these are recorded. "
        "If recorded after a student stopped attending, they partly *describe* dropout rather than predict it. "
        "They are excluded from the enrolment-stage model and measured by ablation in the semester-1 model.",
        f"- **Zero sem-1 units**: {zero_units}. Graduates appear here too (credited/transfer cases), "
        "so this is not a direct label proxy.",
        "- **Macroeconomic indicators** (unemployment, inflation, GDP) are cohort-level and excluded.", "",
        "## Dropout rate by programme", "",
        "| Code | Programme | Students | Dropout rate | Still enrolled |", "|---|---|---|---|---|",
        *[f"| {r['course_code']} | {r['name']} | {r['students']} | {r['dropout_rate']:.1%} | {r['enrolled']} |"
          for r in report["by_course"]], "",
        "## Limitations", "",
        "- Single Portuguese polytechnic, intakes 2008/09-2018/19; patterns may not transfer to other institutions.",
        "- No enrolment-year column, so a temporal (train-on-past, test-on-future) split is not possible.",
        "- No attendance-percentage feature; attendance analytics in the app are not model inputs.",
        "- Some programmes have small samples (e.g. code 33: 12 students).",
    ]
    (OUT / "dataset_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
