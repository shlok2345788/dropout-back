"""Risk assessment: builds model inputs from stored records, scores, stores history."""
from __future__ import annotations

import asyncio
import logging
import uuid
from collections import Counter
from typing import Any

from bson import ObjectId
from fastapi import HTTPException, status

from app.core.config import get_settings
from app.ml.prediction import ModelStore, Thresholds, choose_stage, validate_thresholds
from app.ml.registry import Registry
from app.schemas.risk import BatchRunOut, PredictionOut
from app.utils.mongo import as_utc, utcnow

log = logging.getLogger(__name__)
THRESHOLDS_KEY = "risk_thresholds"

_store: ModelStore | None = None


def store() -> ModelStore:
    global _store
    if _store is None:
        _store = ModelStore(Registry(get_settings().model_registry_dir))
        _store.reload()
    return _store


def reset_store() -> None:
    global _store
    _store = None


# ---- Thresholds ---------------------------------------------------------------------
async def thresholds_for(db, stage: str) -> tuple[Thresholds, str]:
    """Configured thresholds if validated for the active model version, else model defaults."""
    model = store().get(stage)
    doc = await db.settings.find_one({"key": THRESHOLDS_KEY})
    cfg = (doc or {}).get("value", {}).get(stage)
    if cfg and cfg.get("model_version") == model.version:
        return Thresholds(cfg["medium"], cfg["high"]), "configured"
    return model.default_thresholds, "model_default"


async def threshold_settings(db) -> dict:
    out = {}
    for stage, model in store().models.items():
        th, source = await thresholds_for(db, stage)
        out[stage] = {
            "medium": th.medium, "high": th.high, "source": source, "model_version": model.version,
            "model_defaults": {"medium": model.default_thresholds.medium, "high": model.default_thresholds.high},
            "validation": validate_thresholds(model.metadata, th.medium, th.high),
        }
    doc = await db.settings.find_one({"key": THRESHOLDS_KEY})
    return {"stages": out, "updated_by": (doc or {}).get("updated_by"),
            "updated_at": as_utc((doc or {}).get("updated_at"))}


async def save_thresholds(db, values: dict[str, dict], actor: str) -> dict:
    stored = {}
    for stage, pair in values.items():
        model = store().get(stage)
        validate_thresholds(model.metadata, pair["medium"], pair["high"])
        stored[stage] = {"medium": pair["medium"], "high": pair["high"], "model_version": model.version}
    await db.settings.update_one({"key": THRESHOLDS_KEY},
                                 {"$set": {"value": stored, "updated_by": actor, "updated_at": utcnow()}},
                                 upsert=True)
    return await threshold_settings(db)


# ---- Inputs ----------------------------------------------------------------------------
async def model_record(db, student: dict) -> dict[str, Any]:
    """Flatten stored data into the model's raw input fields."""
    record: dict[str, Any] = dict(student["enrolment"])
    record["course_code"] = int(student["department_code"])
    fin = student.get("financial") or {}
    record["tuition_fees_up_to_date"] = fin.get("tuition_fees_up_to_date")
    record["debtor"] = fin.get("debtor")
    sem1 = await db.academic_records.find_one({"student_id": student["_id"], "semester": 1})
    if sem1:
        record.update({
            "sem1_units_credited": sem1["units_credited"], "sem1_units_enrolled": sem1["units_enrolled"],
            "sem1_units_evaluations": sem1["units_evaluations"], "sem1_units_approved": sem1["units_approved"],
            "sem1_grade_avg": sem1["grade_avg"], "sem1_units_without_evaluations": sem1["units_without_evaluations"],
        })
    return record


def prediction_out(doc: dict) -> PredictionOut:
    return PredictionOut(**{k: v for k, v in doc.items() if k not in ("_id", "student_id", "created_at")},
                         id=str(doc["_id"]), student_id=str(doc["student_id"]), created_at=as_utc(doc["created_at"]))


async def _store_prediction(db, student: dict, result: dict, actor: str, run_id: str | None) -> dict:
    now = utcnow()
    doc = {"student_id": student["_id"], **result, "run_id": run_id, "created_at": now, "created_by": actor}
    res = await db.predictions.insert_one(doc)
    doc["_id"] = res.inserted_id
    await db.students.update_one({"_id": student["_id"]}, {"$set": {"latest_risk": {
        "probability": result["probability"], "risk_band": result["risk_band"], "stage": result["stage"],
        "model_version": result["model_version"], "assessed_at": now, "prediction_id": res.inserted_id}}})
    return doc


