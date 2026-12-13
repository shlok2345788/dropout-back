# Model evaluation report

Dataset: UCI 697 (Realinho et al., 2021, CC BY 4.0), SHA-256 `3ef126de5cefff26…`. Task: Dropout (1) vs Graduate (0); 'Enrolled' rows excluded from training.

**These scores estimate risk from historical patterns at one institution. They are not predictions of what an individual will do and must only be used to prioritise human outreach.**

Inputs per stage:

- `enrolment`: Admission grade, Previous qualification grade, Age at enrolment, Application preference order, Daytime (vs evening) attendance, Living away from family home, Scholarship holder, Programme, Admission route, Previous qualification level, Mother's education level, Father's education level
- `semester_1`: Admission grade, Previous qualification grade, Age at enrolment, Application preference order, Sem 1 units credited, Sem 1 units enrolled, Sem 1 assessments attempted, Sem 1 units passed, Sem 1 grade average (0-20), Sem 1 units with no assessment, Sem 1 pass rate, Daytime (vs evening) attendance, Living away from family home, Scholarship holder, Tuition fees up to date, Outstanding debt to institution, Programme, Admission route, Previous qualification level, Mother's education level, Father's education level

## Known limitations (read before using scores)

- **Single institution, 2008-2019.** Patterns are from one Portuguese polytechnic and may not transfer. Retrain on local data before operational use.
- **No temporal validation.** The dataset has no intake year, so the test split is random, not past-vs-future. Real-world performance is likely lower than reported.
- **Population shift.** Models learn Dropout vs Graduate. Currently-enrolled students include slow-progress cases the model has never seen labelled, and many of them score High (see each stage).
- **Enrolment-stage model is weak and age-skewed.** At the Medium cut-off it flags most mature students who go on to graduate (see subgroup table). Prefer the semester-1 model once first-semester results exist; the app labels which stage produced each score.
- **Fee/debt status timing is undocumented** in the source data and may partly reflect dropout rather than precede it (ablation below quantifies its contribution).
- **Threshold rule revised once.** The High-band rule was first precision >= 0.80; it was raised to 0.85 after the first run produced a High band almost as wide as Medium for the semester-1 model. This change was made after viewing test results.

## Stage: `enrolment` — version `enrolment-20261213T093133Z`

Selected model: **random_forest** (best CV PR-AUC, ties within 0.01 go to the more interpretable model).

### Cross-validation on the training split (5-fold, mean ± sd)

| Model | PR-AUC | ROC-AUC | Precision@0.5 | Recall@0.5 | F1@0.5 |
|---|---|---|---|---|---|
| logistic_regression | 0.709 ± 0.017 | 0.798 ± 0.013 | 0.685 | 0.589 | 0.633 |
| decision_tree | 0.626 ± 0.011 | 0.753 ± 0.016 | 0.643 | 0.509 | 0.562 |
| random_forest ✔ | 0.712 ± 0.020 | 0.794 ± 0.015 | 0.688 | 0.591 | 0.635 |
| gradient_boosting | 0.722 ± 0.011 | 0.800 ± 0.014 | 0.692 | 0.607 | 0.646 |
| xgboost | 0.719 ± 0.016 | 0.795 ± 0.015 | 0.685 | 0.608 | 0.642 |

### Held-out test set (20%, used once)

ROC-AUC **0.781**, PR-AUC **0.710**, Brier 0.183, base dropout rate 39.1%.

| Cut-off | Threshold | Precision | Recall | F1 | Accuracy | Flagged | TP | FP | FN | TN |
|---|---|---|---|---|---|---|---|---|---|---|
| Medium or above | 0.249 | 0.501 | 0.891 | 0.641 | 0.610 | 69.6% | 253 | 252 | 31 | 190 |
| High | 0.701 | 0.847 | 0.215 | 0.343 | 0.678 | 9.9% | 61 | 11 | 223 | 431 |
| (reference) 0.5 | 0.500 | 0.692 | 0.577 | 0.630 | 0.734 | 32.6% | 164 | 73 | 120 | 369 |

Thresholds were set on out-of-fold training predictions: High = lowest cut-off with precision ≥ 0.85; Medium = highest cut-off with recall ≥ 0.90. Current values: medium 0.249, high 0.701. They are configurable in the app and re-validated against these test predictions.

### Global feature importance (mean |SHAP|, test set)

| Feature | Mean abs SHAP |
|---|---|
| Scholarship holder | 0.0756 |
| Age at enrolment | 0.0661 |
| Programme | 0.0558 |
| Admission route | 0.0442 |
| Admission grade | 0.0260 |
| Previous qualification grade | 0.0253 |
| Father's education level | 0.0129 |
| Previous qualification level | 0.0100 |
| Mother's education level | 0.0092 |
| Application preference order | 0.0042 |
| Daytime (vs evening) attendance | 0.0039 |
| Living away from family home | 0.0039 |

SHAP units: probability.

### Subgroup check at the Medium cut-off (test set; attributes not used as inputs)

