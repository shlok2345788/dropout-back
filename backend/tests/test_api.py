import csv
import io

from tests.conftest import PASSWORD, login


def first_student(client, headers, **params) -> dict:
    r = client.get("/api/students", headers=headers, params={"page_size": 1, **params})
    assert r.status_code == 200, r.text
    return r.json()["items"][0]


# ---- Health & authentication ------------------------------------------------------------------
def test_health(client):
    body = client.get("/api/health").json()
    assert body["database"] is True
    assert body["models"] == ["enrolment", "semester_1"]


def test_requires_authentication(client):
    assert client.get("/api/students").status_code == 401
    assert client.get("/api/analytics/overview").status_code == 401
    bad = {"Authorization": "Bearer not-a-token"}
    assert client.get("/api/students", headers=bad).status_code == 401


def test_no_public_signup(client):
    assert client.post("/api/auth/signup", json={}).status_code in (404, 405)
    r = client.post("/api/users", json={"email": "x@y.z", "full_name": "X", "role": "admin", "password": PASSWORD})
    assert r.status_code == 401


def test_login_failure_and_lockout(client, admin):
    r = client.post("/api/users", headers=admin, json={"email": "lock@test.example.edu", "full_name": "Lock Test",
                                                       "role": "faculty", "password": PASSWORD})
    assert r.status_code == 201
    for _ in range(5):
        r = client.post("/api/auth/login", json={"email": "lock@test.example.edu", "password": "wrong-password"})
        assert r.status_code == 401
    r = client.post("/api/auth/login", json={"email": "lock@test.example.edu", "password": PASSWORD})
    assert r.status_code == 429  # locked even with the right password


def test_password_policy(client, admin):
    r = client.post("/api/users", headers=admin,
                    json={"email": "weak@test.example.edu", "full_name": "Weak", "role": "viewer", "password": "short"})
    assert r.status_code == 422


def test_password_hash_never_returned(client, admin):
    users = client.get("/api/users", headers=admin).json()
    assert users and all("password" not in str(u).lower() or "password_hash" not in u for u in users)
    assert all("password_hash" not in u for u in users)


# ---- RBAC -------------------------------------------------------------------------------------------
def test_viewer_sees_aggregates_only(client, role_headers):
    v = role_headers["viewer"]
    assert client.get("/api/students", headers=v).status_code == 403
    assert client.get("/api/analytics/overview", headers=v).status_code == 200
    alerts = client.get("/api/analytics/alerts", headers=v).json()
    assert alerts["high_risk_without_follow_up"] == []  # no names for aggregate-only roles
    assert client.get("/api/reports/students.csv", headers=v).status_code == 403
    assert client.get("/api/reports/departments.csv", headers=v).status_code == 200


def test_faculty_cannot_run_predictions_or_manage(client, role_headers):
    f = role_headers["faculty"]
    s = first_student(client, f)
    assert client.post(f"/api/students/{s['id']}/predictions", headers=f).status_code == 403
    assert client.post("/api/predictions/batch", headers=f).status_code == 403
    assert client.get("/api/users", headers=f).status_code == 403
    assert client.get("/api/audit-logs", headers=f).status_code == 403
    assert client.put("/api/settings/thresholds", headers=f,
                      json={"enrolment": {"medium": 0.2, "high": 0.6},
                            "semester_1": {"medium": 0.2, "high": 0.6}}).status_code == 403


def test_role_change_revokes_existing_token(client, admin):
    r = client.post("/api/users", headers=admin, json={"email": "revoke@test.example.edu", "full_name": "Revoke",
                                                       "role": "counsellor", "password": PASSWORD})
    uid = r.json()["id"]
    h = login(client, "revoke@test.example.edu")
    assert client.get("/api/students", headers=h).status_code == 200
    client.patch(f"/api/users/{uid}", headers=admin, json={"role": "viewer"})
    assert client.get("/api/students", headers=h).status_code == 401


def test_admin_cannot_demote_self(client, admin):
    me = client.get("/api/auth/me", headers=admin).json()
    r = client.patch(f"/api/users/{me['id']}", headers=admin, json={"role": "viewer"})
    assert r.status_code == 400


# ---- Students, assessments, follow-ups -----------------------------------------------------------------
def test_overview_matches_student_list(client, role_headers):
    c = role_headers["counsellor"]
    ov = client.get("/api/analytics/overview", headers=c).json()
    total = client.get("/api/students", headers=c, params={"page_size": 1}).json()["total"]
    assert ov["total_students"] == total == 726
    assert sum(ov["by_band"].values()) + ov["unassessed"] == total
    for band, n in ov["by_band"].items():
        listed = client.get("/api/students", headers=c, params={"risk_band": band, "page_size": 1}).json()["total"]
        assert listed == n
    assert ov["data_source"]["demo"] is True


