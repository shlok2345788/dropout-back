import { Fragment, useEffect, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { useAudit, useThresholds, useUsers } from "../api/hooks";
import type { AtThreshold, Role, ThresholdStage, User } from "../api/types";
import { useAuth } from "../auth";
import { PageHeader } from "../components/Layout";
import { Empty, FieldErrors, Pager, Panel, QueryState, Tabs } from "../components/ui";
import { dateTime, dec, pct, STAGE_LABEL } from "../format";

type Tab = "account" | "thresholds" | "users" | "audit";

export default function Settings() {
  const { can } = useAuth();
  const options: { value: Tab; label: string }[] = [{ value: "account", label: "My account" }];
  if (can("models:read")) options.push({ value: "thresholds", label: "Risk thresholds" });
  if (can("users:manage")) options.push({ value: "users", label: "Users & roles" });
  if (can("audit:read")) options.push({ value: "audit", label: "Audit log" });
  const [tab, setTab] = useState<Tab>("account");
  return (
    <>
      <PageHeader title="Settings" crumb="System" />
      <div className="page">
        <Tabs value={tab} onChange={setTab} options={options} />
        {tab === "account" && <Account />}
        {tab === "thresholds" && <Thresholds editable={can("settings:manage")} />}
        {tab === "users" && <Users />}
        {tab === "audit" && <Audit />}
      </div>
    </>
  );
}

function Account() {
  const { user, logout } = useAuth();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const change = useMutation({
    mutationFn: () => api.post("/api/auth/change-password", { current_password: current, new_password: next }),
    // The server revokes every session for this account, including this one.
    onSuccess: () => { setCurrent(""); setNext(""); setConfirm(""); window.setTimeout(logout, 2500); },
  });
  const mismatch = confirm.length > 0 && next !== confirm;
  return (
    <div className="grid cols-2">
      <Panel title="Profile">
        <dl className="props">
          <dt>Name</dt><dd>{user?.full_name}</dd>
          <dt>Email</dt><dd>{user?.email}</dd>
          <dt>Role</dt><dd>{user?.role}</dd>
          <dt>Last sign-in</dt><dd>{dateTime(user?.last_login_at)}</dd>
          <dt>Permissions</dt><dd>{user?.permissions.map((p) => <span key={p} className="tag" style={{ marginRight: 4 }}>{p}</span>)}</dd>
        </dl>
      </Panel>
      <Panel title="Change password" description="At least 10 characters, mixing three of: lowercase, uppercase, digits, symbols. Changing it signs out all of your sessions.">
        <form className="stack" onSubmit={(e) => { e.preventDefault(); if (!mismatch) change.mutate(); }}>
          <label className="field">Current password<input type="password" autoComplete="current-password" required value={current} onChange={(e) => setCurrent(e.target.value)} /></label>
          <label className="field">New password<input type="password" autoComplete="new-password" required minLength={10} value={next} onChange={(e) => setNext(e.target.value)} /></label>
          <label className="field">Confirm new password<input type="password" autoComplete="new-password" required value={confirm} onChange={(e) => setConfirm(e.target.value)} /></label>
          {mismatch && <div className="alert warn">Passwords do not match.</div>}
          <FieldErrors error={change.error} />
          {change.isSuccess && <div className="alert success">Password changed. All sessions have been signed out; you will be returned to the sign-in page.</div>}
          <div><button className="btn primary" disabled={change.isPending || mismatch}>Change password</button></div>
        </form>
      </Panel>
    </div>
  );
}

type Pairs = Record<"enrolment" | "semester_1", { medium: string; high: string }>;
type Preview = Record<string, { model_version: string; test_rows: number; medium: AtThreshold; high: AtThreshold }>;

function Thresholds({ editable }: { editable: boolean }) {
  const q = useThresholds();
  const qc = useQueryClient();
  const [form, setForm] = useState<Pairs | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);

  useEffect(() => {
    if (q.data && !form) {
      const s = q.data.stages;
      setForm({
        enrolment: { medium: pctStr(s.enrolment.medium), high: pctStr(s.enrolment.high) },
        semester_1: { medium: pctStr(s.semester_1.medium), high: pctStr(s.semester_1.high) },
      });
    }
  }, [q.data, form]);

  const body = () => form && Object.fromEntries(Object.entries(form).map(([k, v]) => [k, { medium: Number(v.medium) / 100, high: Number(v.high) / 100 }]));
  const previewM = useMutation({ mutationFn: () => api.post<Preview>("/api/settings/thresholds/preview", body()), onSuccess: setPreview });
  const save = useMutation({
    mutationFn: () => api.put("/api/settings/thresholds", body()),
    onSuccess: () => { setPreview(null); qc.invalidateQueries(); },
  });
  const reset = () => {
    if (!q.data) return;
    const s = q.data.stages;
    setForm({
      enrolment: { medium: pctStr(s.enrolment.model_defaults.medium), high: pctStr(s.enrolment.model_defaults.high) },
      semester_1: { medium: pctStr(s.semester_1.model_defaults.medium), high: pctStr(s.semester_1.model_defaults.high) },
    });
    setPreview(null);
  };

  return (
    <QueryState q={q}>
      {(data) => (
        <div className="stack" style={{ gap: 16 }}>
          <div className="alert info">
            A student is placed in the <strong>High</strong> band when their estimated probability is at or above the High cut-off, and <strong>Medium</strong> when at or above the Medium cut-off.
            Lower cut-offs reach more students who will drop out but also flag more who would not. Every change is validated on the model's held-out test set and recorded in the audit log.
            Changing cut-offs re-bands future assessments only; run a new batch assessment to update everyone.
          </div>
          <div className="grid cols-2">
            {(["semester_1", "enrolment"] as const).map((stage) => (
              <StagePanel key={stage} stage={stage} s={data.stages[stage]} editable={editable}
                value={form?.[stage]} onChange={(v) => { setForm((f) => f && { ...f, [stage]: v }); setPreview(null); }}
                preview={preview?.[stage]} />
            ))}
          </div>
          {editable && (
            <div className="row">
              <button className="btn" disabled={previewM.isPending} onClick={() => previewM.mutate()}>Preview impact</button>
              <button className="btn primary" disabled={save.isPending || !preview} title={preview ? undefined : "Preview the impact first"}
                onClick={() => save.mutate()}>Save cut-offs</button>
              <button className="btn" onClick={reset}>Reset to model defaults</button>
              <span className="subtle">Last changed {data.updated_at ? `${dateTime(data.updated_at)} by ${data.updated_by}` : "never (model defaults)"}</span>
            </div>
          )}
          <FieldErrors error={previewM.error ?? save.error} />
          {save.isSuccess && <div className="alert success">Cut-offs saved.</div>}
        </div>
      )}
    </QueryState>
  );
}

