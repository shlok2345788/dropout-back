import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip as RTooltip, XAxis, YAxis } from "recharts";
import { api, download } from "../api/client";
import { useAcademic, usePredictions, useReference, useStudent, useStudentAttendance, useStudentFollowUps, useStudents } from "../api/hooks";
import type { FollowUp, FollowUpStatus, FollowUpType, Prediction, StudentDetail } from "../api/types";
import { useAuth } from "../auth";
import { axisProps, Tooltip } from "../components/charts";
import { PageHeader } from "../components/Layout";
import { Empty, ErrorState, FieldErrors, Loading, Panel, QueryState, RiskBadge, Tabs } from "../components/ui";
import { ACCENT, BAND_COLOR, date, dateTime, dec, FOLLOW_UP_STATUS, FOLLOW_UP_TYPES, fullName, GRID, MODEL_LABEL, pct, riskPct, STAGE_LABEL } from "../format";

type Tab = "assessment" | "profile" | "academic" | "attendance" | "history" | "follow-ups";

export default function PredictionPage() {
  const { id } = useParams();
  return (
    <>
      <PageHeader title="Dropout risk assessment" crumb="Students">
        Select a student to review their record, run an assessment and record follow-up actions.
      </PageHeader>
      <div className="page">
        <div className="grid" style={{ gridTemplateColumns: "300px minmax(0, 1fr)", alignItems: "start" }}>
          <StudentPicker selected={id} />
          {id ? <StudentWorkspace id={id} /> : (
            <Panel><Empty title="No student selected">Search for a student on the left, or open one from the directory.</Empty></Panel>
          )}
        </div>
      </div>
    </>
  );
}

function StudentPicker({ selected }: { selected?: string }) {
  const [q, setQ] = useState("");
  const [onlyHigh, setOnlyHigh] = useState(!selected);
  const nav = useNavigate();
  const list = useStudents({ q: q.trim() || undefined, risk_band: onlyHigh ? "High" : undefined, sort: "risk", page: 1, page_size: 15 });
  return (
    <Panel title="Find a student" flush>
      <div className="panel-body stack">
        <input type="search" placeholder="Name or student number" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search students" />
        <label className="row" style={{ fontSize: 12, color: "var(--text-2)" }}>
          <input type="checkbox" checked={onlyHigh} onChange={(e) => setOnlyHigh(e.target.checked)} /> High risk only
        </label>
      </div>
      {list.isLoading ? <div className="panel-body"><Loading /></div> : list.isError ? <div className="panel-body"><ErrorState error={list.error} /></div> : (
        <div style={{ maxHeight: 520, overflowY: "auto", borderTop: "1px solid var(--border)" }}>
          {list.data!.items.length === 0 && <Empty title="No matches" />}
          {list.data!.items.map((s) => (
            <button key={s.id} onClick={() => nav(`/prediction/${s.id}`)}
              style={{ display: "block", width: "100%", textAlign: "left", padding: "9px 16px", border: 0, borderBottom: "1px solid var(--border)",
                background: s.id === selected ? "var(--accent-soft)" : "transparent", cursor: "pointer", font: "inherit" }}>
              <div className="row between"><strong style={{ fontWeight: 500 }}>{fullName(s)}</strong><RiskBadge band={s.latest_risk?.risk_band} /></div>
              <div className="subtle">{s.student_number} · {s.department_name}</div>
            </button>
          ))}
        </div>
      )}
    </Panel>
  );
}

