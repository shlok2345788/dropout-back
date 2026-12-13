"""CSV and PDF exports built from live data."""
from __future__ import annotations

import csv
import io
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.ml.schema import FEATURE_LABELS
from app.services import analytics
from app.services.students import department_names

NAVY = colors.HexColor("#14213d")
GRID = colors.HexColor("#d0d5dd")
DISCLAIMER = ("Risk scores are statistical estimates from historical data. They are not determinations "
              "about any individual and must only be used to offer support, never to penalise a student.")


def _csv(header: list[str], rows: list[list]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    for r in rows:
        # Neutralise spreadsheet formula injection in text cells.
        w.writerow([f"'{c}" if isinstance(c, str) and c[:1] in ("=", "+", "-", "@") else c for c in r])
    return ("﻿" + buf.getvalue()).encode("utf-8")  # BOM so Excel reads UTF-8


async def students_csv(db, risk_band: str | None, department: str | None) -> bytes:
    filt: dict = {"status": "active"}
    if risk_band:
        filt["latest_risk.risk_band"] = risk_band
    if department:
        filt["department_code"] = department
    names = await department_names(db)
    rows = []
    async for s in db.students.find(filt).sort("latest_risk.probability", -1):
        r = s.get("latest_risk") or {}
        rows.append([s["student_number"], s["first_name"], s["last_name"], names.get(s["department_code"]),
                     s["current_semester"], r.get("risk_band", "Unassessed"), r.get("probability"),
                     r.get("stage"), r.get("model_version"),
                     r["assessed_at"].isoformat() if r.get("assessed_at") else None, s.get("attendance_rate")])
    return _csv(["student_number", "first_name", "last_name", "department", "semester", "risk_band",
                 "probability", "model_stage", "model_version", "assessed_at", "attendance_rate"], rows)


async def departments_csv(db) -> bytes:
    rows = [[d["department_code"], d["department_name"], d["students"], d["High"], d["Medium"], d["Low"],
             d["unassessed"], round(d["high_share"], 4),
             None if d["mean_probability"] is None else round(d["mean_probability"], 4),
             None if d["historical_dropout_rate"] is None else round(d["historical_dropout_rate"], 4),
             d["open_follow_ups"]] for d in await analytics.departments(db)]
    return _csv(["code", "department", "active_students", "high", "medium", "low", "unassessed",
                 "high_share", "mean_probability", "historical_dropout_rate", "open_follow_ups"], rows)


async def semesters_csv(db) -> bytes:
    rows = [[s["semester"], s["students"], s["High"], s["Medium"], s["Low"], s["Unassessed"],
             round(s["high_share"], 4)] for s in await analytics.semesters(db)]
    return _csv(["semester", "students", "high", "medium", "low", "unassessed", "high_share"], rows)


async def follow_ups_csv(db) -> bytes:
    students = {s["_id"]: s async for s in db.students.find({}, {"student_number": 1})}
    rows = []
    async for f in db.follow_ups.find({}).sort("created_at", -1):
        rows.append([students.get(f["student_id"], {}).get("student_number"), f["type"], f["status"],
                     f.get("assigned_to"), f["due_date"].date().isoformat() if f.get("due_date") else None,
                     f["created_by"], f["created_at"].isoformat(), f.get("outcome")])
    return _csv(["student_number", "type", "status", "assigned_to", "due_date", "created_by",
                 "created_at", "outcome"], rows)


# ---- PDF -----------------------------------------------------------------------------
def _doc(buf, title: str):
    return SimpleDocTemplate(buf, pagesize=A4, title=title, leftMargin=18 * mm, rightMargin=18 * mm,
                             topMargin=16 * mm, bottomMargin=16 * mm)


def _styles():
    ss = getSampleStyleSheet()
    ss.add(ParagraphStyle("H", parent=ss["Heading1"], fontSize=15, textColor=NAVY, spaceAfter=4))
    ss.add(ParagraphStyle("H2x", parent=ss["Heading2"], fontSize=11, textColor=NAVY, spaceBefore=10))
    ss.add(ParagraphStyle("Small", parent=ss["Normal"], fontSize=8, textColor=colors.HexColor("#475467")))
    return ss


def _table(rows, widths=None):
    t = Table(rows, colWidths=widths, hAlign="LEFT")
    t.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -1), "Helvetica", 8.5),
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.5),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef1f6")),
        ("GRID", (0, 0), (-1, -1), 0.4, GRID),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return t