const pctStr = (n: number) => (n * 100).toFixed(1);

function StagePanel({ stage, s, editable, value, onChange, preview }: {
  stage: "enrolment" | "semester_1"; s: ThresholdStage; editable: boolean;
  value?: { medium: string; high: string }; onChange: (v: { medium: string; high: string }) => void;
  preview?: { medium: AtThreshold; high: AtThreshold };
}) {
  const shown = preview ?? s.validation;
  return (
    <Panel title={STAGE_LABEL[stage]} description={`Model ${s.model_version} · ${s.source === "configured" ? "configured cut-offs" : "model default cut-offs"}`}>
      {editable && value && (
        <div className="filters" style={{ marginBottom: 14 }}>
          <label className="field">Medium cut-off (%)
            <input type="number" min={0.1} max={99.9} step={0.1} value={value.medium} onChange={(e) => onChange({ ...value, medium: e.target.value })} />
          </label>
          <label className="field">High cut-off (%)
            <input type="number" min={0.1} max={99.9} step={0.1} value={value.high} onChange={(e) => onChange({ ...value, high: e.target.value })} />
          </label>
          <span className="subtle">Defaults: {pct(s.model_defaults.medium, 1)} / {pct(s.model_defaults.high, 1)}</span>
        </div>
      )}
      <div className="subtle" style={{ marginBottom: 6 }}>{preview ? "Preview of proposed cut-offs" : "Current cut-offs"} on {s.validation.test_rows} held-out test students</div>
      <div className="table-wrap"><table className="data">
        <thead><tr><th>Band</th><th className="r">Cut-off</th><th className="r">Flagged</th><th className="r">Precision</th><th className="r">Recall</th></tr></thead>
        <tbody>
          {([["Medium or above", shown.medium], ["High", shown.high]] as const).map(([label, a]) => (
            <tr key={label}><td>{label}</td><td className="r">{pct(a.threshold, 1)}</td><td className="r">{pct(a.flagged_share)}</td>
              <td className="r">{dec(a.precision, 3)}</td><td className="r">{dec(a.recall, 3)}</td></tr>
          ))}
        </tbody>
      </table></div>
      <p className="subtle" style={{ marginBottom: 0 }}>Precision: share of flagged students who dropped out. Recall: share of dropouts who were flagged.</p>
    </Panel>
  );
}