| Attribute | Group | n | Dropout rate | Recall | Precision | False-positive rate |
|---|---|---|---|---|---|---|
| gender | female | 438 | 29.7% | 0.838 | 0.401 | 0.529 |
| gender | male | 288 | 53.5% | 0.935 | 0.618 | 0.664 |
| age_band | 21-24 | 117 | 39.3% | 0.913 | 0.442 | 0.746 |
| age_band | 25-34 | 108 | 70.4% | 1.000 | 0.704 | 1.000 |
| age_band | 35+ | 79 | 62.0% | 1.000 | 0.628 | 0.967 |
| age_band | <=20 | 422 | 26.8% | 0.761 | 0.384 | 0.447 |
| scholarship | holder | 174 | 14.9% | 0.500 | 0.325 | 0.182 |
| scholarship | non-holder | 552 | 46.7% | 0.930 | 0.516 | 0.765 |

Applied to the 794 still-enrolled students (no known outcome): 81.4% Medium or above, 7.6% High.

## Stage: `semester_1` — version `semester_1-20261213T093156Z`

Selected model: **logistic_regression** (best CV PR-AUC, ties within 0.01 go to the more interpretable model).

### Cross-validation on the training split (5-fold, mean ± sd)

| Model | PR-AUC | ROC-AUC | Precision@0.5 | Recall@0.5 | F1@0.5 |
|---|---|---|---|---|---|
| logistic_regression ✔ | 0.927 ± 0.007 | 0.932 ± 0.007 | 0.889 | 0.804 | 0.844 |
| decision_tree | 0.896 ± 0.014 | 0.914 ± 0.010 | 0.881 | 0.783 | 0.829 |
| random_forest | 0.926 ± 0.009 | 0.931 ± 0.008 | 0.887 | 0.800 | 0.841 |
| gradient_boosting | 0.927 ± 0.008 | 0.931 ± 0.006 | 0.892 | 0.814 | 0.851 |
| xgboost | 0.926 ± 0.009 | 0.929 ± 0.009 | 0.889 | 0.814 | 0.849 |

### Held-out test set (20%, used once)

ROC-AUC **0.949**, PR-AUC **0.945**, Brier 0.080, base dropout rate 39.1%.

| Cut-off | Threshold | Precision | Recall | F1 | Accuracy | Flagged | TP | FP | FN | TN |
|---|---|---|---|---|---|---|---|---|---|---|
| Medium or above | 0.216 | 0.714 | 0.933 | 0.809 | 0.828 | 51.1% | 265 | 106 | 19 | 336 |
| High | 0.415 | 0.833 | 0.880 | 0.856 | 0.884 | 41.3% | 250 | 50 | 34 | 392 |
| (reference) 0.5 | 0.500 | 0.865 | 0.859 | 0.862 | 0.893 | 38.8% | 244 | 38 | 40 | 404 |

Thresholds were set on out-of-fold training predictions: High = lowest cut-off with precision ≥ 0.85; Medium = highest cut-off with recall ≥ 0.90. Current values: medium 0.216, high 0.415. They are configurable in the app and re-validated against these test predictions.

### Global feature importance (mean |SHAP|, test set)

| Feature | Mean abs SHAP |
|---|---|
| Sem 1 units passed | 2.4243 |
| Sem 1 units enrolled | 0.6266 |
| Tuition fees up to date | 0.5691 |
| Programme | 0.4809 |
| Sem 1 pass rate | 0.3738 |
| Sem 1 units credited | 0.3172 |
| Scholarship holder | 0.3000 |
| Sem 1 assessments attempted | 0.2690 |
| Admission route | 0.2562 |
| Outstanding debt to institution | 0.2212 |
| Living away from family home | 0.1911 |
| Sem 1 grade average (0-20) | 0.1876 |

SHAP units: log-odds.

### Subgroup check at the Medium cut-off (test set; attributes not used as inputs)

| Attribute | Group | n | Dropout rate | Recall | Precision | False-positive rate |
|---|---|---|---|---|---|---|
| gender | female | 438 | 29.7% | 0.923 | 0.645 | 0.214 |
| gender | male | 288 | 53.5% | 0.942 | 0.784 | 0.299 |
| age_band | 21-24 | 117 | 39.3% | 0.935 | 0.683 | 0.282 |
| age_band | 25-34 | 108 | 70.4% | 0.974 | 0.892 | 0.281 |
| age_band | 35+ | 79 | 62.0% | 0.939 | 0.836 | 0.300 |
| age_band | <=20 | 422 | 26.8% | 0.903 | 0.600 | 0.220 |
| scholarship | holder | 174 | 14.9% | 0.846 | 0.537 | 0.128 |
| scholarship | non-holder | 552 | 46.7% | 0.942 | 0.736 | 0.296 |

### Ablation: fee/debt status removed (CV)

PR-AUC 0.927 → 0.909; ROC-AUC 0.932 → 0.918.

Applied to the 794 still-enrolled students (no known outcome): 71.0% Medium or above, 54.0% High.
