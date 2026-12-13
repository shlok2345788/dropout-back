"""Seed a demonstration database from the UCI dataset.

What is real and what is synthetic:
  REAL (anonymised UCI rows): enrolment data, programme, financial status, semester results,
      and — for historical students only — the final outcome (graduated / withdrawn).
  SYNTHETIC: names, student numbers, intake years, current semester and ALL attendance records.

Active students are the model's held-out test rows (never seen in training). Their real outcomes
are not loaded. Historical students are the training rows. 'Enrolled' rows are not used.

Usage:
  python -m scripts.seed_demo              # refuses if students already exist
  python -m scripts.seed_demo --reset      # wipes demo collections first (asks for confirmation)
"""
from __future__ import annotations

import argparse
import asyncio
import secrets
import string

import numpy as np
from bson import ObjectId
from sklearn.model_selection import train_test_split

from app.core.config import get_settings
from app.core.security import Role
from app.database.migrations import run_migrations
from app.database.mongo import connect, disconnect
from app.ml.dataset import load_raw
from app.ml.preprocessing import RANDOM_STATE
from app.ml.training import TEST_SIZE
from app.schemas.auth import UserCreate
from app.services import risk, users
from app.utils.mongo import utcnow

FIRST = ["Alex", "Sam", "Jordan", "Taylor", "Morgan", "Casey", "Riley", "Jamie", "Avery", "Quinn", "Rowan",
         "Robin", "Kai", "Noor", "Ari", "Sasha", "Elliot", "Remy", "Dana", "Charlie", "Emery", "Hayden",
         "Jesse", "Kendall", "Lee", "Marley", "Nico", "Parker", "Reese", "Sage", "Skyler", "Tatum"]
LAST = ["Silva", "Costa", "Pereira", "Santos", "Ferreira", "Oliveira", "Rodrigues", "Martins", "Sousa",
        "Gomes", "Lopes", "Marques", "Alves", "Almeida", "Ribeiro", "Pinto", "Carvalho", "Teixeira",
        "Moreira", "Correia", "Mendes", "Nunes", "Soares", "Vieira", "Monteiro", "Cardoso", "Rocha",
        "Neves", "Coelho", "Cruz", "Cunha", "Pires"]
DEMO_COLLECTIONS = ["students", "academic_records", "attendance_records", "predictions", "prediction_runs",
                    "follow_ups"]
WEEKS, SESSIONS = 12, 10


def password() -> str:
    alphabet = string.ascii_letters + string.digits
    core = "".join(secrets.choice(alphabet) for _ in range(14))
    return core + secrets.choice("!#%+-") + secrets.choice(string.digits) + "aA"


def enrolment(row) -> dict:
    return {
        "admission_grade": float(row.admission_grade),
        "previous_qualification_grade": float(row.previous_qualification_grade),
        "age_at_enrollment": int(row.age_at_enrollment), "application_order": int(row.application_order),
        "application_mode": int(row.application_mode), "previous_qualification": int(row.previous_qualification),
        "mother_qualification": int(row.mother_qualification), "father_qualification": int(row.father_qualification),
        "daytime_attendance": int(row.daytime_attendance), "displaced": int(row.displaced),
        "scholarship_holder": int(row.scholarship_holder),
    }


def sem_record(row, sem: int, year: str) -> dict:
    p = f"sem{sem}_"
    return {"semester": sem, "academic_year": year,
            "units_credited": int(row[p + "units_credited"]), "units_enrolled": int(row[p + "units_enrolled"]),
            "units_evaluations": int(row[p + "units_evaluations"]), "units_approved": int(row[p + "units_approved"]),
            "grade_avg": float(row[p + "grade_avg"]),
            "units_without_evaluations": int(row[p + "units_without_evaluations"])}


