import { useState } from "react";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip as RTooltip, XAxis, YAxis } from "recharts";
import { useAcademicAnalytics, useAttendanceAnalytics, useDepartmentsAnalytics } from "../api/hooks";
import type { DepartmentRow, PassBucket } from "../api/types";
import { axisProps, Tooltip } from "../components/charts";
import { PageHeader } from "../components/Layout";
import { Empty, Kpi, Panel, QueryState, ViewToggle } from "../components/ui";
import { ACCENT, dec, GRID, int, pct } from "../format";

function RateBars({ data, name, title }: { data: PassBucket[] | { bucket: string; rate: number | null; students: number }[]; name: string; title: (b: string, n: number) => string }) {
  return (
    <div style={{ height: 240 }}>
      <ResponsiveContainer>
        <BarChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }} barCategoryGap="35%">
          <CartesianGrid stroke={GRID} vertical={false} />
          <XAxis dataKey="bucket" {...axisProps} />
          <YAxis {...axisProps} width={44} domain={[0, 1]} tickFormatter={(v: number) => pct(v)} />
          <RTooltip cursor={{ fill: "#f2f4f7" }} content={<Tooltip format={(v) => pct(Number(v))} title={(l, p) => title(String(l), Number(p?.students ?? 0))} />} />
          <Bar dataKey="rate" name={name} fill={ACCENT} radius={[4, 4, 0, 0]} maxBarSize={24} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

// ---- Academic ----------------------------------------------------------------------------
export function AcademicAnalytics() {
  const q = useAcademicAnalytics();
  return (
    <>
      <PageHeader title="Academic analytics" crumb="Analytics">First-semester performance, historical outcomes and current risk.</PageHeader>
      <div className="page">
        <QueryState q={q} rows={6}>
          {(a) => (
            <>
              <div className="grid cols-2">
                <Panel title="Historical dropout by semester-1 pass rate" description="Students with a known final outcome (graduated or withdrawn)">
                  {a.historical_dropout_by_sem1_pass_rate.length ? <RateBars data={a.historical_dropout_by_sem1_pass_rate} name="Dropout rate" title={(b, n) => `${b} of units passed · ${n} students`} /> : <Empty title="No historical outcomes" />}
                  <BucketTable rows={a.historical_dropout_by_sem1_pass_rate} rateLabel="Dropout rate" />
                </Panel>
                <Panel title="Current High-risk share by semester-1 pass rate" description="Active students who have semester-1 results">
                  {a.current_high_risk_by_sem1_pass_rate.length ? <RateBars data={a.current_high_risk_by_sem1_pass_rate} name="High-risk share" title={(b, n) => `${b} of units passed · ${n} students`} /> : <Empty title="No current results" />}
                  <BucketTable rows={a.current_high_risk_by_sem1_pass_rate} rateLabel="High-risk share" />
                </Panel>
              </div>
              <Panel title="Semester-1 performance by department" description="Active students; lowest average grade first" flush>
                <div className="table-wrap"><table className="data">
                  <thead><tr><th>Department</th><th className="r">Students with results</th><th className="r">Average grade (0–20)</th><th className="r">Units passed</th></tr></thead>
                  <tbody>{a.by_department.map((d) => (
                    <tr key={d.department_code}><td>{d.department_name}</td><td className="r">{d.students}</td><td className="r">{dec(d.mean_grade, 1)}</td><td className="r">{pct(d.pass_rate)}</td></tr>
                  ))}</tbody>
                </table></div>
              </Panel>
            </>
          )}
        </QueryState>
      </div>
    </>
  );
}

function BucketTable({ rows, rateLabel }: { rows: PassBucket[]; rateLabel: string }) {
  if (!rows.length) return null;
  return (
    <table className="data" style={{ marginTop: 10 }}>
      <thead><tr><th>Units passed</th><th className="r">Students</th><th className="r">Avg grade</th><th className="r">{rateLabel}</th></tr></thead>
      <tbody>{rows.map((r) => <tr key={r.bucket}><td>{r.bucket}</td><td className="r">{r.students}</td><td className="r">{dec(r.mean_grade, 1)}</td><td className="r">{pct(r.rate)}</td></tr>)}</tbody>
    </table>
  );
}

// ---- Departments ---------------------------------------------------------------------------
type SortKey = "high_share" | "students" | "historical_dropout_rate" | "mean_probability" | "department_name";

