import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { useFollowUps, useOverview, useStudents, useThresholds } from "../api/hooks";
import type { BatchRun } from "../api/types";
import { useAuth } from "../auth";
import { SegmentBar } from "../components/charts";
import { PageHeader } from "../components/Layout";
import { Empty, ErrorState, Kpi, Pager, Panel, QueryState, RiskBadge, Tabs } from "../components/ui";
import { BAND_COLOR, dateTime, fullName, int, pct, STAGE_LABEL } from "../format";
import { FollowUpRow } from "./Prediction";

export default function RiskAnalysis() {
  const { can } = useAuth();
  const overview = useOverview();
  const thresholds = useThresholds();
  const qc = useQueryClient();
  const batch = useMutation({
    mutationFn: () => api.post<BatchRun>("/api/predictions/batch"),
    onSuccess: () => qc.invalidateQueries(),
  });
  return (
    <>
      <PageHeader title="Risk analysis" crumb="Students"
        actions={can("predictions:run") && (
          <button className="btn primary" disabled={batch.isPending} onClick={() => {
            if (confirm("Re-assess every active student with the current models and thresholds?")) batch.mutate();
          }}>{batch.isPending ? "Assessing all students…" : "Assess all active students"}</button>
        )}>
        Current risk across all active students, and the outreach queue.
      </PageHeader>
      <div className="page">
        {batch.isError && <ErrorState error={batch.error} />}
        {batch.data && <div className="alert success">Assessment run complete: {int(batch.data.scored)} students scored (High {batch.data.by_band.High ?? 0}, Medium {batch.data.by_band.Medium ?? 0}, Low {batch.data.by_band.Low ?? 0}).</div>}
        <QueryState q={overview}>
          {(o) => (
            <div className="grid cols-4">
              <Kpi label="High risk" marker={BAND_COLOR.High} value={int(o.by_band.High)} foot={pct(o.assessed ? o.by_band.High / o.assessed : 0) + " of assessed"} />
              <Kpi label="Medium risk" marker={BAND_COLOR.Medium} value={int(o.by_band.Medium)} foot={pct(o.assessed ? o.by_band.Medium / o.assessed : 0) + " of assessed"} />
              <Kpi label="Open follow-ups" value={int(o.open_follow_ups)} foot={`${int(o.overdue_follow_ups)} overdue`} />
              <Kpi label="Not assessed" value={int(o.unassessed)} foot="Records changed since last run, or new" />
            </div>
          )}
        </QueryState>
        <div className="grid cols-3">
          <Panel title="Distribution" className="span-2">
            <QueryState q={overview}>{(o) => <SegmentBar counts={o.by_band} total={o.assessed} />}</QueryState>
          </Panel>
          <Panel title="How bands are set" description="Configurable by administrators in Settings">
            <QueryState q={thresholds}>
              {(t) => (
                <table className="data">
                  <thead><tr><th>Model</th><th className="r">Medium from</th><th className="r">High from</th></tr></thead>
                  <tbody>{Object.entries(t.stages).map(([stage, s]) => (
                    <tr key={stage}><td>{STAGE_LABEL[stage]}</td><td className="r">{pct(s.medium)}</td><td className="r">{pct(s.high)}</td></tr>
                  ))}</tbody>
                </table>
              )}
            </QueryState>
            <p className="subtle" style={{ marginTop: 8 }}>Cut-offs are chosen on validation data (High: ≥ 85% precision; Medium: ≥ 90% recall), not fixed scientific limits.</p>
          </Panel>
        </div>
        {can("students:read") ? <Queues /> : (
          <div className="alert info">Your role shows aggregated figures only. Individual student lists are available to counsellors, faculty and administrators.</div>
        )}
      </div>
    </>
  );
}

function Queues() {
  const [tab, setTab] = useState<"students" | "followups">("students");
  return (
    <div className="stack" style={{ gap: 12 }}>
      <Tabs value={tab} onChange={setTab} options={[{ value: "students", label: "High-risk students" }, { value: "followups", label: "Follow-up queue" }]} />
      {tab === "students" ? <HighRiskList /> : <FollowUpQueue />}
    </div>
  );
}

function HighRiskList() {
  const [page, setPage] = useState(1);
  const q = useStudents({ risk_band: "High", sort: "risk", page, page_size: 20 });
  return (
    <Panel flush>
      {q.isError ? <div className="panel-body"><ErrorState error={q.error} /></div> : (
        <QueryState q={q}>
          {(d) => d.items.length === 0 ? <Empty title="No high-risk students" /> : (
            <>
              <div className="table-wrap"><table className="data">
                <thead><tr><th>Student</th><th>Department</th><th className="r">Semester</th><th>Risk</th><th>Model stage</th><th>Assessed</th><th className="r">Open follow-ups</th></tr></thead>
                <tbody>{d.items.map((s) => (
                  <tr key={s.id}>
                    <td><Link to={`/prediction/${s.id}`}>{fullName(s)}</Link> <span className="subtle">{s.student_number}</span></td>
                    <td>{s.department_name}</td><td className="r">{s.current_semester}</td>
                    <td><RiskBadge band={s.latest_risk?.risk_band} probability={s.latest_risk?.probability} /></td>
                    <td>{s.latest_risk && (s.latest_risk.stage === "semester_1" ? "Semester 1" : "Enrolment")}</td>
                    <td>{dateTime(s.latest_risk?.assessed_at)}</td>
                    <td className="r">{s.open_follow_ups ? s.open_follow_ups : <span style={{ color: "var(--danger)" }}>None</span>}</td>
                  </tr>))}
                </tbody>
              </table></div>
              <Pager page={page} pageSize={20} total={d.total} onPage={setPage} />
            </>
          )}
        </QueryState>
      )}
    </Panel>
  );
}

function FollowUpQueue() {
  const [status, setStatus] = useState("open");
  const [mine, setMine] = useState(false);
  const [page, setPage] = useState(1);
  const q = useFollowUps({ status: status || undefined, mine, page, page_size: 15 });
  return (
    <Panel flush title="Follow-ups" actions={
      <>
        <select value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }} aria-label="Status filter">
          <option value="">All statuses</option><option value="open">Open</option><option value="in_progress">In progress</option>
          <option value="completed">Completed</option><option value="cancelled">Cancelled</option>
        </select>
        <label className="row" style={{ fontSize: 12 }}><input type="checkbox" checked={mine} onChange={(e) => { setMine(e.target.checked); setPage(1); }} /> Assigned to me</label>
      </>
    }>
      <QueryState q={q}>
        {(d) => d.items.length === 0 ? <Empty title="No follow-ups in this view" /> : (
          <>
            {d.items.map((f) => <FollowUpRow key={f.id} f={f} showStudent />)}
            <Pager page={page} pageSize={15} total={d.total} onPage={setPage} />
          </>
        )}
      </QueryState>
    </Panel>
  );
}

