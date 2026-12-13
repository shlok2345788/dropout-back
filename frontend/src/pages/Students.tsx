import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useDepartments, useStudents } from "../api/hooks";
import { useAuth } from "../auth";
import { PageHeader } from "../components/Layout";
import { Empty, ErrorState, Loading, Pager, Panel, RiskBadge } from "../components/ui";
import { fullName, int, pct } from "../format";

const PAGE_SIZE = 25;

export default function Students() {
  const [params, setParams] = useSearchParams();
  const nav = useNavigate();
  const { can } = useAuth();
  const depts = useDepartments();
  const [search, setSearch] = useState(params.get("q") ?? "");

  const query = {
    q: params.get("q") ?? undefined,
    department: params.get("department") ?? undefined,
    risk_band: params.get("risk_band") ?? undefined,
    status: params.get("status") ?? "active",
    semester: params.get("semester") ? Number(params.get("semester")) : undefined,
    sort: params.get("sort") ?? "name",
    page: Number(params.get("page") ?? 1),
    page_size: PAGE_SIZE,
  };
  const students = useStudents(query);

  function set(key: string, value: string | undefined) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value); else next.delete(key);
    if (key !== "page") next.delete("page");
    setParams(next, { replace: true });
  }

  // Debounced search so typing does not fire a request per keystroke.
  useEffect(() => {
    const t = setTimeout(() => { if ((params.get("q") ?? "") !== search) set("q", search.trim() || undefined); }, 300);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search]);

  return (
    <>
      <PageHeader title="Student directory" crumb="Students"
        actions={can("students:write") && <Link className="btn primary" to="/students/new">Add student</Link>}>
        {students.data ? `${int(students.data.total)} students match the current filters` : " "}
      </PageHeader>
      <div className="page">
        <div className="filters" role="search">
          <label className="field">Search
            <input type="search" placeholder="Name or student number" value={search} onChange={(e) => setSearch(e.target.value)} />
          </label>
          <label className="field">Department
            <select value={query.department ?? ""} onChange={(e) => set("department", e.target.value || undefined)}>
              <option value="">All departments</option>
              {depts.data?.map((d) => <option key={d.code} value={d.code}>{d.name}</option>)}
            </select>
          </label>
          <label className="field">Risk band
            <select value={query.risk_band ?? ""} onChange={(e) => set("risk_band", e.target.value || undefined)}>
              <option value="">All</option><option>High</option><option>Medium</option><option>Low</option><option value="Unassessed">Not assessed</option>
            </select>
          </label>
          <label className="field">Semester
            <select value={query.semester ?? ""} onChange={(e) => set("semester", e.target.value || undefined)}>
              <option value="">All</option>{[1, 2, 3, 4, 5, 6].map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
          </label>
          <label className="field">Status
            <select value={query.status} onChange={(e) => set("status", e.target.value)}>
              <option value="active">Active</option><option value="withdrawn">Withdrawn</option><option value="graduated">Graduated</option>
            </select>
          </label>
          <label className="field">Sort by
            <select value={query.sort} onChange={(e) => set("sort", e.target.value)}>
              <option value="name">Name</option><option value="risk">Highest risk first</option>
              <option value="student_number">Student number</option><option value="department">Department</option>
            </select>
          </label>
        </div>

        <Panel flush>
          {students.isLoading ? <div className="panel-body"><Loading rows={8} /></div>
            : students.isError ? <div className="panel-body"><ErrorState error={students.error} retry={() => students.refetch()} /></div>
            : students.data!.items.length === 0 ? <Empty title="No students match these filters">Try clearing a filter or the search term.</Empty>
            : (
              <>
                <div className="table-wrap" style={{ opacity: students.isFetching ? 0.6 : 1 }}>
                  <table className="data">
                    <thead><tr>
                      <th>Student</th><th>Number</th><th>Department</th><th className="r">Semester</th><th className="r">Intake</th>
                      <th>Current risk</th><th className="r">Attendance</th><th className="r">Open follow-ups</th>
                    </tr></thead>
                    <tbody>
                      {students.data!.items.map((s) => (
                        <tr key={s.id} className="clickable" onClick={() => nav(`/prediction/${s.id}`)}>
                          <td><Link to={`/prediction/${s.id}`} onClick={(e) => e.stopPropagation()}>{fullName(s)}</Link></td>
                          <td className="num">{s.student_number}</td>
                          <td>{s.department_name}</td>
                          <td className="r">{s.current_semester}</td>
                          <td className="r">{s.intake_year}</td>
                          <td><RiskBadge band={s.latest_risk?.risk_band} probability={s.latest_risk?.probability} /></td>
                          <td className="r">{pct(s.attendance_rate)}</td>
                          <td className="r">{s.open_follow_ups || "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <Pager page={query.page} pageSize={PAGE_SIZE} total={students.data!.total} onPage={(p) => set("page", String(p))} />
              </>
            )}
        </Panel>
      </div>
    </>
  );
}
