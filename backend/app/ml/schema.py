"""Feature definitions for the dropout-risk models.

Source dataset: Realinho, V., Vieira Martins, M., Machado, J., & Baptista, L. (2021).
Predict Students' Dropout and Academic Success [Dataset]. UCI Machine Learning Repository.
https://doi.org/10.24432/C5MC89  (CC BY 4.0)

Code tables below are copied from the UCI variable descriptions, which use the same
codes as data.csv. Variables whose code labels could not be verified (parent occupations)
are not used.

Excluded by design (see docs/ML_MODEL.md):
  gender, nationality, international, marital status, educational special needs  -> protected / sensitive
  unemployment rate, inflation rate, GDP                                          -> cohort-level, not actionable
  mother's / father's occupation                                                  -> unverified code labels
  2nd-semester curricular units                                                   -> too close to the outcome
"""
from __future__ import annotations

# Raw CSV column -> internal snake_case name. Only the columns we read.
RAW_COLUMNS: dict[str, str] = {
    "Application mode": "application_mode",
    "Application order": "application_order",
    "Course": "course_code",
    "Daytime/evening attendance": "daytime_attendance",
    "Previous qualification": "previous_qualification",
    "Previous qualification (grade)": "previous_qualification_grade",
    "Mother's qualification": "mother_qualification",
    "Father's qualification": "father_qualification",
    "Admission grade": "admission_grade",
    "Displaced": "displaced",
    "Debtor": "debtor",
    "Tuition fees up to date": "tuition_fees_up_to_date",
    "Gender": "gender",  # fairness reporting only, never a model input
    "Scholarship holder": "scholarship_holder",
    "Age at enrollment": "age_at_enrollment",
    "Curricular units 1st sem (credited)": "sem1_units_credited",
    "Curricular units 1st sem (enrolled)": "sem1_units_enrolled",
    "Curricular units 1st sem (evaluations)": "sem1_units_evaluations",
    "Curricular units 1st sem (approved)": "sem1_units_approved",
    "Curricular units 1st sem (grade)": "sem1_grade_avg",
    "Curricular units 1st sem (without evaluations)": "sem1_units_without_evaluations",
    "Curricular units 2nd sem (credited)": "sem2_units_credited",
    "Curricular units 2nd sem (enrolled)": "sem2_units_enrolled",
    "Curricular units 2nd sem (evaluations)": "sem2_units_evaluations",
    "Curricular units 2nd sem (approved)": "sem2_units_approved",
    "Curricular units 2nd sem (grade)": "sem2_grade_avg",
    "Curricular units 2nd sem (without evaluations)": "sem2_units_without_evaluations",
    "Target": "target",
}

COURSES: dict[int, str] = {
    33: "Biofuel Production Technologies",
    171: "Animation and Multimedia Design",
    8014: "Social Service (evening attendance)",
    9003: "Agronomy",
    9070: "Communication Design",
    9085: "Veterinary Nursing",
    9119: "Informatics Engineering",
    9130: "Equinculture",
    9147: "Management",
    9238: "Social Service",
    9254: "Tourism",
    9500: "Nursing",
    9556: "Oral Hygiene",
    9670: "Advertising and Marketing Management",
    9773: "Journalism and Communication",
    9853: "Basic Education",
    9991: "Management (evening attendance)",
}

APPLICATION_MODES: dict[int, str] = {
    1: "1st phase - general contingent",
    2: "Ordinance No. 612/93",
    5: "1st phase - special contingent (Azores Island)",
    7: "Holders of other higher courses",
    10: "Ordinance No. 854-B/99",
    15: "International student (bachelor)",
    16: "1st phase - special contingent (Madeira Island)",
    17: "2nd phase - general contingent",
    18: "3rd phase - general contingent",
    26: "Ordinance No. 533-A/99, item b2) (Different Plan)",
    27: "Ordinance No. 533-A/99, item b3 (Other Institution)",
    39: "Over 23 years old",
    42: "Transfer",
    43: "Change of course",
    44: "Technological specialization diploma holders",
    51: "Change of institution/course",
    53: "Short cycle diploma holders",
    57: "Change of institution/course (International)",
}

