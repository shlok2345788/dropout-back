"""ML model performance, versions, retraining and activation."""
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response

from app.api.deps import DB, require
from app.core.security import Perm
from app.services import audit, reports, risk
from app.utils.mongo import as_utc, utcnow

router = APIRouter(prefix="/api/models", tags=["models"])


@router.get("")
async def list_models(db: DB, _=Depends(require(Perm.MODELS_READ))):
    active = risk.store().registry.active()
    return [{"version": m["version"], "stage": m["stage"], "model_type": m["model_type"],
             "created_at": m["created_at"], "is_active": active.get(m["stage"]) == m["version"],
             "test_roc_auc": m["test"]["medium"]["roc_auc"], "test_pr_auc": m["test"]["medium"]["pr_auc"],
             "thresholds": m["thresholds"]}
            for m in sorted(risk.store().registry.list_versions(), key=lambda m: m["created_at"], reverse=True)]


@router.get("/active")
async def active_models(_=Depends(require(Perm.MODELS_READ))):
    return {stage: risk.public_metadata(m.metadata) for stage, m in risk.store().models.items()}


@router.get("/jobs")
async def training_jobs(db: DB, _=Depends(require(Perm.MODELS_MANAGE))):
    docs = await db.training_jobs.find({}).sort("created_at", -1).limit(10).to_list(None)
    return [{"id": d["_id"], "status": d["status"], "created_by": d["created_by"],
             "created_at": as_utc(d["created_at"]), "finished_at": as_utc(d.get("finished_at")),
             "versions": d.get("versions", []), "error": d.get("error")} for d in docs]


@router.post("/retrain", status_code=202)
async def retrain(background: BackgroundTasks, request: Request, db: DB,
                  actor=Depends(require(Perm.MODELS_MANAGE))):
    if await db.training_jobs.find_one({"status": {"$in": ["queued", "running"]}}):
        raise HTTPException(409, "A training job is already in progress")
    job_id = uuid.uuid4().hex
    await db.training_jobs.insert_one({"_id": job_id, "status": "queued", "created_by": actor["email"],
                                       "created_at": utcnow()})
    background.add_task(risk.run_training_job, db, job_id)
    await audit.record(db, actor=actor["email"], action="model.retrain", resource="training_job",
                       resource_id=job_id, request=request)
    return {"job_id": job_id, "status": "queued",
            "note": "New versions are registered but not activated. Review metrics, then activate."}


@router.get("/{version}")
async def get_model(version: str, _=Depends(require(Perm.MODELS_READ))):
    try:
        return risk.public_metadata(risk.store().registry.load_metadata(version))
    except FileNotFoundError:
        raise HTTPException(404, "Model version not found") from None


@router.get("/{version}/report.pdf")
async def model_report(version: str, request: Request, db: DB, actor=Depends(require(Perm.MODELS_READ))):
    try:
        meta = risk.store().registry.load_metadata(version)
    except FileNotFoundError:
        raise HTTPException(404, "Model version not found") from None
    await audit.record(db, actor=actor["email"], action="report.model_pdf", resource="model",
                       resource_id=version, request=request)
    return Response(reports.model_pdf(meta), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="model-{version}.pdf"'})


@router.post("/{version}/activate", status_code=204)
async def activate(version: str, request: Request, db: DB, actor=Depends(require(Perm.MODELS_MANAGE))):
    await risk.activate_version(db, version)
    await audit.record(db, actor=actor["email"], action="model.activate", resource="model",
                       resource_id=version, request=request)
