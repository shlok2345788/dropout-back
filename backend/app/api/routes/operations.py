"""Follow-ups, batch assessment, analytics, departments and report exports."""
from typing import Literal

from fastapi import APIRouter, Depends, Request, Response

from app.api.deps import DB, Pagination, require
from app.core.security import Perm, has_permission
from app.schemas.common import Page
from app.schemas.risk import BatchRunOut, FollowUpOut, FollowUpUpdate
from app.services import analytics, audit, follow_ups, reports, risk

router = APIRouter(prefix="/api", tags=["operations"])


# ---- Follow-ups --------------------------------------------------------------------
@router.get("/follow-ups", response_model=Page[FollowUpOut])
async def list_follow_ups(db: DB, paging: Pagination,
                          status: Literal["open", "in_progress", "completed", "cancelled"] | None = None,
                          mine: bool = False, user=Depends(require(Perm.FOLLOWUPS_READ, Perm.STUDENTS_READ))):
    page, size = paging
    items, total = await follow_ups.list_all(db, status_=status, assigned_to=user["email"] if mine else None,
                                             page=page, page_size=size)
    return Page(items=items, total=total, page=page, page_size=size)


@router.patch("/follow-ups/{follow_up_id}", response_model=FollowUpOut)
async def update_follow_up(follow_up_id: str, body: FollowUpUpdate, request: Request, db: DB,
                           actor=Depends(require(Perm.FOLLOWUPS_WRITE))):
    out = await follow_ups.update(db, follow_up_id, body)
    await audit.record(db, actor=actor["email"], action="follow_up.update", resource="follow_up",
                       resource_id=follow_up_id, details=body.model_dump(exclude_unset=True, mode="json",
                                                                         exclude={"notes", "outcome"}),
                       request=request)
    return out


# ---- Batch assessment -----------------------------------------------------------------
@router.post("/predictions/batch", response_model=BatchRunOut, status_code=201)
async def batch_assess(request: Request, db: DB, actor=Depends(require(Perm.PREDICTIONS_RUN))):
    run = await risk.assess_all_active(db, actor["email"])
    await audit.record(db, actor=actor["email"], action="prediction.batch", resource="prediction_run",
                       resource_id=run.run_id, details={"scored": run.scored, "by_band": run.by_band},
                       request=request)
    return run


# ---- Analytics (aggregates only) ------------------------------------------------------
AnalyticsUser = Depends(require(Perm.ANALYTICS_READ))


@router.get("/analytics/overview")
async def overview(db: DB, _=AnalyticsUser):
    return await analytics.overview(db)


@router.get("/analytics/risk-trend")
async def risk_trend(db: DB, _=AnalyticsUser):
    return await analytics.risk_trend(db)


@router.get("/analytics/departments")
async def departments(db: DB, _=AnalyticsUser):
    return await analytics.departments(db)


@router.get("/analytics/semesters")
async def semesters(db: DB, _=AnalyticsUser):
    return await analytics.semesters(db)


@router.get("/analytics/attendance")
async def attendance(db: DB, _=AnalyticsUser):
    return await analytics.attendance(db)


@router.get("/analytics/academic")
async def academic(db: DB, _=AnalyticsUser):
    return await analytics.academic(db)


@router.get("/analytics/alerts")
async def alerts(db: DB, user=AnalyticsUser):
    data = await analytics.alerts(db)
    if not has_permission(user["role"], Perm.STUDENTS_READ):
        data["high_risk_without_follow_up"] = []  # aggregate-only roles see counts, not names
    return data


@router.get("/analytics/recent-assessments")
async def recent(db: DB, _=Depends(require(Perm.STUDENTS_READ, Perm.PREDICTIONS_READ))):
    return await analytics.recent_assessments(db)


@router.get("/reference")
async def reference(_=Depends(require(Perm.MODELS_READ))):
    """Code tables used by forms and profile views (UCI dataset codes)."""
    from app.ml import schema as sc

    def opts(d: dict[int, str]) -> list[dict]:
        return [{"code": k, "label": v} for k, v in d.items()]
    return {"application_modes": opts(sc.APPLICATION_MODES),
            "previous_qualifications": opts(sc.PREVIOUS_QUALIFICATIONS),
            "parent_qualifications": opts(sc.PARENT_QUALIFICATIONS),
            "feature_labels": sc.FEATURE_LABELS}


@router.get("/departments")
async def list_departments(db: DB, _=AnalyticsUser):
    return [{"code": d["code"], "name": d["name"]} async for d in db.departments.find({}).sort("name", 1)]


# ---- Exports ------------------------------------------------------------------------------
def _csv_response(data: bytes, name: str) -> Response:
    return Response(data, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/reports/students.csv")
async def export_students(request: Request, db: DB, risk_band: Literal["Low", "Medium", "High"] | None = None,
                          department: str | None = None,
                          actor=Depends(require(Perm.REPORTS_EXPORT, Perm.STUDENTS_READ))):
    data = await reports.students_csv(db, risk_band, department)
    await audit.record(db, actor=actor["email"], action="report.students_csv",
                       details={"risk_band": risk_band, "department": department}, request=request)
    return _csv_response(data, "student-risk-register.csv")


@router.get("/reports/departments.csv")
async def export_departments(request: Request, db: DB, actor=Depends(require(Perm.REPORTS_EXPORT))):
    await audit.record(db, actor=actor["email"], action="report.departments_csv", request=request)
    return _csv_response(await reports.departments_csv(db), "department-risk-report.csv")


@router.get("/reports/semesters.csv")
async def export_semesters(request: Request, db: DB, actor=Depends(require(Perm.REPORTS_EXPORT))):
    await audit.record(db, actor=actor["email"], action="report.semesters_csv", request=request)
    return _csv_response(await reports.semesters_csv(db), "semester-risk-report.csv")


@router.get("/reports/follow-ups.csv")
async def export_follow_ups(request: Request, db: DB,
                            actor=Depends(require(Perm.REPORTS_EXPORT, Perm.FOLLOWUPS_READ))):
    await audit.record(db, actor=actor["email"], action="report.follow_ups_csv", request=request)
    return _csv_response(await reports.follow_ups_csv(db), "follow-ups.csv")