const ROLES: Role[] = ["admin", "counsellor", "faculty", "viewer"];

function Users() {
  const { user: me } = useAuth();
  const q = useUsers(true);
  const qc = useQueryClient();
  const roles = useRolesInfo();
  const [form, setForm] = useState({ email: "", full_name: "", role: "counsellor" as Role, password: "" });
  const create = useMutation({
    mutationFn: () => api.post("/api/users", form),
    onSuccess: () => { setForm({ email: "", full_name: "", role: "counsellor", password: "" }); qc.invalidateQueries({ queryKey: ["users"] }); },
  });
  const update = useMutation({
    mutationFn: ({ id, patch }: { id: string; patch: Partial<Pick<User, "role" | "is_active">> }) => api.patch(`/api/users/${id}`, patch),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["users"] }),
  });
  const reset = useMutation({
    mutationFn: ({ id, password }: { id: string; password: string }) => api.post(`/api/users/${id}/reset-password`, { new_password: password }),
  });
  const submit = (e: FormEvent) => { e.preventDefault(); create.mutate(); };

  return (
    <div className="stack" style={{ gap: 16 }}>
      <Panel title="Users" flush>
        {(update.error || reset.error) ? <div className="panel-body"><FieldErrors error={update.error ?? reset.error} /></div> : null}
        {reset.isSuccess && <div className="panel-body"><div className="alert success">Password reset. The user's existing sessions were signed out.</div></div>}
        <QueryState q={q}>
          {(users) => (
            <div className="table-wrap"><table className="data">
              <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Last sign-in</th><th /></tr></thead>
              <tbody>{users.map((u) => {
                const self = u.id === me?.id;
                return (
                  <tr key={u.id}>
                    <td>{u.full_name}{self && <span className="tag" style={{ marginLeft: 6 }}>You</span>}</td>
                    <td>{u.email}</td>
                    <td>
                      <select value={u.role} disabled={self || update.isPending} aria-label={`Role for ${u.email}`}
                        onChange={(e) => update.mutate({ id: u.id, patch: { role: e.target.value as Role } })}>
                        {ROLES.map((r) => <option key={r} value={r}>{r}</option>)}
                      </select>
                    </td>
                    <td>{u.is_active ? "Active" : <span className="subtle">Disabled</span>}</td>
                    <td>{dateTime(u.last_login_at)}</td>
                    <td className="r">
                      {!self && (
                        <div className="row" style={{ justifyContent: "flex-end" }}>
                          <button className="btn small" onClick={() => update.mutate({ id: u.id, patch: { is_active: !u.is_active } })}>{u.is_active ? "Disable" : "Enable"}</button>
                          <button className="btn small" onClick={() => {
                            const pw = prompt(`New password for ${u.email} (min. 10 characters, three character types):`);
                            if (pw) reset.mutate({ id: u.id, password: pw });
                          }}>Reset password</button>
                        </div>
                      )}
                    </td>
                  </tr>
                );
              })}</tbody>
            </table></div>
          )}
        </QueryState>
      </Panel>
      <div className="grid cols-2">
        <Panel title="Add user" description="Share the initial password through a separate channel and ask the user to change it.">
          <form className="stack" onSubmit={submit}>
            <label className="field">Full name<input required minLength={2} value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} /></label>
            <label className="field">Email<input type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></label>
            <label className="field">Role
              <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as Role })}>{ROLES.map((r) => <option key={r} value={r}>{r}</option>)}</select>
            </label>
            <label className="field">Initial password<input type="password" autoComplete="new-password" required minLength={10} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></label>
            <FieldErrors error={create.error} />
            {create.isSuccess && <div className="alert success">User created.</div>}
            <div><button className="btn primary" disabled={create.isPending}>Create user</button></div>
          </form>
        </Panel>
        <Panel title="Roles">
          {roles.length ? (
            <dl className="props">{roles.map((r) => <Fragment key={r.role}><dt>{r.role}</dt><dd>{r.description}</dd></Fragment>)}</dl>
          ) : <Empty title="Role descriptions unavailable" />}
        </Panel>
      </div>
    </div>
  );
}