# Student's own previous qualification -> grouped level (UCI labels in comments).
PREVIOUS_QUALIFICATION_GROUP: dict[int, str] = {
    1: "secondary",                    # Secondary education
    2: "higher", 3: "higher", 4: "higher", 5: "higher",  # bachelor/degree/master/doctorate
    6: "higher",                       # Frequency of higher education
    40: "higher", 43: "higher",        # degree (1st cycle), master (2nd cycle)
    39: "post_secondary_technical",    # Technological specialization course
    42: "post_secondary_technical",    # Professional higher technical course
    9: "incomplete_secondary", 10: "incomplete_secondary", 12: "incomplete_secondary",
    14: "incomplete_secondary", 15: "incomplete_secondary",
    19: "basic", 38: "basic",          # basic education 3rd / 2nd cycle
}

# Parent qualification -> grouped level. Unknown (34) stays its own group.
PARENT_QUALIFICATION_GROUP: dict[int, str] = {
    **{c: "higher" for c in (2, 3, 4, 5, 6, 40, 41, 42, 43, 44)},
    39: "post_secondary_technical",
    **{c: "secondary" for c in (1, 18, 22, 27, 31, 33)},
    **{c: "incomplete_secondary" for c in (9, 10, 12, 13, 14, 20, 25)},
    **{c: "basic" for c in (11, 19, 26, 29, 30, 38)},
    **{c: "primary_or_none" for c in (35, 36, 37)},
    34: "unknown",
}

QUALIFICATION_LEVELS = [
    "primary_or_none", "basic", "incomplete_secondary", "secondary",
    "post_secondary_technical", "higher", "unknown",
]

# ---- Model feature sets ------------------------------------------------------
# Features the institution knows when a student enrols.
ENROLMENT_NUMERIC = [
    "admission_grade", "previous_qualification_grade", "age_at_enrollment", "application_order",
]
ENROLMENT_BINARY = ["daytime_attendance", "displaced", "scholarship_holder"]
ENROLMENT_CATEGORICAL = [
    "course_code", "application_mode", "previous_qualification_level",
    "mother_education_level", "father_education_level",
]

# Added once first-semester results are in.
SEMESTER1_NUMERIC = [
    "sem1_units_credited", "sem1_units_enrolled", "sem1_units_evaluations",
    "sem1_units_approved", "sem1_grade_avg", "sem1_units_without_evaluations",
    "sem1_approval_rate",
]
# Financial status at assessment time. Timing in the source data is not documented
# (possible leakage), so its effect is measured by an ablation in training.
FINANCIAL_BINARY = ["tuition_fees_up_to_date", "debtor"]

STAGES: dict[str, dict[str, list[str]]] = {
    "enrolment": {
        "numeric": ENROLMENT_NUMERIC,
        "binary": ENROLMENT_BINARY,
        "categorical": ENROLMENT_CATEGORICAL,
    },
    "semester_1": {
        "numeric": ENROLMENT_NUMERIC + SEMESTER1_NUMERIC,
        "binary": ENROLMENT_BINARY + FINANCIAL_BINARY,
        "categorical": ENROLMENT_CATEGORICAL,
    },
}


def stage_features(stage: str) -> list[str]:
    spec = STAGES[stage]
    return spec["numeric"] + spec["binary"] + spec["categorical"]


# Human-readable labels for explanations shown to staff.
FEATURE_LABELS: dict[str, str] = {
    "admission_grade": "Admission grade",
    "previous_qualification_grade": "Previous qualification grade",
    "age_at_enrollment": "Age at enrolment",
    "application_order": "Application preference order",
    "daytime_attendance": "Daytime (vs evening) attendance",
    "displaced": "Living away from family home",
    "scholarship_holder": "Scholarship holder",
    "course_code": "Programme",
    "application_mode": "Admission route",
    "previous_qualification_level": "Previous qualification level",
    "mother_education_level": "Mother's education level",
    "father_education_level": "Father's education level",
    "sem1_units_credited": "Sem 1 units credited",
    "sem1_units_enrolled": "Sem 1 units enrolled",
    "sem1_units_evaluations": "Sem 1 assessments attempted",
    "sem1_units_approved": "Sem 1 units passed",
    "sem1_grade_avg": "Sem 1 grade average (0-20)",
    "sem1_units_without_evaluations": "Sem 1 units with no assessment",
    "sem1_approval_rate": "Sem 1 pass rate",
    "tuition_fees_up_to_date": "Tuition fees up to date",
    "debtor": "Outstanding debt to institution",
}