def student_pdf(student: dict, dept_name: str | None, prediction: dict | None, follow_ups: list,
                academic: list, generated_by: str) -> bytes:
    ss = _styles()
    buf = io.BytesIO()
    story = [Paragraph("Student risk assessment", ss["H"]),
             Paragraph(f"Generated {datetime.utcnow():%Y-%m-%d %H:%M} UTC by {generated_by}. Confidential.", ss["Small"]),
             Spacer(1, 6),
             _table([["Student", "Number", "Department", "Semester", "Status"],
                     [f"{student['first_name']} {student['last_name']}", student["student_number"],
                      Paragraph(dept_name or student["department_code"], ss["Normal"]),
                      student["current_semester"], student["status"]]],
                    [45 * mm, 28 * mm, 60 * mm, 18 * mm, 22 * mm])]
    story.append(Paragraph("Current assessment", ss["H2x"]))
    if prediction:
        story.append(_table([["Risk band", "Estimated probability", "Model stage", "Model version", "Assessed"],
                             [prediction["risk_band"], f"{prediction['probability']:.0%}", prediction["stage"],
                              prediction["model_version"], f"{prediction['created_at']:%Y-%m-%d}"]]))
        rows = [["Factor", "Value", "Effect"]]
        for f in prediction.get("factors", []):
            rows.append([f["label"], f.get("display") or str(f["value"]),
                         "Increases risk" if f["direction"] == "increases_risk" else "Reduces risk"])
        story += [Spacer(1, 4), Paragraph("Main contributing factors", ss["H2x"]),
                  _table(rows, [80 * mm, 45 * mm, 45 * mm])]
        if prediction.get("suggested_follow_up"):
            story.append(Paragraph("Suggested follow-up (for staff judgement)", ss["H2x"]))
            for s in prediction["suggested_follow_up"]:
                story.append(Paragraph(f"• {s}", ss["Normal"]))
    else:
        story.append(Paragraph("No current assessment.", ss["Normal"]))
    if academic:
        story.append(Paragraph("Academic record", ss["H2x"]))
        story.append(_table([["Semester", "Year", "Enrolled", "Passed", "Avg grade (0-20)"]] +
                            [[a.semester, a.academic_year, a.units_enrolled, a.units_approved, f"{a.grade_avg:.1f}"]
                             for a in academic]))
    story.append(Paragraph("Follow-up history", ss["H2x"]))
    if follow_ups:
        story.append(_table([["Date", "Type", "Status", "Notes"]] +
                            [[f.created_at.strftime("%Y-%m-%d"), f.type.replace("_", " "), f.status,
                              Paragraph(f.notes[:400], ss["Small"])] for f in follow_ups],
                            [22 * mm, 35 * mm, 22 * mm, 95 * mm]))
    else:
        story.append(Paragraph("No follow-ups recorded.", ss["Normal"]))
    story += [Spacer(1, 10), Paragraph(DISCLAIMER, ss["Small"])]
    _doc(buf, "Student risk assessment").build(story)
    return buf.getvalue()


def model_pdf(meta: dict) -> bytes:
    ss = _styles()
    buf = io.BytesIO()
    med, high = meta["test"]["medium"], meta["test"]["high"]
    story = [Paragraph(f"Model evaluation: {meta['stage']}", ss["H"]),
             Paragraph(f"Version {meta['version']} · {meta['model_type']} · trained {meta['created_at'][:10]}", ss["Small"]),
             Paragraph("Held-out test set", ss["H2x"]),
             _table([["ROC-AUC", "PR-AUC", "Brier", "Test rows", "Dropout rate"],
                     [f"{med['roc_auc']:.3f}", f"{med['pr_auc']:.3f}", f"{med['brier']:.3f}",
                      meta["dataset"]["test_rows"], f"{med['base_rate']:.1%}"]]),
             Spacer(1, 4),
             _table([["Cut-off", "Threshold", "Precision", "Recall", "F1", "Flagged"]] +
                    [[n, f"{r['at_threshold']['threshold']:.3f}", f"{r['at_threshold']['precision']:.3f}",
                      f"{r['at_threshold']['recall']:.3f}", f"{r['at_threshold']['f1']:.3f}",
                      f"{r['at_threshold']['flagged_share']:.1%}"] for n, r in (("Medium+", med), ("High", high))]),
             Paragraph("Cross-validation (training split)", ss["H2x"]),
             _table([["Model", "PR-AUC", "ROC-AUC"]] +
                    [[k, f"{v['pr_auc']['mean']:.3f} ± {v['pr_auc']['std']:.3f}",
                      f"{v['roc_auc']['mean']:.3f} ± {v['roc_auc']['std']:.3f}"] for k, v in meta["cv"].items()]),
             Paragraph("Feature importance (mean |SHAP|)", ss["H2x"]),
             _table([["Feature", "Importance"]] +
                    [[FEATURE_LABELS.get(f["feature"], f["feature"]), f"{f['mean_abs_shap']:.4f}"]
                     for f in meta["feature_importance"][:10]]),
             Paragraph("Subgroup check at Medium cut-off", ss["H2x"]),
             _table([["Attribute", "Group", "n", "Recall", "Precision", "FPR"]] +
                    [[a, r["group"], r["n"], f"{r['recall']:.3f}", f"{r['precision']:.3f}",
                      f"{r['false_positive_rate']:.3f}"] for a in ("gender", "age_band")
                     for r in meta["fairness"][a]]),
             Spacer(1, 8),
             Paragraph(f"Dataset: {meta['dataset']['name']} (DOI {meta['dataset']['doi']}, "
                       f"{meta['dataset']['license']}). Random split; no temporal validation possible.", ss["Small"]),
             Paragraph(DISCLAIMER, ss["Small"])]
    _doc(buf, "Model evaluation").build(story)
    return buf.getvalue()
