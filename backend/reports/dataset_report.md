# Dataset report: UCI 697 Predict Students' Dropout and Academic Success

- File: `data\raw\uci_dropout_697.csv`  (SHA-256 `3ef126de5cefff26…`)
- Rows: 4424, columns used: 28
- Missing values: 0; duplicate rows: 0
- Out-of-range values: none; invalid binaries: none
- Unmapped qualification codes: none
- Rows with passed units > enrolled + credited: 0
- Validation passed: **True**

## Target

| Outcome | Students |
|---|---|
| Graduate | 2209 |
| Dropout | 1421 |
| Enrolled | 794 |

Dropout share among labelled (Dropout + Graduate) rows: 39.1%. Moderate imbalance; handled with class weights, not resampling. `Enrolled` students have no final outcome and are excluded from training.

## Numeric features (labelled rows)

| Feature | Mean (dropout) | Mean (graduate) | Spearman ρ with dropout | IQR outliers (all rows) |
|---|---|---|---|---|
| admission_grade | 124.96 | 128.79 | -0.131 | 86 |
| previous_qualification_grade | 131.11 | 134.08 | -0.116 | 179 |
| age_at_enrollment | 26.07 | 21.78 | +0.315 | 441 |
| sem1_grade_avg | 7.26 | 12.64 | -0.524 | 726 |
| sem1_units_enrolled | 5.82 | 6.67 | -0.242 | 424 |
| sem1_units_approved | 2.55 | 6.23 | -0.616 | 180 |
| sem1_approval_rate | 0.38 | 0.90 | -0.673 | 0 |

Outliers are kept: values are within valid ranges (e.g. mature students aged 35-70, students with no sem-1 enrolment) and are real cases the model must handle.

## Binary features: dropout rate (all rows)

| Feature | Value | Students | Dropout rate |
|---|---|---|---|
| tuition_fees_up_to_date | 0 | 528 | 86.6% |
| tuition_fees_up_to_date | 1 | 3896 | 24.7% |
| debtor | 0 | 3921 | 28.3% |
| debtor | 1 | 503 | 62.0% |
| scholarship_holder | 0 | 3325 | 38.7% |
| scholarship_holder | 1 | 1099 | 12.2% |
| displaced | 0 | 1998 | 37.6% |
| displaced | 1 | 2426 | 27.6% |
| daytime_attendance | 0 | 483 | 42.9% |
| daytime_attendance | 1 | 3941 | 30.8% |

## Leakage review

- **2nd-semester results** are excluded: they are recorded close to the outcome.
- **Tuition fees up to date / Debtor**: the source does not document when these are recorded. If recorded after a student stopped attending, they partly *describe* dropout rather than predict it. They are excluded from the enrolment-stage model and measured by ablation in the semester-1 model.
- **Zero sem-1 units**: {'Dropout': 77, 'Graduate': 75, 'Enrolled': 28}. Graduates appear here too (credited/transfer cases), so this is not a direct label proxy.
- **Macroeconomic indicators** (unemployment, inflation, GDP) are cohort-level and excluded.

## Dropout rate by programme

| Code | Programme | Students | Dropout rate | Still enrolled |
|---|---|---|---|---|
| 33 | Biofuel Production Technologies | 12 | 66.7% | 3 |
| 9130 | Equinculture | 141 | 55.3% | 21 |
| 9119 | Informatics Engineering | 170 | 54.1% | 64 |
| 9991 | Management (evening attendance) | 268 | 50.7% | 54 |
| 9853 | Basic Education | 192 | 44.3% | 50 |
| 9003 | Agronomy | 210 | 41.0% | 37 |
| 9556 | Oral Hygiene | 86 | 38.4% | 17 |
| 171 | Animation and Multimedia Design | 215 | 38.1% | 37 |
| 9254 | Tourism | 252 | 38.1% | 41 |
| 9670 | Advertising and Marketing Management | 268 | 35.4% | 48 |
| 9147 | Management | 380 | 35.3% | 108 |
| 8014 | Social Service (evening attendance) | 215 | 33.0% | 21 |
| 9773 | Journalism and Communication | 331 | 30.5% | 34 |
| 9085 | Veterinary Nursing | 337 | 26.7% | 75 |
| 9070 | Communication Design | 226 | 22.6% | 42 |
| 9238 | Social Service | 355 | 18.3% | 42 |
| 9500 | Nursing | 766 | 15.4% | 100 |

## Limitations

- Single Portuguese polytechnic, intakes 2008/09-2018/19; patterns may not transfer to other institutions.
- No enrolment-year column, so a temporal (train-on-past, test-on-future) split is not possible.
- No attendance-percentage feature; attendance analytics in the app are not model inputs.
- Some programmes have small samples (e.g. code 33: 12 students).