function StudentWorkspace({ id }: { id: string }) {
  const student = useStudent(id);
  const [tab, setTab] = useState<Tab>("assessment");
  const { can } = useAuth();
  const [exportError, setExportError] = useState<unknown>(null);
  if (student.isLoading) return <Panel><Loading rows={6} /></Panel>;
  if (student.isError) return <ErrorState error={student.error} retry={() => student.refetch()} />;
  const s = student.data!;
  return (
    <div className="stack" style={{ gap: 16 }}>
      <Panel>
        <div className="row between" style={{ alignItems: "flex-start" }}>
          <div>
            <h2 style={{ fontSize: 18 }}>{fullName(s)}</h2>
            <div className="muted" style={{ marginTop: 2 }}>
              {s.student_number} · {s.department_name} · Semester {s.current_semester} · Intake {s.intake_year} · <span style={{ textTransform: "capitalize" }}>{s.status}</span>
            </div>
          </div>
          <div className="row">
            <RiskBadge band={s.latest_risk?.risk_band} probability={s.latest_risk?.probability} />
            {can("reports:export") && (
              <button className="btn small" onClick={() => download(`/api/students/${id}/report.pdf`).catch(setExportError)}>Download PDF</button>
            )}
          </div>
        </div>
        {exportError ? <div style={{ marginTop: 8 }}><ErrorState error={exportError} /></div> : null}
      </Panel>
      <Tabs value={tab} onChange={setTab} options={[
        { value: "assessment", label: "Assessment" }, { value: "profile", label: "Profile" },
        { value: "academic", label: "Academic" }, { value: "attendance", label: "Attendance" },
        { value: "history", label: "History" }, { value: "follow-ups", label: `Follow-ups${s.open_follow_ups ? ` (${s.open_follow_ups} open)` : ""}` },
      ]} />
      {tab === "assessment" && <AssessmentTab student={s} />}
      {tab === "profile" && <ProfileTab student={s} />}
      {tab === "academic" && <AcademicTab id={id} />}
      {tab === "attendance" && <AttendanceTab id={id} />}
      {tab === "history" && <HistoryTab id={id} />}
      {tab === "follow-ups" && <FollowUpsTab student={s} />}
    </div>
  );
}

