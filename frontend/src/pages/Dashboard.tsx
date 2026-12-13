import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip as RTooltip, XAxis, YAxis } from "recharts";
import { useAcademicAnalytics, useAlerts, useAttendanceAnalytics, useDepartmentsAnalytics, useOverview, useRecent, useSemesters, useTrend } from "../api/hooks";
import { useAuth } from "../auth";
import { axisProps, BandLegend, SegmentBar, Tooltip } from "../components/charts";
import { PageHeader } from "../components/Layout";
import { Empty, Kpi, Panel, QueryState, RiskBadge, ViewToggle } from "../components/ui";
import { ACCENT, BAND_COLOR, BANDS, date, dateTime, GRID, int, pct, riskPct } from "../format";

export default function Dashboard() {
  const { can } = useAuth();
  const overview = useOverview();
  return (
    <>
      <PageHeader title="Institutional dashboard" crumb="Overview"
        actions={can("students:read") && <Link className="btn" to="/risk">Open risk analysis</Link>}>
        {overview.data?.last_batch_run
          ? <>Last full assessment {dateTime(overview.data.last_batch_run.created_at)} · {int(overview.data.last_batch_run.scored)} students scored</>
          : "No full assessment run yet"}
      </PageHeader>
      <div className="page">
        <QueryState q={overview} rows={2}>
          {(o) => (
            <div className="grid cols-5">
              <Kpi label="Active students" value={int(o.total_students)} foot={`${int(o.assessed)} assessed · ${int(o.unassessed)} pending`} />
              <Kpi label="Students at risk" value={int(o.at_risk)} foot={`Medium or High · ${pct(o.total_students ? o.at_risk / o.total_students : 0)} of active`} />
              <Kpi label="High risk" marker={BAND_COLOR.High} value={int(o.by_band.High)} foot="Priority outreach" />
              <Kpi label="Medium risk" marker={BAND_COLOR.Medium} value={int(o.by_band.Medium)} foot="Check-in recommended" />
              <Kpi label="Low risk" marker={BAND_COLOR.Low} value={int(o.by_band.Low)} foot={`${int(o.open_follow_ups)} open follow-ups · ${int(o.overdue_follow_ups)} overdue`} />
            </div>
          )}
        </QueryState>

        <div className="grid cols-3">
          <Panel title="Risk distribution" description="Active students by current risk band" className="span-2">
            <QueryState q={overview}>{(o) => <SegmentBar counts={o.by_band} total={o.assessed} />}</QueryState>
            <TrendChart />
          </Panel>
          <AlertsPanel />
        </div>

        <div className="grid cols-2">
          <DepartmentChart />
          <SemesterChart />
        </div>
        <div className="grid cols-2">
          <AttendanceChart />
          <AcademicChart />
        </div>
        {can("students:read", "predictions:read") && <RecentPanel />}
      </div>
    </>
  );
}

