"""Aggregated analytics. Every figure is computed from the database at request time."""
from __future__ import annotations

from app.services.students import department_names
from app.utils.mongo import as_utc, utcnow

BANDS = ["Low", "Medium", "High"]
ACTIVE = {"status": "active"}
OPEN = {"$in": ["open", "in_progress"]}


def _band_counts(rows: list[dict]) -> dict[str, int]:
    out = {b: 0 for b in BANDS} | {"Unassessed": 0}
    for r in rows:
        out[r["_id"] or "Unassessed"] = r["n"]
    return out


async def data_source(db) -> dict:
    doc = await db.settings.find_one({"key": "data_source"})
    return (doc or {}).get("value", {"demo": False, "description": None})


async def overview(db) -> dict:
    total = await db.students.count_documents(ACTIVE)
    band_rows = await db.students.aggregate([
        {"$match": ACTIVE},
        {"$group": {"_id": "$latest_risk.risk_band", "n": {"$sum": 1}}}]).to_list(None)
    bands = _band_counts(band_rows)
    assessed = total - bands["Unassessed"]
    now = utcnow()
    open_fu = await db.follow_ups.count_documents({"status": OPEN})
    overdue = await db.follow_ups.count_documents({"status": OPEN, "due_date": {"$lt": now}})
    last_run = await db.prediction_runs.find_one({}, sort=[("created_at", -1)])
    return {
        "total_students": total,
        "assessed": assessed,
        "unassessed": bands["Unassessed"],
        "by_band": {b: bands[b] for b in BANDS},
        "at_risk": bands["Medium"] + bands["High"],
        "open_follow_ups": open_fu,
        "overdue_follow_ups": overdue,
        "last_batch_run": None if not last_run else {
            "run_id": last_run["run_id"], "created_at": as_utc(last_run["created_at"]),
            "scored": last_run["scored"], "model_versions": last_run.get("model_versions", {})},
        "data_source": await data_source(db),
    }


async def risk_trend(db, limit: int = 12) -> list[dict]:
    """Band counts per batch assessment run, oldest first. Needs >= 2 runs to show a trend."""
    runs = await db.prediction_runs.find({}).sort("created_at", -1).limit(limit).to_list(None)
    return [{"run_id": r["run_id"], "created_at": as_utc(r["created_at"]), "scored": r["scored"],
             **{b: r["by_band"].get(b, 0) for b in BANDS}} for r in reversed(runs)]


async def departments(db) -> list[dict]:
    names = await department_names(db)
    active = await db.students.aggregate([
        {"$match": ACTIVE},
        {"$group": {
            "_id": "$department_code",
            "students": {"$sum": 1},
            "high": {"$sum": {"$cond": [{"$eq": ["$latest_risk.risk_band", "High"]}, 1, 0]}},
            "medium": {"$sum": {"$cond": [{"$eq": ["$latest_risk.risk_band", "Medium"]}, 1, 0]}},
            "low": {"$sum": {"$cond": [{"$eq": ["$latest_risk.risk_band", "Low"]}, 1, 0]}},
            "mean_probability": {"$avg": "$latest_risk.probability"},
            "mean_attendance": {"$avg": "$attendance_rate"},
        }}]).to_list(None)
    historic = {r["_id"]: r for r in await db.students.aggregate([
        {"$match": {"status": {"$in": ["withdrawn", "graduated"]}}},
        {"$group": {"_id": "$department_code", "n": {"$sum": 1},
                    "withdrawn": {"$sum": {"$cond": [{"$eq": ["$status", "withdrawn"]}, 1, 0]}}}}]).to_list(None)}
    open_fu = {r["_id"]: r["n"] for r in await db.follow_ups.aggregate([
        {"$match": {"status": OPEN}},
        {"$lookup": {"from": "students", "localField": "student_id", "foreignField": "_id", "as": "s"}},
        {"$unwind": "$s"},
        {"$group": {"_id": "$s.department_code", "n": {"$sum": 1}}}]).to_list(None)}
    rows = []
    for r in active:
        h = historic.get(r["_id"])
        rows.append({
            "department_code": r["_id"], "department_name": names.get(r["_id"], r["_id"]),
            "students": r["students"], "High": r["high"], "Medium": r["medium"], "Low": r["low"],
            "unassessed": r["students"] - r["high"] - r["medium"] - r["low"],
            "high_share": r["high"] / r["students"] if r["students"] else 0.0,
            "mean_probability": r["mean_probability"], "mean_attendance": r["mean_attendance"],
            "historical_dropout_rate": h["withdrawn"] / h["n"] if h else None,
            "historical_students": h["n"] if h else 0,
            "open_follow_ups": open_fu.get(r["_id"], 0),
        })
    return sorted(rows, key=lambda x: x["high_share"], reverse=True)


