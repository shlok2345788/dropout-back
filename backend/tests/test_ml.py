from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.ml.dataset import engineer_features, load_raw, training_frame, validate
from app.ml.prediction import ModelStore, Thresholds, choose_stage, validate_thresholds
from app.ml.registry import Registry
from app.ml.schema import STAGES, stage_features

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "raw" / "uci_dropout_697.csv"
REGISTRY = ROOT / "model_registry"

needs_models = pytest.mark.skipif(not (REGISTRY / "active.json").exists(),
                                  reason="run `python -m scripts.train` first")


@pytest.fixture(scope="module")
def raw():
    return load_raw(DATA)


@pytest.fixture(scope="module")
def store():
    s = ModelStore(Registry(REGISTRY))
    s.reload()
    return s


def test_dataset_validates(raw):
    report = validate(raw)
    assert report.ok
    assert report.rows == 4424


def test_training_frame_excludes_enrolled(raw):
    labelled, y, enrolled = training_frame(raw)
    assert set(labelled.target) == {"Dropout", "Graduate"}
    assert len(enrolled) == 794
    assert y.sum() == 1421


def test_approval_rate_handles_zero_enrolled():
    df = pd.DataFrame([{"previous_qualification": 1, "mother_qualification": 1, "father_qualification": 1,
                        "course_code": 9500, "application_mode": 1,
                        "sem1_units_enrolled": 0, "sem1_units_approved": 0}])
    out = engineer_features(df)
    assert out.sem1_approval_rate.iloc[0] == 0.0


def test_unknown_qualification_code_maps_to_unknown():
    df = pd.DataFrame([{"previous_qualification": 999, "mother_qualification": 999, "father_qualification": 34,
                        "course_code": 9500, "application_mode": 1}])
    out = engineer_features(df)
    assert out.previous_qualification_level.iloc[0] == "unknown"
    assert out.father_education_level.iloc[0] == "unknown"


def test_protected_attributes_are_never_model_inputs():
    for stage in STAGES:
        feats = stage_features(stage)
        for banned in ("gender", "nationality", "marital_status", "international",
                       "educational_special_needs", "sem2_units_approved", "sem2_grade_avg"):
            assert banned not in feats


def test_threshold_bands():
    th = Thresholds(medium=0.3, high=0.6)
    assert th.band(0.1) == "Low"
    assert th.band(0.3) == "Medium"
    assert th.band(0.59) == "Medium"
    assert th.band(0.6) == "High"


def test_choose_stage():
    base = {"admission_grade": 120}
    assert choose_stage(base) == "enrolment"
    full = base | {"sem1_units_credited": 0, "sem1_units_enrolled": 6, "sem1_units_evaluations": 6,
                   "sem1_units_approved": 6, "sem1_grade_avg": 13.0, "sem1_units_without_evaluations": 0,
                   "tuition_fees_up_to_date": 1, "debtor": 0}
    assert choose_stage(full) == "semester_1"
    assert choose_stage(full | {"sem1_grade_avg": None}) == "enrolment"


@needs_models
def test_inference_matches_training_pipeline(raw, store):
    """The served path (dict -> engineer -> pipeline) must equal the training path."""
    labelled, _, _ = training_frame(raw)
    model = store.get("semester_1")
    rows = raw[raw.target != "Enrolled"].head(25).to_dict(orient="records")
    served = np.array([model.predict(r, explain=False)["probability"] for r in rows])
    direct = model.pipeline.predict_proba(labelled.head(25)[model.features])[:, 1]
    np.testing.assert_allclose(served, direct, atol=1e-4)


@needs_models
def test_prediction_has_explanation_and_follow_up(raw, store):
    row = raw[raw.target == "Enrolled"].iloc[0].to_dict()
    result = store.for_record(row).predict(row)
    assert 0.0 <= result["probability"] <= 1.0
    assert result["risk_band"] in {"Low", "Medium", "High"}
    assert result["stage"] == "semester_1"
    assert 1 <= len(result["factors"]) <= 6
    assert all(f["direction"] in {"increases_risk", "reduces_risk"} for f in result["factors"])
    if result["risk_band"] != "Low":
        assert result["suggested_follow_up"]


@needs_models
def test_unseen_programme_code_does_not_crash(raw, store):
    row = raw.iloc[0].to_dict() | {"course_code": 12345}
    result = store.get("enrolment").predict(row)
    assert 0.0 <= result["probability"] <= 1.0


@needs_models
def test_threshold_validation(store):
    meta = store.get("semester_1").metadata
    out = validate_thresholds(meta, 0.2, 0.6)
    assert out["high"]["precision"] >= out["medium"]["precision"]
    assert out["medium"]["recall"] >= out["high"]["recall"]
    with pytest.raises(ValueError):
        validate_thresholds(meta, 0.6, 0.2)