function TrendChart() {
  const trend = useTrend();
  return (
    <div style={{ marginTop: 18 }}>
      <div className="row between" style={{ marginBottom: 6 }}>
        <h3>Risk trend across assessment runs</h3>
        <BandLegend />
      </div>
      <QueryState q={trend}>
        {(t) => t.length < 2 ? (
          <Empty title="Not enough history yet">A trend appears after two or more full assessment runs ({t.length} so far).</Empty>
        ) : (
          <div style={{ height: 200 }}>
            <ResponsiveContainer>
              <LineChart data={t.map((p) => ({ ...p, label: date(p.created_at) }))} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
                <CartesianGrid stroke={GRID} vertical={false} />
                <XAxis dataKey="label" {...axisProps} />
                <YAxis {...axisProps} width={40} allowDecimals={false} />
                <RTooltip content={<Tooltip />} />
                {BANDS.map((b) => <Line key={b} dataKey={b} name={`${b} risk`} stroke={BAND_COLOR[b]} strokeWidth={2} dot={{ r: 4, strokeWidth: 2, stroke: "#fff" }} isAnimationActive={false} />)}
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </QueryState>
    </div>
  );
}

function AlertsPanel() {
  const alerts = useAlerts();
  const { can } = useAuth();
  const sev: Record<string, string> = { high: "High", medium: "Medium", low: "Low" };
  return (
    <Panel title="Alerts" description="Items that need staff attention">
      <QueryState q={alerts}>
        {(a) => a.items.length === 0 ? <Empty title="No alerts">Everything is up to date.</Empty> : (
          <div className="stack" style={{ gap: 10 }}>
            {a.items.map((i) => (
              <div key={i.code} className="row" style={{ alignItems: "flex-start", flexWrap: "nowrap" }}>
                <span className={`tag`} style={{ minWidth: 54, textAlign: "center" }}>{sev[i.severity]}</span>
                <span>{i.message}</span>
              </div>
            ))}
            {can("students:read") && a.high_risk_without_follow_up.length > 0 && (
              <div style={{ marginTop: 6 }}>
                <div className="subtle" style={{ marginBottom: 4 }}>Highest-risk students without a follow-up</div>
                {a.high_risk_without_follow_up.slice(0, 5).map((s) => (
                  <div key={s.student_id} className="row between" style={{ padding: "3px 0" }}>
                    <Link to={`/prediction/${s.student_id}`}>{s.student_name}</Link>
                    <span className="num muted">{riskPct(s.probability)}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </QueryState>
    </Panel>
  );
}

function DepartmentChart() {
  const q = useDepartmentsAnalytics();
  const [view, setView] = useState<"chart" | "table">("chart");
  return (
    <Panel title="Department-wise risk" description="Top 10 departments by share of High-risk students"
      actions={<><Link className="btn small" to="/departments">All departments</Link><ViewToggle value={view} onChange={setView} /></>}>
      <QueryState q={q}>
        {(rows) => {
          const top = rows.slice(0, 10).map((r) => ({ ...r, name: r.department_name }));
          return view === "table" ? (
            <div className="table-wrap"><table className="data">
              <thead><tr><th>Department</th><th className="r">Students</th><th className="r">High</th><th className="r">Medium</th><th className="r">Low</th></tr></thead>
              <tbody>{top.map((r) => <tr key={r.department_code}><td>{r.name}</td><td className="r">{r.students}</td><td className="r">{r.High}</td><td className="r">{r.Medium}</td><td className="r">{r.Low}</td></tr>)}</tbody>
            </table></div>
          ) : (
            <>
              <BandLegend />
              <div style={{ height: 320, marginTop: 8 }}>
                <ResponsiveContainer>
                  <BarChart data={top} layout="vertical" margin={{ top: 0, right: 16, left: 8, bottom: 0 }} barCategoryGap={6}>
                    <CartesianGrid stroke={GRID} horizontal={false} />
                    <XAxis type="number" {...axisProps} allowDecimals={false} />
                    <YAxis type="category" dataKey="name" {...axisProps} width={190} tickFormatter={(v: string) => (v.length > 30 ? v.slice(0, 29) + "…" : v)} />
                    <RTooltip cursor={{ fill: "#f2f4f7" }} content={<Tooltip />} />
                    {(["High", "Medium", "Low"] as const).map((b, i, arr) => (
                      <Bar key={b} dataKey={b} name={`${b} risk`} stackId="a" fill={BAND_COLOR[b]} stroke="#fff" strokeWidth={1}
                        radius={i === arr.length - 1 ? [0, 4, 4, 0] : undefined} maxBarSize={22} isAnimationActive={false} />
                    ))}
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </>
          );
        }}
      </QueryState>
    </Panel>
  );
}

function SemesterChart() {
  const q = useSemesters();
  return (
    <Panel title="Semester-wise risk" description="Active students by current semester and risk band">
      <QueryState q={q}>
        {(rows) => (
          <>
            <BandLegend />
            <div style={{ height: 240, marginTop: 8 }}>
              <ResponsiveContainer>
                <BarChart data={rows.map((r) => ({ ...r, name: `Semester ${r.semester}` }))} margin={{ top: 8, right: 8, left: 0, bottom: 0 }} barCategoryGap="30%">
                  <CartesianGrid stroke={GRID} vertical={false} />
                  <XAxis dataKey="name" {...axisProps} />
                  <YAxis {...axisProps} width={40} allowDecimals={false} />
                  <RTooltip cursor={{ fill: "#f2f4f7" }} content={<Tooltip />} />
                  {(["Low", "Medium", "High"] as const).map((b, i, arr) => (
                    <Bar key={b} dataKey={b} name={`${b} risk`} stackId="s" fill={BAND_COLOR[b]} stroke="#fff" strokeWidth={1}
                      radius={i === arr.length - 1 ? [4, 4, 0, 0] : undefined} maxBarSize={24} isAnimationActive={false} />
                  ))}
                </BarChart>
              </ResponsiveContainer>
            </div>
            <table className="data" style={{ marginTop: 10 }}>
              <thead><tr><th>Semester</th><th className="r">Students</th><th className="r">High-risk share</th></tr></thead>
              <tbody>{rows.map((r) => <tr key={r.semester}><td>Semester {r.semester}</td><td className="r">{r.students}</td><td className="r">{pct(r.high_share)}</td></tr>)}</tbody>
            </table>
          </>
        )}
      </QueryState>
    </Panel>
  );
}

function AttendanceChart() {
  const q = useAttendanceAnalytics();
  return (
    <Panel title="Attendance and risk" description="Share of students in the High band, by attendance rate"
      actions={<Link className="btn small" to="/attendance">Details</Link>}>
      <QueryState q={q}>
        {(a) => a.students_with_data === 0 ? <Empty title="No attendance data recorded" /> : (
          <>
            {a.source === "synthetic_demo" && <div className="alert warn" style={{ marginBottom: 10 }}>Attendance in this demo is synthetic. Attendance is not a model input.</div>}
            <div style={{ height: 220 }}>
              <ResponsiveContainer>
                <BarChart data={a.by_bucket} margin={{ top: 8, right: 8, left: 0, bottom: 0 }} barCategoryGap="35%">
                  <CartesianGrid stroke={GRID} vertical={false} />
                  <XAxis dataKey="bucket" {...axisProps} />
                  <YAxis {...axisProps} width={44} tickFormatter={(v: number) => pct(v)} domain={[0, 1]} />
                  <RTooltip cursor={{ fill: "#f2f4f7" }} content={<Tooltip format={(v) => pct(Number(v))} title={(l, p) => `${l} attendance · ${p?.students} students`} />} />
                  <Bar dataKey="high_share" name="High-risk share" fill={ACCENT} radius={[4, 4, 0, 0]} maxBarSize={24} isAnimationActive={false} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </>
        )}
      </QueryState>
    </Panel>
  );
}

function AcademicChart() {
  const q = useAcademicAnalytics();
  return (
    <Panel title="Academic performance and dropout" description="Historical students: dropout rate by share of semester-1 units passed"
      actions={<Link className="btn small" to="/academic">Details</Link>}>
      <QueryState q={q}>
        {(a) => a.historical_dropout_by_sem1_pass_rate.length === 0 ? <Empty title="No historical outcomes recorded" /> : (
          <div style={{ height: 248 }}>
            <ResponsiveContainer>
              <BarChart data={a.historical_dropout_by_sem1_pass_rate} margin={{ top: 8, right: 8, left: 0, bottom: 0 }} barCategoryGap="35%">
                <CartesianGrid stroke={GRID} vertical={false} />
                <XAxis dataKey="bucket" {...axisProps} />
                <YAxis {...axisProps} width={44} tickFormatter={(v: number) => pct(v)} domain={[0, 1]} />
                <RTooltip cursor={{ fill: "#f2f4f7" }} content={<Tooltip format={(v) => pct(Number(v))} title={(l, p) => `${l} of units passed · ${p?.students} students`} />} />
                <Bar dataKey="rate" name="Dropout rate" fill={ACCENT} radius={[4, 4, 0, 0]} maxBarSize={24} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </QueryState>
    </Panel>
  );
}

function RecentPanel() {
  const q = useRecent();
  const nav = useNavigate();
  return (
    <Panel title="Recently evaluated students" flush>
      <QueryState q={q}>
        {(rows) => rows.length === 0 ? <Empty title="No assessments yet" /> : (
          <div className="table-wrap"><table className="data">
            <thead><tr><th>Student</th><th>Number</th><th>Department</th><th>Risk</th><th>Model stage</th><th>Assessed</th><th>By</th></tr></thead>
            <tbody>{rows.map((r) => (
              <tr key={r.prediction_id} className="clickable" onClick={() => nav(`/prediction/${r.student_id}`)}>
                <td><Link to={`/prediction/${r.student_id}`} onClick={(e) => e.stopPropagation()}>{r.student_name}</Link></td>
                <td className="num">{r.student_number}</td><td>{r.department_name}</td>
                <td><RiskBadge band={r.risk_band} probability={r.probability} /></td>
                <td>{r.stage === "semester_1" ? "Semester 1" : "Enrolment"}</td>
                <td>{dateTime(r.created_at)}</td><td className="muted">{r.created_by}</td>
              </tr>))}
            </tbody>
          </table></div>
        )}
      </QueryState>
    </Panel>
  );
}