async def semesters(db) -> list[dict]:
    rows = await db.students.aggregate([
        {"$match": ACTIVE},
        {"$group": {"_id": {"sem": "$current_semester", "band": "$latest_risk.risk_band"}, "n": {"$sum": 1}}},
    ]).to_list(None)
    out: dict[int, dict] = {}
    for r in rows:
        sem = r["_id"]["sem"]
        out.setdefault(sem, {"semester": sem, "students": 0, **{b: 0 for b in BANDS}, "Unassessed": 0})
        out[sem][r["_id"].get("band") or "Unassessed"] += r["n"]
        out[sem]["students"] += r["n"]
    for v in out.values():
        v["high_share"] = v["High"] / v["students"] if v["students"] else 0.0
    return [out[k] for k in sorted(out)]


ATTENDANCE_BUCKETS = [0, 0.6, 0.7, 0.8, 0.9, 1.0001]
BUCKET_LABELS = {0: "<60%", 0.6: "60-70%", 0.7: "70-80%", 0.8: "80-90%", 0.9: "90-100%"}


async def attendance(db) -> dict:
    by_bucket = await db.students.aggregate([
        {"$match": ACTIVE | {"attendance_rate": {"$ne": None}}},
        {"$bucket": {"groupBy": "$attendance_rate", "boundaries": ATTENDANCE_BUCKETS, "default": "unknown",
                     "output": {
                         "students": {"$sum": 1},
                         "high": {"$sum": {"$cond": [{"$eq": ["$latest_risk.risk_band", "High"]}, 1, 0]}},
                         "assessed": {"$sum": {"$cond": [{"$ifNull": ["$latest_risk", False]}, 1, 0]}},
                         "mean_probability": {"$avg": "$latest_risk.probability"}}}}]).to_list(None)
    weekly = await db.attendance_records.aggregate([
        {"$group": {"_id": {"semester": "$semester", "week": "$week"},
                    "scheduled": {"$sum": "$sessions_scheduled"}, "attended": {"$sum": "$sessions_attended"}}},
        {"$sort": {"_id.semester": 1, "_id.week": 1}}]).to_list(None)
    below = await db.students.count_documents(ACTIVE | {"attendance_rate": {"$lt": 0.75}})
    with_data = await db.students.count_documents(ACTIVE | {"attendance_rate": {"$ne": None}})
    source = await db.attendance_records.find_one({}, {"source": 1})
    return {
        "by_bucket": [{"bucket": BUCKET_LABELS.get(b["_id"], str(b["_id"])), "students": b["students"],
                       "high_share": b["high"] / b["assessed"] if b["assessed"] else None,
                       "mean_probability": b["mean_probability"]} for b in by_bucket],
        "weekly": [{"semester": w["_id"]["semester"], "week": w["_id"]["week"],
                    "rate": w["attended"] / w["scheduled"] if w["scheduled"] else None} for w in weekly],
        "students_with_data": with_data,
        "below_75_percent": below,
        "source": (source or {}).get("source"),
        "note": "Attendance is not a model input; this view shows how it relates to model risk.",
    }


PASS_BUCKETS = [0, 0.25, 0.5, 0.75, 1.0001]
PASS_LABELS = {0: "0-25%", 0.25: "25-50%", 0.5: "50-75%", 0.75: "75-100%"}


