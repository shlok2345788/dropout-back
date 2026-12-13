"""Versioned, idempotent database migrations.

Each migration runs once; applied ids are recorded in the `_migrations` collection.
Add new migrations to the end of MIGRATIONS — never edit one that has shipped.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from pymongo import ASCENDING, DESCENDING
from pymongo.errors import OperationFailure

from app.ml.schema import COURSES

log = logging.getLogger(__name__)

BINARY = {"bsonType": "int", "enum": [0, 1]}

STUDENT_VALIDATOR = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["student_number", "first_name", "last_name", "department_code", "status",
                     "intake_year", "current_semester", "enrolment"],
        "properties": {
            "student_number": {"bsonType": "string", "minLength": 3, "maxLength": 32},
            "status": {"enum": ["active", "withdrawn", "graduated"]},
            "department_code": {"bsonType": "string"},
            "intake_year": {"bsonType": "int", "minimum": 1990, "maximum": 2100},
            "current_semester": {"bsonType": "int", "minimum": 1, "maximum": 12},
            "enrolment": {
                "bsonType": "object",
                "required": ["admission_grade", "previous_qualification_grade", "age_at_enrollment",
                             "application_order", "application_mode", "previous_qualification",
                             "mother_qualification", "father_qualification", "daytime_attendance",
                             "displaced", "scholarship_holder"],
                "properties": {
                    "admission_grade": {"bsonType": ["double", "int"], "minimum": 0, "maximum": 200},
                    "previous_qualification_grade": {"bsonType": ["double", "int"], "minimum": 0, "maximum": 200},
                    "age_at_enrollment": {"bsonType": "int", "minimum": 15, "maximum": 80},
                    "application_order": {"bsonType": "int", "minimum": 0, "maximum": 9},
                    "daytime_attendance": BINARY, "displaced": BINARY, "scholarship_holder": BINARY,
                },
            },
        },
    }
}

ACADEMIC_VALIDATOR = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["student_id", "semester", "units_enrolled", "units_approved", "grade_avg"],
        "properties": {
            "semester": {"bsonType": "int", "minimum": 1, "maximum": 12},
            "units_enrolled": {"bsonType": "int", "minimum": 0, "maximum": 40},
            "units_approved": {"bsonType": "int", "minimum": 0, "maximum": 40},
            "grade_avg": {"bsonType": ["double", "int"], "minimum": 0, "maximum": 20},
        },
    }
}


async def _validator(db, name: str, validator: dict) -> None:
    existing = await db.list_collection_names()
    try:
        if name in existing:
            await db.command({"collMod": name, "validator": validator, "validationLevel": "moderate"})
        else:
            await db.create_collection(name, validator=validator)
    except (OperationFailure, NotImplementedError, TypeError) as exc:
        # mongomock (in-memory dev DB) does not support validators; Pydantic still validates.
        log.debug("validator for %s not applied: %s", name, exc)
        if name not in existing:
            try:
                await db.create_collection(name)
            except Exception:
                pass


async def m001_indexes(db) -> None:
    await db.users.create_index("email", unique=True)
    await db.departments.create_index("code", unique=True)
    await db.students.create_index("student_number", unique=True)
    await db.students.create_index([("department_code", ASCENDING), ("status", ASCENDING)])
    await db.students.create_index("latest_risk.risk_band")
    await db.students.create_index([("last_name", ASCENDING), ("first_name", ASCENDING)])
    await db.academic_records.create_index([("student_id", ASCENDING), ("semester", ASCENDING)], unique=True)
    await db.attendance_records.create_index(
        [("student_id", ASCENDING), ("semester", ASCENDING), ("week", ASCENDING)], unique=True)
    await db.predictions.create_index([("student_id", ASCENDING), ("created_at", DESCENDING)])
    await db.predictions.create_index("run_id")
    await db.prediction_runs.create_index("created_at")
    await db.follow_ups.create_index([("student_id", ASCENDING), ("created_at", DESCENDING)])
    await db.follow_ups.create_index([("status", ASCENDING), ("due_date", ASCENDING)])
    await db.model_versions.create_index("version", unique=True)
    await db.audit_logs.create_index([("at", DESCENDING)])
    await db.audit_logs.create_index([("actor", ASCENDING), ("at", DESCENDING)])
    await db.settings.create_index("key", unique=True)


async def m002_validators(db) -> None:
    await _validator(db, "students", STUDENT_VALIDATOR)
    await _validator(db, "academic_records", ACADEMIC_VALIDATOR)


async def m003_departments(db) -> None:
    for code, name in COURSES.items():
        await db.departments.update_one(
            {"code": str(code)}, {"$setOnInsert": {"code": str(code), "name": name}}, upsert=True)


MIGRATIONS = [
    ("001_indexes", m001_indexes),
    ("002_validators", m002_validators),
    ("003_departments", m003_departments),
]


async def run_migrations(db) -> list[str]:
    applied = {d["_id"] async for d in db._migrations.find({}, {"_id": 1})}
    ran = []
    for mid, fn in MIGRATIONS:
        if mid in applied:
            continue
        await fn(db)
        await db._migrations.insert_one({"_id": mid, "applied_at": datetime.now(timezone.utc)})
        ran.append(mid)
        log.info("migration applied: %s", mid)
    return ran
