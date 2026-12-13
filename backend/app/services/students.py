from __future__ import annotations

import re
from typing import Any

from fastapi import HTTPException, status
from pymongo import ASCENDING, DESCENDING
from pymongo.errors import DuplicateKeyError

from app.schemas.students import (
    AcademicRecordIn,
    AcademicRecordOut,
    AttendanceSummary,
    AttendanceWeek,
    StudentCreate,
    StudentDetail,
    StudentSummary,
    StudentUpdate,
)
from app.utils.mongo import as_utc, oid, utcnow

ENROLMENT_BINARY = ("daytime_attendance", "displaced", "scholarship_holder")
SORTS = {
    "name": [("last_name", ASCENDING), ("first_name", ASCENDING)],
    "risk": [("latest_risk.probability", DESCENDING)],
    "student_number": [("student_number", ASCENDING)],
    "department": [("department_code", ASCENDING), ("last_name", ASCENDING)],
}


def _enrolment_to_db(e: dict) -> dict:
    return {k: (int(v) if k in ENROLMENT_BINARY else v) for k, v in e.items()}


def _financial_to_db(f: dict) -> dict:
    return {k: (None if v is None else int(v)) for k, v in f.items()}


def _enrolment_from_db(e: dict) -> dict:
    return {k: (bool(v) if k in ENROLMENT_BINARY else v) for k, v in e.items()}


def _financial_from_db(f: dict | None) -> dict:
    f = f or {}
    return {k: (None if f.get(k) is None else bool(f[k])) for k in ("tuition_fees_up_to_date", "debtor")}


async def department_names(db) -> dict[str, str]:
    return {d["code"]: d["name"] async for d in db.departments.find({}, {"code": 1, "name": 1})}


async def _require_department(db, code: str) -> None:
    if not await db.departments.find_one({"code": code}):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Unknown department code '{code}'")


def summary(doc: dict, depts: dict[str, str], open_follow_ups: int = 0) -> StudentSummary:
    risk = doc.get("latest_risk")
    if risk:
        risk = risk | {"assessed_at": as_utc(risk["assessed_at"])}
    return StudentSummary(
        id=str(doc["_id"]), student_number=doc["student_number"], first_name=doc["first_name"],
        last_name=doc["last_name"], department_code=doc["department_code"],
        department_name=depts.get(doc["department_code"]), intake_year=doc["intake_year"],
        current_semester=doc["current_semester"], status=doc["status"], latest_risk=risk,
        open_follow_ups=open_follow_ups, attendance_rate=doc.get("attendance_rate"),
    )


async def list_students(db, *, q: str | None, department: str | None, risk_band: str | None,
                        status_: str | None, semester: int | None, sort: str, page: int,
                        page_size: int) -> tuple[list[StudentSummary], int]:
    filt: dict[str, Any] = {}
    if q:
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        filt["$or"] = [{"first_name": rx}, {"last_name": rx}, {"student_number": rx}]
    if department:
        filt["department_code"] = department
    if risk_band == "Unassessed":
        filt["latest_risk"] = None
    elif risk_band:
        filt["latest_risk.risk_band"] = risk_band
    if status_:
        filt["status"] = status_
    if semester:
        filt["current_semester"] = semester
    total = await db.students.count_documents(filt)
    cursor = (db.students.find(filt).sort(SORTS.get(sort, SORTS["name"]))
              .skip((page - 1) * page_size).limit(page_size))
    docs = await cursor.to_list(length=page_size)
    depts = await department_names(db)
    ids = [d["_id"] for d in docs]
    counts = {r["_id"]: r["n"] async for r in db.follow_ups.aggregate([
        {"$match": {"student_id": {"$in": ids}, "status": {"$in": ["open", "in_progress"]}}},
        {"$group": {"_id": "$student_id", "n": {"$sum": 1}}}])}
    return [summary(d, depts, counts.get(d["_id"], 0)) for d in docs], total


async def get_student_doc(db, student_id: str) -> dict:
    doc = await db.students.find_one({"_id": oid(student_id)})
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")
    return doc