function AssessmentTab({ student }: { student: StudentDetail }) {
  const { can } = useAuth();
  const qc = useQueryClient();
  const history = usePredictions(student.id);
  const run = useMutation({
    mutationFn: () => api.post<Prediction>(`/api/students/${student.id}/predictions`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["student", student.id] });
      qc.invalidateQueries({ queryKey: ["students"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
      qc.invalidateQueries({ queryKey: ["recent"] });
    },
  });
  const latest = history.data?.[0];
  const stale = !student.latest_risk && latest;
  return (
    <div className="grid cols-3" style={{ alignItems: "start" }}>
      <div className="span-2 stack" style={{ gap: 16 }}>
        <Panel title="Current assessment"
          actions={can("predictions:run") && (
            <button className="btn primary" onClick={() => run.mutate()} disabled={run.isPending}>
              {run.isPending ? "Assessing…" : latest ? "Re-run assessment" : "Run assessment"}
            </button>
          )}>
          {run.isError && <div style={{ marginBottom: 10 }}><ErrorState error={run.error} /></div>}
          {stale && <div className="alert warn" style={{ marginBottom: 10 }}>This student's record changed after the last assessment. Re-run it to get a current score.</div>}
          <QueryState q={history}>
            {() => !latest ? (
              <Empty title="Not yet assessed">{can("predictions:run") ? "Run an assessment to see the estimated risk and its main factors." : "A counsellor or administrator can run an assessment."}</Empty>
            ) : <AssessmentDetail p={latest} />}
          </QueryState>
        </Panel>
      </div>
      <div className="stack" style={{ gap: 16 }}>
        {latest && latest.suggested_follow_up.length > 0 && (
          <Panel title="Suggested follow-up" description="For staff judgement; nothing is triggered automatically">
            <ul style={{ margin: 0, paddingLeft: 18, display: "grid", gap: 6 }}>
              {latest.suggested_follow_up.map((s) => <li key={s}>{s}</li>)}
            </ul>
          </Panel>
        )}
        {can("followups:write") && <FollowUpForm student={student} predictionId={latest?.id} />}
      </div>
    </div>
  );
}

function AssessmentDetail({ p }: { p: Prediction }) {
  const max = Math.max(...p.factors.map((f) => Math.abs(f.contribution)), 1e-9);
  return (
    <div className="stack" style={{ gap: 16 }}>
      <div className="grid cols-3">
        <div>
          <div className="subtle">Risk band</div>
          <div style={{ marginTop: 4 }}><RiskBadge band={p.risk_band} /></div>
        </div>
        <div>
          <div className="subtle">Estimated probability of dropout</div>
          <div style={{ fontSize: 24, fontWeight: 600 }}>{riskPct(p.probability)}</div>
        </div>
        <div>
          <div className="subtle">Assessed</div>
          <div>{dateTime(p.created_at)}</div>
          <div className="subtle">by {p.created_by}</div>
        </div>
      </div>
      <ProbabilityScale p={p} />
      <div>
        <h3 style={{ marginBottom: 4 }}>Main contributing factors</h3>
        <p className="subtle" style={{ margin: "0 0 6px" }}>
          Bars show each factor's contribution relative to the strongest one (SHAP, {p.explanation_units}). Red bars push the estimate up; blue bars pull it down.
        </p>
        {p.factors.map((f) => (
          <div className="factor" key={f.feature}>
            <span>{f.label}</span>
            <span className="muted">{f.display ?? String(f.value)}</span>
            <span className="row" style={{ flexWrap: "nowrap", gap: 8 }}>
              <span className="factor-track" style={{ flex: 1 }} aria-hidden>
                <span className={`factor-bar ${f.direction === "increases_risk" ? "up" : "down"}`} style={{ width: `${(Math.abs(f.contribution) / max) * 50}%` }} />
              </span>
              <span className="subtle" style={{ width: 92, textAlign: "right" }}>{f.direction === "increases_risk" ? "Increases risk" : "Reduces risk"}</span>
            </span>
          </div>
        ))}
      </div>
      <div className="subtle">
        Model: {MODEL_LABEL[p.model_type ?? ""] ?? p.model_type} · {STAGE_LABEL[p.stage]} · version {p.model_version}
      </div>
      <div className="alert info">{p.disclaimer}</div>
    </div>
  );
}

function ProbabilityScale({ p }: { p: Prediction }) {
  const { medium, high } = p.thresholds;
  return (
    <div aria-label={`Probability ${riskPct(p.probability)} on a scale with Medium from ${pct(medium)} and High from ${pct(high)}`}>
      <div style={{ position: "relative", height: 10, display: "flex", gap: 2 }}>
        <span style={{ width: `${medium * 100}%`, background: BAND_COLOR.Low, borderRadius: "3px 0 0 3px" }} />
        <span style={{ width: `${(high - medium) * 100}%`, background: BAND_COLOR.Medium }} />
        <span style={{ flex: 1, background: BAND_COLOR.High, borderRadius: "0 3px 3px 0" }} />
        <span style={{ position: "absolute", left: `calc(${Math.min(p.probability, 0.995) * 100}% - 1px)`, top: -5, width: 3, height: 20, background: "var(--text)", borderRadius: 1 }} />
      </div>
      <div className="row between subtle" style={{ marginTop: 4 }}>
        <span>0%</span><span>Medium from {pct(medium)} · High from {pct(high)}</span><span>100%</span>
      </div>
    </div>
  );
}

function ProfileTab({ student }: { student: StudentDetail }) {
  const ref = useReference();
  const lab = (list: { code: number; label: string }[] | undefined, code: number) => list?.find((x) => x.code === code)?.label ?? code;
  const yn = (v: boolean | null) => (v == null ? "Not recorded" : v ? "Yes" : "No");
  const e = student.enrolment;
  return (
    <div className="grid cols-2">
      <Panel title="Enrolment information" description="Known when the student enrolled; used by both models">
        <dl className="props">
          <dt>Admission grade</dt><dd className="num">{dec(e.admission_grade, 1)} / 200</dd>
          <dt>Previous qualification</dt><dd>{lab(ref.data?.previous_qualifications, e.previous_qualification)} ({dec(e.previous_qualification_grade, 1)})</dd>
          <dt>Admission route</dt><dd>{lab(ref.data?.application_modes, e.application_mode)}</dd>
          <dt>Programme preference</dt><dd>{e.application_order === 0 ? "First choice" : `Choice ${e.application_order + 1}`}</dd>
          <dt>Age at enrolment</dt><dd>{e.age_at_enrollment}</dd>
          <dt>Attendance mode</dt><dd>{e.daytime_attendance ? "Daytime" : "Evening"}</dd>
          <dt>Living away from home</dt><dd>{yn(e.displaced)}</dd>
          <dt>Mother's education</dt><dd>{lab(ref.data?.parent_qualifications, e.mother_qualification)}</dd>
          <dt>Father's education</dt><dd>{lab(ref.data?.parent_qualifications, e.father_qualification)}</dd>
        </dl>
      </Panel>
      <Panel title="Financial status" description="Current status recorded by the institution">
        <dl className="props">
          <dt>Scholarship holder</dt><dd>{yn(e.scholarship_holder)}</dd>
          <dt>Tuition fees up to date</dt><dd>{yn(student.financial.tuition_fees_up_to_date)}</dd>
          <dt>Outstanding debt</dt><dd>{yn(student.financial.debtor)}</dd>
        </dl>
        <p className="subtle" style={{ marginTop: 12 }}>
          Financial status may only be used to offer support (e.g. payment plans, hardship funds), never to penalise.
        </p>
        <div className="subtle" style={{ marginTop: 12 }}>Record created {date(student.created_at)} · updated {date(student.updated_at)}</div>
      </Panel>
    </div>
  );
}

function AcademicTab({ id }: { id: string }) {
  const q = useAcademic(id);
  return (
    <Panel title="Academic record" description="Curricular units per semester; grades on a 0–20 scale" flush>
      <QueryState q={q}>
        {(rows) => rows.length === 0 ? <Empty title="No semester results recorded yet">The enrolment-stage model is used until semester-1 results exist.</Empty> : (
          <div className="table-wrap"><table className="data">
            <thead><tr><th>Semester</th><th>Academic year</th><th className="r">Enrolled</th><th className="r">Credited</th><th className="r">Assessed</th><th className="r">Passed</th><th className="r">Pass rate</th><th className="r">Avg grade</th><th className="r">No assessment</th></tr></thead>
            <tbody>{rows.map((r) => (
              <tr key={r.id}><td>{r.semester}</td><td>{r.academic_year}</td><td className="r">{r.units_enrolled}</td><td className="r">{r.units_credited}</td>
                <td className="r">{r.units_evaluations}</td><td className="r">{r.units_approved}</td><td className="r">{pct(r.approval_rate)}</td>
                <td className="r">{dec(r.grade_avg, 1)}</td><td className="r">{r.units_without_evaluations}</td></tr>))}
            </tbody>
          </table></div>
        )}
      </QueryState>
    </Panel>
  );
}

function AttendanceTab({ id }: { id: string }) {
  const q = useStudentAttendance(id);
  return (
    <Panel title="Attendance" description="Weekly share of scheduled sessions attended">
      <QueryState q={q}>
        {(a) => a.weeks.length === 0 ? <Empty title="No attendance recorded" /> : (
          <>
            {a.source === "synthetic_demo" && <div className="alert warn" style={{ marginBottom: 10 }}>Synthetic demo attendance. Attendance is not used by the risk model.</div>}
            <div className="row" style={{ marginBottom: 8 }}><span className="muted">Overall</span><strong className="num">{pct(a.overall_rate)}</strong></div>
            <div style={{ height: 220 }}>
              <ResponsiveContainer>
                <LineChart data={a.weeks.map((w) => ({ ...w, label: `Wk ${w.week}` }))} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke={GRID} vertical={false} />
                  <XAxis dataKey="label" {...axisProps} />
                  <YAxis {...axisProps} width={44} domain={[0, 1]} tickFormatter={(v: number) => pct(v)} />
                  <ReferenceLine y={0.75} stroke="#b9bfca" label={{ value: "75%", position: "insideTopRight", fill: "#8a93a3", fontSize: 11 }} />
                  <RTooltip content={<Tooltip format={(v) => pct(Number(v))} />} />
                  <Line dataKey="rate" name="Attendance" stroke={ACCENT} strokeWidth={2} dot={{ r: 4, strokeWidth: 2, stroke: "#fff" }} isAnimationActive={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </>
        )}
      </QueryState>
    </Panel>
  );
}

function HistoryTab({ id }: { id: string }) {
  const q = usePredictions(id);
  return (
    <Panel title="Assessment history" flush>
      <QueryState q={q}>
        {(rows) => rows.length === 0 ? <Empty title="No assessments yet" /> : (
          <div className="table-wrap"><table className="data">
            <thead><tr><th>Date</th><th>Risk</th><th className="r">Probability</th><th>Model stage</th><th>Model version</th><th>Run by</th></tr></thead>
            <tbody>{rows.map((p) => (
              <tr key={p.id}><td>{dateTime(p.created_at)}</td><td><RiskBadge band={p.risk_band} /></td><td className="r">{riskPct(p.probability)}</td>
                <td>{STAGE_LABEL[p.stage]}</td><td className="num subtle">{p.model_version}</td><td className="muted">{p.created_by}{p.run_id ? " (batch)" : ""}</td></tr>))}
            </tbody>
          </table></div>
        )}
      </QueryState>
    </Panel>
  );
}

function FollowUpForm({ student, predictionId }: { student: StudentDetail; predictionId?: string }) {
  const qc = useQueryClient();
  const [type, setType] = useState<FollowUpType>("advising_meeting");
  const [notes, setNotes] = useState("");
  const [due, setDue] = useState("");
  const [done, setDone] = useState(false);
  const create = useMutation({
    mutationFn: () => api.post<FollowUp>(`/api/students/${student.id}/follow-ups`, {
      type, notes, due_date: due || null, prediction_id: predictionId ?? null,
    }),
    onSuccess: () => {
      setNotes(""); setDue(""); setDone(true);
      qc.invalidateQueries({ queryKey: ["student", student.id] });
      qc.invalidateQueries({ queryKey: ["follow-ups"] });
      qc.invalidateQueries({ queryKey: ["alerts"] });
    },
  });
  function submit(e: FormEvent) { e.preventDefault(); setDone(false); create.mutate(); }
  return (
    <Panel title="Record a follow-up">
      <form className="stack" style={{ gap: 10 }} onSubmit={submit}>
        {done && <div className="alert success">Follow-up recorded.</div>}
        <FieldErrors error={create.error} />
        <label className="field">Action
          <select value={type} onChange={(e) => setType(e.target.value as FollowUpType)}>
            {Object.entries(FOLLOW_UP_TYPES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
        <label className="field">Notes
          <textarea value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="What was agreed or planned" maxLength={4000} />
        </label>
        <label className="field">Due date (optional)
          <input type="date" value={due} onChange={(e) => setDue(e.target.value)} />
        </label>
        <button className="btn primary" type="submit" disabled={create.isPending || notes.trim().length < 3}>
          {create.isPending ? "Saving…" : "Save follow-up"}
        </button>
      </form>
    </Panel>
  );
}

function FollowUpsTab({ student }: { student: StudentDetail }) {
  const q = useStudentFollowUps(student.id);
  return (
    <Panel title="Follow-up record" flush>
      <QueryState q={q}>
        {(rows) => rows.length === 0 ? <Empty title="No follow-ups recorded">Use “Record a follow-up” on the Assessment tab.</Empty> : (
          <div>{rows.map((f) => <FollowUpRow key={f.id} f={f} />)}</div>
        )}
      </QueryState>
    </Panel>
  );
}

export function FollowUpRow({ f, showStudent }: { f: FollowUp; showStudent?: boolean }) {
  const { can } = useAuth();
  const qc = useQueryClient();
  const [status, setStatus] = useState<FollowUpStatus>(f.status);
  const [outcome, setOutcome] = useState(f.outcome ?? "");
  const [editing, setEditing] = useState(false);
  const save = useMutation({
    mutationFn: () => api.patch<FollowUp>(`/api/follow-ups/${f.id}`, { status, outcome: outcome || null }),
    onSuccess: () => { setEditing(false); qc.invalidateQueries({ queryKey: ["follow-ups"] }); qc.invalidateQueries({ queryKey: ["student", f.student_id] }); qc.invalidateQueries({ queryKey: ["alerts"] }); },
  });
  const overdue = f.due_date && ["open", "in_progress"].includes(f.status) && new Date(f.due_date) < new Date();
  return (
    <div style={{ padding: "12px 16px", borderBottom: "1px solid var(--border)" }}>
      <div className="row between">
        <div className="row">
          <strong style={{ fontWeight: 500 }}>{FOLLOW_UP_TYPES[f.type]}</strong>
          <span className="tag">{FOLLOW_UP_STATUS[f.status]}</span>
          {overdue && <span className="tag" style={{ color: "var(--danger)" }}>Overdue</span>}
          {showStudent && f.student_name && <Link to={`/prediction/${f.student_id}`}>{f.student_name}</Link>}
        </div>
        <span className="subtle">Due {date(f.due_date)} · assigned to {f.assigned_to}</span>
      </div>
      <p style={{ margin: "6px 0 0", whiteSpace: "pre-wrap" }}>{f.notes}</p>
      {f.outcome && <p className="muted" style={{ margin: "6px 0 0" }}><strong>Outcome:</strong> {f.outcome}</p>}
      <div className="subtle" style={{ marginTop: 4 }}>Created {dateTime(f.created_at)} by {f.created_by}</div>
      {can("followups:write") && !editing && !["completed", "cancelled"].includes(f.status) && (
        <button className="btn small" style={{ marginTop: 8 }} onClick={() => setEditing(true)}>Update status</button>
      )}
      {editing && (
        <div className="stack" style={{ marginTop: 8, maxWidth: 480 }}>
          <FieldErrors error={save.error} />
          <select value={status} onChange={(e) => setStatus(e.target.value as FollowUpStatus)} aria-label="Status">
            {Object.entries(FOLLOW_UP_STATUS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          <textarea value={outcome} onChange={(e) => setOutcome(e.target.value)} placeholder="Outcome (required when completing)" />
          <div className="row">
            <button className="btn primary small" onClick={() => save.mutate()} disabled={save.isPending}>Save</button>
            <button className="btn small" onClick={() => setEditing(false)}>Cancel</button>
          </div>
        </div>
      )}
    </div>
  );
}