export function DepartmentAnalytics() {
  const q = useDepartmentsAnalytics();
  const [sort, setSort] = useState<SortKey>("high_share");
  const [view, setView] = useState<"chart" | "table">("table");
  const sorted = (rows: DepartmentRow[]) => [...rows].sort((a, b) =>
    sort === "department_name" ? a.department_name.localeCompare(b.department_name) : ((b[sort] ?? -1) as number) - ((a[sort] ?? -1) as number));
  return (
    <>
      <PageHeader title="Department analytics" crumb="Analytics">Current risk and historical outcomes by department (programme).</PageHeader>
      <div className="page">
        <QueryState q={q} rows={8}>
          {(rows) => (
            <Panel title="Departments" flush actions={
              <>
                <label className="row" style={{ fontSize: 12 }}>Sort
                  <select value={sort} onChange={(e) => setSort(e.target.value as SortKey)}>
                    <option value="high_share">High-risk share</option><option value="historical_dropout_rate">Historical dropout rate</option>
                    <option value="mean_probability">Mean risk</option><option value="students">Active students</option><option value="department_name">Name</option>
                  </select>
                </label>
                <ViewToggle value={view} onChange={setView} />
              </>
            }>
              {view === "chart" ? (
                <div className="panel-body">
                  <p className="subtle" style={{ marginTop: 0 }}>Share of active students currently in the High band.</p>
                  <div style={{ height: Math.max(260, rows.length * 30) }}>
                    <ResponsiveContainer>
                      <BarChart data={sorted(rows)} layout="vertical" margin={{ top: 0, right: 24, left: 8, bottom: 0 }} barCategoryGap={6}>
                        <CartesianGrid stroke={GRID} horizontal={false} />
                        <XAxis type="number" {...axisProps} domain={[0, 1]} tickFormatter={(v: number) => pct(v)} />
                        <YAxis type="category" dataKey="department_name" {...axisProps} width={230} />
                        <RTooltip cursor={{ fill: "#f2f4f7" }} content={<Tooltip format={(v) => pct(Number(v))} title={(l, p) => `${l} · ${p?.students} active`} />} />
                        <Bar dataKey="high_share" name="High-risk share" fill={ACCENT} radius={[0, 4, 4, 0]} maxBarSize={20} isAnimationActive={false} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              ) : (
                <div className="table-wrap"><table className="data">
                  <thead><tr><th>Department</th><th className="r">Active</th><th className="r">High</th><th className="r">Medium</th><th className="r">Low</th><th className="r">High share</th>
                    <th className="r">Mean risk</th><th className="r">Mean attendance</th><th className="r">Historical dropout</th><th className="r">Open follow-ups</th><th /></tr></thead>
                  <tbody>{sorted(rows).map((d) => (
                    <tr key={d.department_code}>
                      <td>{d.department_name}</td><td className="r">{d.students}</td><td className="r">{d.High}</td><td className="r">{d.Medium}</td><td className="r">{d.Low}</td>
                      <td className="r">{pct(d.high_share)}</td><td className="r">{pct(d.mean_probability)}</td><td className="r">{pct(d.mean_attendance)}</td>
                      <td className="r" title={`${d.historical_students} students with a known outcome`}>{pct(d.historical_dropout_rate)}</td>
                      <td className="r">{d.open_follow_ups}</td>
                      <td><Link to={`/students?department=${d.department_code}&sort=risk`}>Students</Link></td>
                    </tr>))}
                  </tbody>
                </table></div>
              )}
            </Panel>
          )}
        </QueryState>
        <p className="subtle">Small departments produce unstable rates; check the student counts before comparing.</p>
      </div>
    </>
  );
}

// ---- Attendance --------------------------------------------------------------------------------
export function AttendanceAnalytics() {
  const q = useAttendanceAnalytics();
  return (
    <>
      <PageHeader title="Attendance analytics" crumb="Analytics">Attendance patterns and their relationship with model risk.</PageHeader>
      <div className="page">
        <QueryState q={q} rows={6}>
          {(a) => a.students_with_data === 0 ? <Panel><Empty title="No attendance data recorded" /></Panel> : (
            <>
              {a.source === "synthetic_demo" && <div className="alert warn"><strong>Synthetic data.</strong> Attendance in this demonstration is generated, so its relationship with risk reflects the generator, not real behaviour. {a.note}</div>}
              <div className="grid cols-3">
                <Kpi label="Students with attendance data" value={int(a.students_with_data)} />
                <Kpi label="Below 75% attendance" value={int(a.below_75_percent)} foot={pct(a.below_75_percent / a.students_with_data) + " of students with data"} />
                <Kpi label="Weeks recorded" value={int(new Set(a.weekly.map((w) => `${w.semester}-${w.week}`)).size)} />
              </div>
              <div className="grid cols-2">
                <Panel title="High-risk share by attendance band">
                  <RateBars data={a.by_bucket.map((b) => ({ bucket: b.bucket, rate: b.high_share, students: b.students }))} name="High-risk share" title={(b, n) => `${b} attendance · ${n} students`} />
                  <table className="data" style={{ marginTop: 10 }}>
                    <thead><tr><th>Attendance</th><th className="r">Students</th><th className="r">High-risk share</th><th className="r">Mean risk</th></tr></thead>
                    <tbody>{a.by_bucket.map((b) => <tr key={b.bucket}><td>{b.bucket}</td><td className="r">{b.students}</td><td className="r">{pct(b.high_share)}</td><td className="r">{pct(b.mean_probability)}</td></tr>)}</tbody>
                  </table>
                </Panel>
                <Panel title="Average weekly attendance" description="All active students with records">
                  <div style={{ height: 260 }}>
                    <ResponsiveContainer>
                      <LineChart data={a.weekly.map((w) => ({ ...w, label: `S${w.semester} W${w.week}` }))} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
                        <CartesianGrid stroke={GRID} vertical={false} />
                        <XAxis dataKey="label" {...axisProps} interval="preserveStartEnd" />
                        <YAxis {...axisProps} width={44} domain={[0.5, 1]} tickFormatter={(v: number) => pct(v)} />
                        <ReferenceLine y={0.75} stroke="#b9bfca" />
                        <RTooltip content={<Tooltip format={(v) => pct(Number(v), 1)} />} />
                        <Line dataKey="rate" name="Attendance" stroke={ACCENT} strokeWidth={2} dot={false} activeDot={{ r: 4, strokeWidth: 2, stroke: "#fff" }} isAnimationActive={false} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                  <p className="subtle">Grey line: 75% attendance.</p>
                </Panel>
              </div>
            </>
          )}
        </QueryState>
      </div>
    </>
  );
}