def test_filters_and_search(client, role_headers):
    c = role_headers["counsellor"]
    high = client.get("/api/students", headers=c, params={"risk_band": "High", "page_size": 50}).json()["items"]
    assert high and all(s["latest_risk"]["risk_band"] == "High" for s in high)
    s = high[0]
    found = client.get("/api/students", headers=c, params={"q": s["student_number"]}).json()["items"]
    assert [x["id"] for x in found] == [s["id"]]
    by_risk = client.get("/api/students", headers=c, params={"sort": "risk", "page_size": 20}).json()["items"]
    probs = [x["latest_risk"]["probability"] for x in by_risk]
    assert probs == sorted(probs, reverse=True)


def test_run_prediction_with_explanation(client, role_headers):
    c = role_headers["counsellor"]
    s = first_student(client, c, risk_band="High")
    r = client.post(f"/api/students/{s['id']}/predictions", headers=c)
    assert r.status_code == 201, r.text
    p = r.json()
    assert 0 <= p["probability"] <= 1 and p["risk_band"] in ("Low", "Medium", "High")
    assert p["factors"] and p["disclaimer"]
    assert p["created_by"] == "counsellor@test.example.edu"
    hist = client.get(f"/api/students/{s['id']}/predictions", headers=c).json()
    assert hist[0]["id"] == p["id"]


def test_follow_up_lifecycle(client, role_headers):
    f = role_headers["faculty"]
    s = first_student(client, f, risk_band="High")
    r = client.post(f"/api/students/{s['id']}/follow-ups", headers=f,
                    json={"type": "advising_meeting", "notes": "Discussed failed units.", "due_date": "2027-01-15"})
    assert r.status_code == 201, r.text
    fu = r.json()
    assert fu["status"] == "open" and fu["assigned_to"] == "faculty@test.example.edu"
    r = client.patch(f"/api/follow-ups/{fu['id']}", headers=f, json={"status": "completed"})
    assert r.status_code == 422  # outcome required
    r = client.patch(f"/api/follow-ups/{fu['id']}", headers=f,
                     json={"status": "completed", "outcome": "Agreed tutoring plan."})
    assert r.status_code == 200 and r.json()["status"] == "completed"


def test_academic_update_invalidates_score(client, role_headers):
    a = role_headers["admin"]
    s = first_student(client, a, semester=3)
    assert s["latest_risk"] is not None
    r = client.put(f"/api/students/{s['id']}/academic-records", headers=a,
                   json={"semester": 1, "academic_year": "2025/26", "units_credited": 0, "units_enrolled": 6,
                         "units_evaluations": 6, "units_approved": 6, "grade_avg": 14.0,
                         "units_without_evaluations": 0})
    assert r.status_code == 200, r.text
    assert client.get(f"/api/students/{s['id']}", headers=a).json()["latest_risk"] is None
    bad = client.put(f"/api/students/{s['id']}/academic-records", headers=a,
                     json={"semester": 1, "academic_year": "2025/26", "units_credited": 0, "units_enrolled": 2,
                           "units_evaluations": 2, "units_approved": 5, "grade_avg": 14.0,
                           "units_without_evaluations": 0})
    assert bad.status_code == 422


def test_create_student_validation(client, role_headers):
    a = role_headers["admin"]
    body = {"student_number": "T-0001", "first_name": "Test", "last_name": "Student", "department_code": "9500",
            "intake_year": 2026, "current_semester": 1,
            "enrolment": {"admission_grade": 130, "previous_qualification_grade": 135, "age_at_enrollment": 19,
                          "application_order": 1, "application_mode": 1, "previous_qualification": 1,
                          "mother_qualification": 19, "father_qualification": 37, "daytime_attendance": True,
                          "displaced": False, "scholarship_holder": False}}
    assert client.post("/api/students", headers=a, json=body | {"department_code": "0000"}).status_code == 422
    bad_mode = body | {"enrolment": body["enrolment"] | {"application_mode": 999}}
    assert client.post("/api/students", headers=a, json=bad_mode).status_code == 422
    r = client.post("/api/students", headers=a, json=body)
    assert r.status_code == 201, r.text
    assert client.post("/api/students", headers=a, json=body).status_code == 409
    p = client.post(f"/api/students/{r.json()['id']}/predictions", headers=a).json()
    assert p["stage"] == "enrolment"  # no semester results yet
    assert client.post("/api/students", headers=role_headers["counsellor"], json=body).status_code == 403