async def academic(db) -> dict:
    """Semester-1 performance: historical outcomes (known) and current cohort risk."""
    async def by_pass_rate(match: dict, outcome: bool) -> list[dict]:
        rows = await db.academic_records.aggregate([
            {"$match": {"semester": 1, "units_enrolled": {"$gt": 0}}},
            {"$lookup": {"from": "students", "localField": "student_id", "foreignField": "_id", "as": "s"}},
            {"$unwind": "$s"},
            {"$match": {f"s.{k}": v for k, v in match.items()}},
            {"$project": {"rate": {"$min": [1, {"$divide": ["$units_approved", "$units_enrolled"]}]},
                          "withdrawn": {"$cond": [{"$eq": ["$s.status", "withdrawn"]}, 1, 0]},
                          "high": {"$cond": [{"$eq": ["$s.latest_risk.risk_band", "High"]}, 1, 0]},
                          "grade": "$grade_avg"}},
            {"$bucket": {"groupBy": "$rate", "boundaries": PASS_BUCKETS, "default": "other",
                         "output": {"students": {"$sum": 1}, "withdrawn": {"$sum": "$withdrawn"},
                                    "high": {"$sum": "$high"}, "mean_grade": {"$avg": "$grade"}}}},
        ]).to_list(None)
        out = []
        for r in rows:
            item = {"bucket": PASS_LABELS.get(r["_id"], str(r["_id"])), "students": r["students"],
                    "mean_grade": r["mean_grade"]}
            item["rate"] = (r["withdrawn"] if outcome else r["high"]) / r["students"]
            out.append(item)
        return out

    names = await department_names(db)
    by_dept = await db.academic_records.aggregate([
        {"$match": {"semester": 1}},
        {"$lookup": {"from": "students", "localField": "student_id", "foreignField": "_id", "as": "s"}},
        {"$unwind": "$s"},
        {"$match": {"s.status": "active"}},
        {"$group": {"_id": "$s.department_code", "mean_grade": {"$avg": "$grade_avg"},
                    "enrolled": {"$sum": "$units_enrolled"}, "approved": {"$sum": "$units_approved"},
                    "students": {"$sum": 1}}},
        {"$sort": {"mean_grade": 1}}]).to_list(None)
    return {
        "historical_dropout_by_sem1_pass_rate": await by_pass_rate(
            {"status": {"$in": ["withdrawn", "graduated"]}}, outcome=True),
        "current_high_risk_by_sem1_pass_rate": await by_pass_rate({"status": "active"}, outcome=False),
        "by_department": [{"department_code": r["_id"], "department_name": names.get(r["_id"], r["_id"]),
                           "students": r["students"], "mean_grade": r["mean_grade"],
                           "pass_rate": r["approved"] / r["enrolled"] if r["enrolled"] else None}
                          for r in by_dept],
    }


async def recent_assessments(db, limit: int = 10) -> list[dict]:
    rows = await db.predictions.aggregate([
        {"$sort": {"created_at": -1}}, {"$limit": limit},
        {"$lookup": {"from": "students", "localField": "student_id", "foreignField": "_id", "as": "s"}},
        {"$unwind": "$s"}]).to_list(None)
    names = await department_names(db)
    return [{"prediction_id": str(r["_id"]), "student_id": str(r["student_id"]),
             "student_number": r["s"]["student_number"], "student_name": f"{r['s']['first_name']} {r['s']['last_name']}",
             "department_name": names.get(r["s"]["department_code"]), "risk_band": r["risk_band"],
             "probability": r["probability"], "stage": r["stage"], "created_at": as_utc(r["created_at"]),
             "created_by": r["created_by"]} for r in rows]


async def alerts(db, limit: int = 8) -> dict:
    """Operational alerts. Counts are exact; `items` are the first few examples."""
    with_open = await db.follow_ups.distinct("student_id", {"status": OPEN})
    filt = ACTIVE | {"latest_risk.risk_band": "High", "_id": {"$nin": with_open}}
    no_follow_up = await db.students.count_documents(filt)
    examples = await db.students.find(filt).sort("latest_risk.probability", -1).limit(limit).to_list(None)
    overdue = await db.follow_ups.count_documents({"status": OPEN, "due_date": {"$lt": utcnow()}})
    stale = await db.students.count_documents(ACTIVE | {"latest_risk": None})
    low_att_high = await db.students.count_documents(
        ACTIVE | {"latest_risk.risk_band": "High", "attendance_rate": {"$lt": 0.75}})
    items = []
    if no_follow_up:
        items.append({"severity": "high", "code": "high_risk_no_follow_up", "count": no_follow_up,
                      "message": f"{no_follow_up} high-risk students have no open follow-up."})
    if overdue:
        items.append({"severity": "high", "code": "overdue_follow_ups", "count": overdue,
                      "message": f"{overdue} follow-ups are past their due date."})
    if low_att_high:
        items.append({"severity": "medium", "code": "high_risk_low_attendance", "count": low_att_high,
                      "message": f"{low_att_high} high-risk students also have attendance below 75%."})
    if stale:
        items.append({"severity": "low", "code": "unassessed", "count": stale,
                      "message": f"{stale} active students have no current risk assessment."})
    return {"items": items, "high_risk_without_follow_up": [
        {"student_id": str(s["_id"]), "student_number": s["student_number"],
         "student_name": f"{s['first_name']} {s['last_name']}", "probability": s["latest_risk"]["probability"]}
        for s in examples]}
