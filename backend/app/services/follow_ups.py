from __future__ import annotations

from fastapi import HTTPException, status

from app.schemas.risk import FollowUpCreate, FollowUpOut, FollowUpUpdate
from app.utils.mongo import as_utc, oid, to_mongo_date, utcnow


def follow_up_out(doc: dict, student: dict | None = None) -> FollowUpOut:
    due = doc.get("due_date")
    return FollowUpOut(
        id=str(doc["_id"]), student_id=str(doc["student_id"]),
        student_number=student["student_number"] if student else None,
        student_name=f"{student['first_name']} {student['last_name']}" if student else None,
        type=doc["type"], status=doc["status"], notes=doc["notes"], outcome=doc.get("outcome"),
        due_date=due.date() if due else None, assigned_to=doc.get("assigned_to"),
        prediction_id=str(doc["prediction_id"]) if doc.get("prediction_id") else None,
        created_by=doc["created_by"], created_at=as_utc(doc["created_at"]), updated_at=as_utc(doc["updated_at"]),
    )


async def create(db, student: dict, data: FollowUpCreate, actor: str) -> FollowUpOut:
    pred_id = None
    if data.prediction_id:
        pred_id = oid(data.prediction_id)
        if not await db.predictions.find_one({"_id": pred_id, "student_id": student["_id"]}):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Prediction does not belong to this student")
    if data.assigned_to and not await db.users.find_one({"email": data.assigned_to.lower(), "is_active": True}):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Assignee is not an active user")
    now = utcnow()
    doc = {"student_id": student["_id"], "type": data.type, "status": "open", "notes": data.notes,
           "outcome": None, "due_date": to_mongo_date(data.due_date),
           "assigned_to": data.assigned_to.lower() if data.assigned_to else actor,
           "prediction_id": pred_id, "created_by": actor, "created_at": now, "updated_at": now}
    res = await db.follow_ups.insert_one(doc)
    doc["_id"] = res.inserted_id
    return follow_up_out(doc, student)


async def update(db, follow_up_id: str, data: FollowUpUpdate) -> FollowUpOut:
    changes = data.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No changes supplied")
    if "due_date" in changes:
        changes["due_date"] = to_mongo_date(changes["due_date"])
    if changes.get("assigned_to"):
        changes["assigned_to"] = changes["assigned_to"].lower()
    current = await db.follow_ups.find_one({"_id": oid(follow_up_id)})
    if current is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Follow-up not found")
    if changes.get("status") == "completed" and not (changes.get("outcome") or current.get("outcome")):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Record an outcome when completing")
    doc = await db.follow_ups.find_one_and_update(
        {"_id": current["_id"]}, {"$set": changes | {"updated_at": utcnow()}}, return_document=True)
    student = await db.students.find_one({"_id": doc["student_id"]})
    return follow_up_out(doc, student)


async def list_for_student(db, student: dict) -> list[FollowUpOut]:
    docs = await db.follow_ups.find({"student_id": student["_id"]}).sort("created_at", -1).to_list(None)
    return [follow_up_out(d, student) for d in docs]


async def list_all(db, *, status_: str | None, assigned_to: str | None, page: int, page_size: int):
    filt = {}
    if status_:
        filt["status"] = status_
    if assigned_to:
        filt["assigned_to"] = assigned_to.lower()
    total = await db.follow_ups.count_documents(filt)
    docs = await (db.follow_ups.find(filt).sort([("due_date", 1), ("created_at", -1)])
                  .skip((page - 1) * page_size).limit(page_size).to_list(None))
    students = {s["_id"]: s async for s in db.students.find({"_id": {"$in": [d["student_id"] for d in docs]}})}
    return [follow_up_out(d, students.get(d["student_id"])) for d in docs], total