async def assess_student(db, student: dict, actor: str) -> dict:
    record = await model_record(db, student)
    stage = choose_stage(record)
    try:
        model = store().get(stage)
    except LookupError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from None
    th, _ = await thresholds_for(db, stage)
    result = await asyncio.to_thread(model.predict, record, th, True)
    return await _store_prediction(db, student, result, actor, None)


async def assess_all_active(db, actor: str) -> BatchRunOut:
    """Score every active student. Explanations are stored too, so detail views match."""
    run_id = uuid.uuid4().hex
    bands, stages = Counter(), Counter()
    scored = skipped = 0
    thresholds = {}
    async for student in db.students.find({"status": "active"}):
        record = await model_record(db, student)
        stage = choose_stage(record)
        try:
            model = store().get(stage)
        except LookupError:
            skipped += 1
            continue
        if stage not in thresholds:
            thresholds[stage], _ = await thresholds_for(db, stage)
        result = await asyncio.to_thread(model.predict, record, thresholds[stage], True)
        await _store_prediction(db, student, result, actor, run_id)
        bands[result["risk_band"]] += 1
        stages[stage] += 1
        scored += 1
    now = utcnow()
    run = {"run_id": run_id, "scored": scored, "skipped": skipped, "by_band": dict(bands),
           "by_stage": dict(stages), "created_at": now, "created_by": actor,
           "model_versions": {s: m.version for s, m in store().models.items()}}
    await db.prediction_runs.insert_one(dict(run))
    return BatchRunOut(**run)


async def history(db, student_id: ObjectId, limit: int = 20) -> list[PredictionOut]:
    docs = await db.predictions.find({"student_id": student_id}).sort("created_at", -1).limit(limit).to_list(None)
    return [prediction_out(d) for d in docs]


# ---- Model management -------------------------------------------------------------------
def public_metadata(meta: dict) -> dict:
    """Metadata without the raw held-out predictions."""
    return {k: v for k, v in meta.items() if k != "test_predictions"}


async def sync_model_versions(db) -> None:
    """Mirror registry metadata into MongoDB so versions are queryable and auditable."""
    registry = store().registry
    active = registry.active()
    for meta in registry.list_versions():
        await db.model_versions.update_one(
            {"version": meta["version"]},
            {"$set": {"version": meta["version"], "stage": meta["stage"], "model_type": meta["model_type"],
                      "created_at": meta["created_at"], "dataset_sha256": meta["dataset"]["sha256"],
                      "test_roc_auc": meta["test"]["medium"]["roc_auc"],
                      "test_pr_auc": meta["test"]["medium"]["pr_auc"],
                      "is_active": active.get(meta["stage"]) == meta["version"]}},
            upsert=True)


async def run_training_job(db, job_id: str) -> None:
    from app.ml.dataset import file_sha256, load_raw, validate
    from app.ml.schema import STAGES
    from app.ml.training import train_stage

    DATA = get_settings().data_dir / "raw" / "uci_dropout_697.csv"
    await db.training_jobs.update_one({"_id": job_id}, {"$set": {"status": "running", "started_at": utcnow()}})
    try:
        def _train() -> list[str]:
            raw = load_raw(DATA)
            if not validate(raw).ok:
                raise ValueError("dataset validation failed")
            sha = file_sha256(DATA)
            versions = []
            for stage in STAGES:
                bundle, meta = train_stage(raw, stage, sha, log=log.info)
                version = store().registry.new_version_id(stage)
                meta["version"] = version
                store().registry.save(version, bundle, meta)
                versions.append(version)
            return versions

        versions = await asyncio.to_thread(_train)
        await sync_model_versions(db)
        await db.training_jobs.update_one({"_id": job_id}, {"$set": {
            "status": "completed", "finished_at": utcnow(), "versions": versions}})
    except Exception as exc:  # recorded for the admin; not re-raised from a background task
        log.exception("training job %s failed", job_id)
        await db.training_jobs.update_one({"_id": job_id}, {"$set": {
            "status": "failed", "finished_at": utcnow(), "error": str(exc)[:500]}})


async def activate_version(db, version: str) -> None:
    registry = store().registry
    try:
        registry.activate(version)
    except FileNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Model version not found") from None
    await asyncio.to_thread(store().reload)
    await sync_model_versions(db)