async def detail(db, doc: dict) -> StudentDetail:
    depts = await department_names(db)
    open_n = await db.follow_ups.count_documents(
        {"student_id": doc["_id"], "status": {"$in": ["open", "in_progress"]}})
    base = summary(doc, depts, open_n).model_dump()
    return StudentDetail(**base, enrolment=_enrolment_from_db(doc["enrolment"]),
                         financial=_financial_from_db(doc.get("financial")),
                         created_at=as_utc(doc["created_at"]), updated_at=as_utc(doc["updated_at"]))


async def create_student(db, data: StudentCreate) -> dict:
    await _require_department(db, data.department_code)
    now = utcnow()
    doc = data.model_dump()
    doc["enrolment"] = _enrolment_to_db(doc["enrolment"])
    doc["financial"] = _financial_to_db(doc["financial"])
    doc.update(created_at=now, updated_at=now, latest_risk=None, attendance_rate=None)
    try:
        res = await db.students.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(status.HTTP_409_CONFLICT, "Student number already exists") from None
    doc["_id"] = res.inserted_id
    return doc


async def update_student(db, student_id: str, data: StudentUpdate) -> dict:
    changes = data.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No changes supplied")
    if "department_code" in changes:
        await _require_department(db, changes["department_code"])
    if "enrolment" in changes:
        changes["enrolment"] = _enrolment_to_db(changes["enrolment"])
    if "financial" in changes:
        changes["financial"] = _financial_to_db(changes["financial"])
    # Inputs changed, so the stored score no longer reflects the record.
    if {"enrolment", "financial"} & changes.keys():
        changes["latest_risk"] = None
    res = await db.students.find_one_and_update(
        {"_id": oid(student_id)}, {"$set": changes | {"updated_at": utcnow()}}, return_document=True)
    if res is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")
    return res


async def delete_student(db, student_id: str) -> None:
    _id = oid(student_id)
    res = await db.students.delete_one({"_id": _id})
    if res.deleted_count == 0:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")
    for coll in ("academic_records", "attendance_records", "predictions", "follow_ups"):
        await db[coll].delete_many({"student_id": _id})


# ---- Academic records -----------------------------------------------------------
async def academic_records(db, student_id) -> list[AcademicRecordOut]:
    docs = await db.academic_records.find({"student_id": student_id}).sort("semester", 1).to_list(None)
    out = []
    for d in docs:
        rate = d["units_approved"] / d["units_enrolled"] if d["units_enrolled"] else None
        out.append(AcademicRecordOut(**{k: v for k, v in d.items() if k not in ("_id", "student_id")},
                                     id=str(d["_id"]), student_id=str(student_id),
                                     approval_rate=None if rate is None else round(min(rate, 1.0), 4)))
    return out


async def upsert_academic_record(db, student_id, data: AcademicRecordIn) -> None:
    await db.academic_records.update_one(
        {"student_id": student_id, "semester": data.semester},
        {"$set": data.model_dump() | {"student_id": student_id, "updated_at": utcnow()}}, upsert=True)
    # New results change model inputs; invalidate the cached score.
    await db.students.update_one({"_id": student_id},
                                 {"$set": {"latest_risk": None, "updated_at": utcnow()}})


# ---- Attendance -------------------------------------------------------------------
async def attendance(db, student_id) -> AttendanceSummary:
    docs = await db.attendance_records.find({"student_id": student_id}).sort(
        [("semester", 1), ("week", 1)]).to_list(None)
    weeks = [AttendanceWeek(semester=d["semester"], week=d["week"],
                            sessions_scheduled=d["sessions_scheduled"], sessions_attended=d["sessions_attended"],
                            rate=round(d["sessions_attended"] / d["sessions_scheduled"], 4)
                            if d["sessions_scheduled"] else 0.0) for d in docs]
    sched = sum(w.sessions_scheduled for w in weeks)
    overall = round(sum(w.sessions_attended for w in weeks) / sched, 4) if sched else None
    return AttendanceSummary(student_id=str(student_id), overall_rate=overall, weeks=weeks,
                             source=docs[0].get("source") if docs else None)