async def seed(db, reset: bool = False, log=print) -> list[tuple[str, str, str]]:
    """Populate `db` with demo data. Returns the demo accounts created (email, role, password)."""
    s = get_settings()
    await run_migrations(db)
    if await db.students.count_documents({}) and not reset:
        raise SystemExit("Students already exist. Use --reset to replace the demo data.")
    if reset:
        for c in DEMO_COLLECTIONS:
            await db[c].delete_many({})

    rng = np.random.default_rng(RANDOM_STATE)
    raw = load_raw(s.data_dir / "raw" / "uci_dropout_697.csv")
    labelled = raw[raw.target.isin(["Dropout", "Graduate"])].reset_index(drop=True)
    # Same split as training -> active students are exactly the held-out test rows.
    train_idx, test_idx = train_test_split(labelled.index, test_size=TEST_SIZE,
                                           stratify=(labelled.target == "Dropout"), random_state=RANDOM_STATE)
    now = utcnow()
    seq = 0
    students, academic, attendance = [], [], []

    def add(row, status: str, intake: int, semester: int, with_sem1: bool, with_sem2: bool) -> None:
        nonlocal seq
        seq += 1
        _id = ObjectId()
        fin = ({"tuition_fees_up_to_date": int(row.tuition_fees_up_to_date), "debtor": int(row.debtor)}
               if with_sem1 else {"tuition_fees_up_to_date": None, "debtor": None})
        doc = {"_id": _id, "student_number": f"{intake % 100:02d}{seq:05d}",
               "first_name": str(rng.choice(FIRST)), "last_name": str(rng.choice(LAST)),
               "department_code": str(int(row.course_code)), "intake_year": intake,
               "current_semester": semester, "status": status, "enrolment": enrolment(row), "financial": fin,
               "latest_risk": None, "attendance_rate": None, "created_at": now, "updated_at": now}
        year = f"{intake}/{(intake + 1) % 100:02d}"
        if with_sem1:
            academic.append(sem_record(row, 1, year) | {"student_id": _id, "updated_at": now})
        if with_sem2:
            academic.append(sem_record(row, 2, year) | {"student_id": _id, "updated_at": now})
        if status == "active":
            # SYNTHETIC attendance: loosely tied to the sem-1 pass rate when known.
            if with_sem1 and row.sem1_units_enrolled > 0:
                base = 0.62 + 0.30 * min(row.sem1_units_approved / row.sem1_units_enrolled, 1.0)
            else:
                base = rng.beta(8, 2)
            base = float(np.clip(base + rng.normal(0, 0.06), 0.25, 0.99))
            attended_total = 0
            for w in range(1, WEEKS + 1):
                attended = int(rng.binomial(SESSIONS, base))
                attended_total += attended
                attendance.append({"student_id": _id, "semester": semester, "week": w,
                                   "sessions_scheduled": SESSIONS, "sessions_attended": attended,
                                   "source": "synthetic_demo"})
            doc["attendance_rate"] = round(attended_total / (WEEKS * SESSIONS), 4)
        students.append(doc)

    for i in test_idx:
        row = labelled.loc[i]
        if rng.random() < 0.3:      # first semester still in progress -> enrolment-stage model
            add(row, "active", 2026, 1, with_sem1=False, with_sem2=False)
        else:
            intake = int(rng.choice([2024, 2025]))
            add(row, "active", intake, 3 if intake == 2025 else 5, with_sem1=True, with_sem2=False)
    for i in train_idx:
        row = labelled.loc[i]
        graduated = row.target == "Graduate"
        add(row, "graduated" if graduated else "withdrawn", int(rng.integers(2015, 2023)),
            6 if graduated else 2, with_sem1=True, with_sem2=True)

    await db.students.insert_many(students)
    await db.academic_records.insert_many(academic)
    await db.attendance_records.insert_many(attendance)
    await db.settings.update_one({"key": "data_source"}, {"$set": {"value": {
        "demo": True,
        "description": ("Demonstration data. Academic, enrolment and financial fields are anonymised records "
                        "from the UCI 'Predict Students' Dropout and Academic Success' dataset (CC BY 4.0). "
                        "Names, student numbers, intake years and attendance are synthetic.")}}}, upsert=True)

    created = []
    for role in Role:
        email = f"{role.value}@demo.example.edu"
        if not await db.users.find_one({"email": email}):
            pw = password()
            await users.create_user(db, UserCreate(email=email, full_name=f"Demo {role.value.title()}",
                                                   role=role, password=pw))
            created.append((email, role.value, pw))

    run = await risk.assess_all_active(db, "system:seed")
    log(f"students: {len(students)} ({len(test_idx)} active, {len(train_idx)} historical)")
    log(f"academic records: {len(academic)}, attendance weeks (synthetic): {len(attendance)}")
    log(f"initial assessment run: scored={run.scored} by_band={run.by_band} by_stage={run.by_stage}")
    return created


async def _run(reset: bool) -> None:
    db = await connect()
    try:
        created = await seed(db, reset)
    finally:
        await disconnect()
    if created:
        print("\nDemo accounts (passwords are shown once; change them after first login):")
        for email, role, pw in created:
            print(f"  {role:<11} {email:<24} {pw}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--yes", action="store_true", help="skip the --reset confirmation prompt")
    args = ap.parse_args()
    if args.reset and not args.yes:
        s = get_settings()
        answer = input(f"Delete all students, records, predictions and follow-ups in database "
                       f"'{s.mongodb_database}'? Type the database name to confirm: ")
        if answer.strip() != s.mongodb_database:
            raise SystemExit("Aborted.")
    asyncio.run(_run(args.reset))


if __name__ == "__main__":
    main()
