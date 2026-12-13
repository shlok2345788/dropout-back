from typing import Literal

from fastapi import APIRouter, Depends, Query, Request, Response

from app.api.deps import DB, Pagination, require
from app.core.security import Perm
from app.schemas.common import Page
from app.schemas.risk import FollowUpCreate, FollowUpOut, PredictionOut
from app.schemas.students import (
    AcademicRecordIn,
    AcademicRecordOut,
    AttendanceSummary,
    StudentCreate,
    StudentDetail,
    StudentSummary,
    StudentUpdate,
)
from app.services import audit, follow_ups, reports, risk, students
from app.services.students import department_names

router = APIRouter(prefix="/api/students", tags=["students"])


@router.get("", response_model=Page[StudentSummary])
async def list_students(
    db: DB, paging: Pagination,
    q: str | None = Query(None, max_length=80, description="Name or student number"),
    department: str | None = None,
    risk_band: Literal["Low", "Medium", "High", "Unassessed"] | None = None,
    status: Literal["active", "withdrawn", "graduated"] | None = "active",
    semester: int | None = Query(None, ge=1, le=12),
    sort: Literal["name", "risk", "student_number", "department"] = "name",
    _=Depends(require(Perm.STUDENTS_READ)),
):
    page, size = paging
    items, total = await students.list_students(db, q=q, department=department, risk_band=risk_band,
                                                status_=status, semester=semester, sort=sort,
                                                page=page, page_size=size)
    return Page(items=items, total=total, page=page, page_size=size)


@router.post("", response_model=StudentDetail, status_code=201)
async def create_student(body: StudentCreate, request: Request, db: DB,
                         actor=Depends(require(Perm.STUDENTS_WRITE))):
    doc = await students.create_student(db, body)
    await audit.record(db, actor=actor["email"], action="student.create", resource="student",
                       resource_id=str(doc["_id"]), request=request)
    return await students.detail(db, doc)


@router.get("/{student_id}", response_model=StudentDetail)
async def get_student(student_id: str, request: Request, db: DB, actor=Depends(require(Perm.STUDENTS_READ))):
    doc = await students.get_student_doc(db, student_id)
    await audit.record(db, actor=actor["email"], action="student.view", resource="student",
                       resource_id=student_id, request=request)
    return await students.detail(db, doc)


@router.patch("/{student_id}", response_model=StudentDetail)
async def update_student(student_id: str, body: StudentUpdate, request: Request, db: DB,
                         actor=Depends(require(Perm.STUDENTS_WRITE))):
    doc = await students.update_student(db, student_id, body)
    await audit.record(db, actor=actor["email"], action="student.update", resource="student",
                       resource_id=student_id, details={"fields": sorted(body.model_dump(exclude_unset=True))},
                       request=request)
    return await students.detail(db, doc)


@router.delete("/{student_id}", status_code=204)
async def delete_student(student_id: str, request: Request, db: DB, actor=Depends(require(Perm.STUDENTS_WRITE))):
    await students.delete_student(db, student_id)
    await audit.record(db, actor=actor["email"], action="student.delete", resource="student",
                       resource_id=student_id, request=request)


@router.get("/{student_id}/academic-records", response_model=list[AcademicRecordOut])
async def academic_records(student_id: str, db: DB, _=Depends(require(Perm.STUDENTS_READ))):
    doc = await students.get_student_doc(db, student_id)
    return await students.academic_records(db, doc["_id"])


@router.put("/{student_id}/academic-records", response_model=list[AcademicRecordOut])
async def upsert_academic_record(student_id: str, body: AcademicRecordIn, request: Request, db: DB,
                                 actor=Depends(require(Perm.STUDENTS_WRITE))):
    doc = await students.get_student_doc(db, student_id)
    await students.upsert_academic_record(db, doc["_id"], body)
    await audit.record(db, actor=actor["email"], action="student.academic_record", resource="student",
                       resource_id=student_id, details={"semester": body.semester}, request=request)
    return await students.academic_records(db, doc["_id"])


@router.get("/{student_id}/attendance", response_model=AttendanceSummary)
async def attendance(student_id: str, db: DB, _=Depends(require(Perm.STUDENTS_READ))):
    doc = await students.get_student_doc(db, student_id)
    return await students.attendance(db, doc["_id"])


@router.get("/{student_id}/predictions", response_model=list[PredictionOut])
async def prediction_history(student_id: str, db: DB, _=Depends(require(Perm.STUDENTS_READ, Perm.PREDICTIONS_READ))):
    doc = await students.get_student_doc(db, student_id)
    return await risk.history(db, doc["_id"])


@router.post("/{student_id}/predictions", response_model=PredictionOut, status_code=201)
async def run_prediction(student_id: str, request: Request, db: DB,
                         actor=Depends(require(Perm.STUDENTS_READ, Perm.PREDICTIONS_RUN))):
    doc = await students.get_student_doc(db, student_id)
    pred = await risk.assess_student(db, doc, actor["email"])
    await audit.record(db, actor=actor["email"], action="prediction.run", resource="student",
                       resource_id=student_id, details={"risk_band": pred["risk_band"],
                                                        "model_version": pred["model_version"]}, request=request)
    return risk.prediction_out(pred)


@router.get("/{student_id}/follow-ups", response_model=list[FollowUpOut])
async def student_follow_ups(student_id: str, db: DB, _=Depends(require(Perm.STUDENTS_READ, Perm.FOLLOWUPS_READ))):
    doc = await students.get_student_doc(db, student_id)
    return await follow_ups.list_for_student(db, doc)


@router.post("/{student_id}/follow-ups", response_model=FollowUpOut, status_code=201)
async def create_follow_up(student_id: str, body: FollowUpCreate, request: Request, db: DB,
                           actor=Depends(require(Perm.STUDENTS_READ, Perm.FOLLOWUPS_WRITE))):
    doc = await students.get_student_doc(db, student_id)
    out = await follow_ups.create(db, doc, body, actor["email"])
    await audit.record(db, actor=actor["email"], action="follow_up.create", resource="follow_up",
                       resource_id=out.id, details={"student_id": student_id, "type": body.type}, request=request)
    return out


@router.get("/{student_id}/report.pdf")
async def student_report(student_id: str, request: Request, db: DB,
                         actor=Depends(require(Perm.STUDENTS_READ, Perm.REPORTS_EXPORT))):
    doc = await students.get_student_doc(db, student_id)
    pred = None
    if doc.get("latest_risk"):
        p = await db.predictions.find_one({"_id": doc["latest_risk"]["prediction_id"]})
        pred = p and risk.prediction_out(p).model_dump()
    pdf = reports.student_pdf(doc, (await department_names(db)).get(doc["department_code"]), pred,
                              await follow_ups.list_for_student(db, doc),
                              await students.academic_records(db, doc["_id"]), actor["email"])
    await audit.record(db, actor=actor["email"], action="report.student_pdf", resource="student",
                       resource_id=student_id, request=request)
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="assessment-{doc["student_number"]}.pdf"'})