def test_invalid_object_id_is_404(client, admin):
    assert client.get("/api/students/not-an-id", headers=admin).status_code == 404


# ---- Thresholds ----------------------------------------------------------------------------------------
def test_thresholds_configurable_and_validated(client, admin):
    cur = client.get("/api/settings/thresholds", headers=admin).json()["stages"]
    assert cur["semester_1"]["source"] == "model_default"
    bad = {"enrolment": {"medium": 0.6, "high": 0.2}, "semester_1": {"medium": 0.2, "high": 0.6}}
    assert client.put("/api/settings/thresholds", headers=admin, json=bad).status_code == 422
    good = {"enrolment": {"medium": 0.3, "high": 0.7}, "semester_1": {"medium": 0.25, "high": 0.6}}
    prev = client.post("/api/settings/thresholds/preview", headers=admin, json=good).json()
    assert prev["semester_1"]["high"]["precision"] >= prev["semester_1"]["medium"]["precision"]
    saved = client.put("/api/settings/thresholds", headers=admin, json=good).json()["stages"]
    assert saved["semester_1"]["source"] == "configured" and saved["semester_1"]["high"] == 0.6


# ---- Reports, models, audit ----------------------------------------------------------------------------
def test_students_csv_export(client, role_headers):
    r = client.get("/api/reports/students.csv", headers=role_headers["counsellor"], params={"risk_band": "High"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert rows and all(row["risk_band"] == "High" for row in rows)


def test_pdf_reports(client, role_headers):
    c = role_headers["counsellor"]
    s = first_student(client, c, risk_band="High")
    r = client.get(f"/api/students/{s['id']}/report.pdf", headers=c)
    assert r.status_code == 200 and r.content[:4] == b"%PDF"
    version = client.get("/api/models", headers=c).json()[0]["version"]
    assert client.get(f"/api/models/{version}/report.pdf", headers=c).content[:4] == b"%PDF"


def test_model_endpoints(client, admin):
    models = client.get("/api/models", headers=admin).json()
    assert {m["stage"] for m in models if m["is_active"]} == {"enrolment", "semester_1"}
    active = client.get("/api/models/active", headers=admin).json()
    assert "test_predictions" not in active["semester_1"]
    assert client.post("/api/models/..%2F..%2Fetc/activate", headers=admin).status_code == 404
    assert client.get("/api/models/not-a-version", headers=admin).status_code == 404


def test_analytics_endpoints(client, role_headers):
    v = role_headers["viewer"]
    depts = client.get("/api/analytics/departments", headers=v).json()
    assert len(depts) == 17 and all(d["historical_dropout_rate"] is not None for d in depts)
    assert sum(d["students"] for d in depts) >= 726
    sems = client.get("/api/analytics/semesters", headers=v).json()
    assert {s["semester"] for s in sems} >= {1, 3, 5}
    att = client.get("/api/analytics/attendance", headers=v).json()
    assert att["source"] == "synthetic_demo" and att["weekly"]
    acad = client.get("/api/analytics/academic", headers=v).json()
    hist = acad["historical_dropout_by_sem1_pass_rate"]
    assert hist[0]["rate"] > hist[-1]["rate"]  # lower pass rate -> higher historical dropout
    trend = client.get("/api/analytics/risk-trend", headers=v).json()
    assert len(trend) >= 1


def test_audit_log_records_actions(client, role_headers):
    a = role_headers["admin"]
    logs = client.get("/api/audit-logs", headers=a, params={"page_size": 200}).json()["items"]
    actions = {l["action"] for l in logs}
    assert {"auth.login", "prediction.run", "follow_up.create", "student.view", "report.students_csv"} <= actions
    assert any(l["action"] == "auth.login" and l["outcome"] == "failure" for l in logs)


def test_security_headers_and_cors(client):
    r = client.get("/api/health", headers={"Origin": "http://evil.example"})
    assert r.headers.get("x-content-type-options") == "nosniff"
    assert "access-control-allow-origin" not in r.headers
    r = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
    assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_errors_do_not_leak_internals(client, admin):
    r = client.post("/api/students", headers=admin, json={"student_number": "x"})
    assert r.status_code == 422
    assert "Traceback" not in r.text