BINARY_FEATURES = {"daytime_attendance", "displaced", "scholarship_holder", "tuition_fees_up_to_date", "debtor"}
LEVEL_LABELS = {
    "primary_or_none": "Primary or none", "basic": "Basic education", "incomplete_secondary": "Incomplete secondary",
    "secondary": "Secondary", "post_secondary_technical": "Post-secondary technical", "higher": "Higher education",
    "unknown": "Unknown",
}


def display_value(feature: str, value) -> str:
    """Human-readable rendering of a model input for explanations."""
    if value is None:
        return "Not recorded"
    if feature == "course_code":
        return COURSES.get(int(value), str(value))
    if feature == "application_mode":
        return APPLICATION_MODES.get(int(value), str(value))
    if feature in BINARY_FEATURES:
        if feature == "daytime_attendance":
            return "Daytime" if int(value) else "Evening"
        return "Yes" if int(value) else "No"
    if feature.endswith("_level"):
        return LEVEL_LABELS.get(str(value), str(value))
    if feature == "sem1_approval_rate":
        return f"{float(value):.0%}"
    if isinstance(value, float):
        return f"{value:.1f}" if not value.is_integer() else str(int(value))
    return str(value)


# UCI labels for qualification codes (verbatim from the UCI variable table).
PREVIOUS_QUALIFICATIONS: dict[int, str] = {
    1: "Secondary education", 2: "Higher education - bachelor's degree", 3: "Higher education - degree",
    4: "Higher education - master's", 5: "Higher education - doctorate", 6: "Frequency of higher education",
    9: "12th year of schooling - not completed", 10: "11th year of schooling - not completed",
    12: "Other - 11th year of schooling", 14: "10th year of schooling", 15: "10th year of schooling - not completed",
    19: "Basic education 3rd cycle (9th/10th/11th year) or equiv.",
    38: "Basic education 2nd cycle (6th/7th/8th year) or equiv.", 39: "Technological specialization course",
    40: "Higher education - degree (1st cycle)", 42: "Professional higher technical course",
    43: "Higher education - master (2nd cycle)",
}
PARENT_QUALIFICATIONS: dict[int, str] = {
    1: "Secondary Education - 12th Year of Schooling or Eq.", 2: "Higher Education - Bachelor's Degree",
    3: "Higher Education - Degree", 4: "Higher Education - Master's", 5: "Higher Education - Doctorate",
    6: "Frequency of Higher Education", 9: "12th Year of Schooling - Not Completed",
    10: "11th Year of Schooling - Not Completed", 11: "7th Year (Old)", 12: "Other - 11th Year of Schooling",
    13: "2nd year complementary high school course", 14: "10th Year of Schooling", 18: "General commerce course",
    19: "Basic Education 3rd Cycle (9th/10th/11th Year) or Equiv.", 20: "Complementary High School Course",
    22: "Technical-professional course", 25: "Complementary High School Course - not concluded",
    26: "7th year of schooling", 27: "2nd cycle of the general high school course",
    29: "9th Year of Schooling - Not Completed", 30: "8th year of schooling",
    31: "General Course of Administration and Commerce", 33: "Supplementary Accounting and Administration",
    34: "Unknown", 35: "Can't read or write", 36: "Can read without having a 4th year of schooling",
    37: "Basic education 1st cycle (4th/5th year) or equiv.",
    38: "Basic Education 2nd Cycle (6th/7th/8th Year) or Equiv.", 39: "Technological specialization course",
    40: "Higher education - degree (1st cycle)", 41: "Specialized higher studies course",
    42: "Professional higher technical course", 43: "Higher Education - Master (2nd cycle)",
    44: "Higher Education - Doctorate (3rd cycle)",
}
