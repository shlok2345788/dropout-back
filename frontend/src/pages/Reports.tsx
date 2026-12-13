import { useState } from "react";
import { download } from "../api/client";
import { useDepartments, useModels } from "../api/hooks";
import { useAuth } from "../auth";
import { PageHeader } from "../components/Layout";
import { ErrorState, Panel } from "../components/ui";
import { STAGE_LABEL } from "../format";

function ExportButton({ path, query, label }: { path: string; query?: Record<string, string | undefined>; label: string }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  return (
    <div className="stack">
      <button className="btn" disabled={busy} onClick={async () => {
        setBusy(true); setError(null);
        try { await download(path, query); } catch (e) { setError(e); } finally { setBusy(false); }
      }}>{busy ? "Preparing…" : label}</button>
      {error ? <ErrorState error={error} /> : null}
    </div>
  );
}

export default function Reports() {
  const { can } = useAuth();
  const depts = useDepartments();
  const models = useModels();
  const [band, setBand] = useState("");
  const [dept, setDept] = useState("");
  return (
    <>
      <PageHeader title="Reports & export" crumb="Analytics">
        Exports are generated from live data at the moment of download and every export is recorded in the audit log.
      </PageHeader>
      <div className="page">
        <div className="grid cols-2">
          {can("students:read") && (
            <Panel title="Student risk register (CSV)" description="Active students with current risk band, probability, model version and attendance">
              <div className="filters" style={{ marginBottom: 12 }}>
                <label className="field">Risk band
                  <select value={band} onChange={(e) => setBand(e.target.value)}><option value="">All</option><option>High</option><option>Medium</option><option>Low</option></select>
                </label>
                <label className="field">Department
                  <select value={dept} onChange={(e) => setDept(e.target.value)}>
                    <option value="">All departments</option>{depts.data?.map((d) => <option key={d.code} value={d.code}>{d.name}</option>)}
                  </select>
                </label>
              </div>
              <ExportButton path="/api/reports/students.csv" query={{ risk_band: band || undefined, department: dept || undefined }} label="Download CSV" />
              <p className="subtle" style={{ marginBottom: 0 }}>Contains personal data. Store and share it according to your institution's data-protection policy.</p>
            </Panel>
          )}
          <Panel title="Department risk report (CSV)" description="Per department: active students by band, mean risk, attendance, historical dropout rate, open follow-ups">
            <ExportButton path="/api/reports/departments.csv" label="Download CSV" />
          </Panel>
          <Panel title="Semester risk report (CSV)" description="Active students by current semester and risk band">
            <ExportButton path="/api/reports/semesters.csv" label="Download CSV" />
          </Panel>
          {can("followups:read") && (
            <Panel title="Follow-up log (CSV)" description="All follow-up actions with status, assignee and outcome">
              <ExportButton path="/api/reports/follow-ups.csv" label="Download CSV" />
            </Panel>
          )}
          <Panel title="Model evaluation report (PDF)" description="Test-set metrics, cross-validation, feature importance and subgroup checks for each active model">
            <div className="row">
              {models.data?.filter((m) => m.is_active).map((m) => (
                <ExportButton key={m.version} path={`/api/models/${m.version}/report.pdf`} label={STAGE_LABEL[m.stage]} />
              ))}
            </div>
          </Panel>
          {can("students:read") && (
            <Panel title="Student assessment report (PDF)" description="Individual report with current assessment, factors, academic record and follow-up history">
              <p style={{ margin: 0 }}>Open a student in <strong>Dropout Prediction</strong> and use <em>Download PDF</em>.</p>
            </Panel>
          )}
        </div>
      </div>
    </>
  );
}