function useRolesInfo() {
  const q = useQuery({ queryKey: ["roles"], queryFn: () => api.get<{ role: string; description: string; permissions: string[] }[]>("/api/roles"), staleTime: Infinity });
  return q.data ?? [];
}

function Audit() {
  const [page, setPage] = useState(1);
  const [action, setAction] = useState("");
  const [actor, setActor] = useState("");
  const q = useAudit({ page, page_size: 50, action: action || undefined, actor: actor || undefined }, true);
  return (
    <Panel title="Audit log" description="Sign-ins, record access, assessments, exports and configuration changes" flush>
      <div className="panel-body" style={{ borderBottom: "1px solid var(--border)" }}>
        <div className="filters">
          <label className="field">Action prefix
            <select value={action} onChange={(e) => { setAction(e.target.value); setPage(1); }}>
              <option value="">All</option>
              {["auth", "student", "prediction", "follow_up", "report", "model", "settings", "user"].map((a) => <option key={a} value={a}>{a}</option>)}
            </select>
          </label>
          <label className="field">Actor email<input type="search" value={actor} onChange={(e) => { setActor(e.target.value); setPage(1); }} placeholder="exact email" /></label>
        </div>
      </div>
      <QueryState q={q}>
        {(data) => data.items.length === 0 ? <div className="panel-body"><Empty title="No matching entries" /></div> : (
          <>
            <div className="table-wrap"><table className="data">
              <thead><tr><th>Time</th><th>Actor</th><th>Action</th><th>Resource</th><th>Outcome</th><th>Details</th></tr></thead>
              <tbody>{data.items.map((e) => (
                <tr key={e.id}>
                  <td className="num">{dateTime(e.at)}</td><td>{e.actor}</td><td><code>{e.action}</code></td>
                  <td className="subtle">{e.resource}{e.resource_id ? ` ${e.resource_id}` : ""}</td>
                  <td>{e.outcome === "success" ? e.outcome : <strong style={{ color: "var(--danger)" }}>{e.outcome}</strong>}</td>
                  <td className="subtle" style={{ maxWidth: 360, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={JSON.stringify(e.details)}>
                    {Object.keys(e.details).length ? JSON.stringify(e.details) : ""}
                  </td>
                </tr>))}
              </tbody>
            </table></div>
            <Pager page={page} pageSize={50} total={data.total} onPage={setPage} />
          </>
        )}
      </QueryState>
    </Panel>
  );
}
