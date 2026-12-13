import type { ReactNode } from "react";
import { ApiError } from "../api/client";
import type { RiskBand } from "../api/types";
import { riskPct } from "../format";

export function Panel({ title, description, actions, children, flush, className }: {
  title?: ReactNode; description?: ReactNode; actions?: ReactNode; children: ReactNode; flush?: boolean; className?: string;
}) {
  return (
    <section className={`panel ${className ?? ""}`}>
      {(title || actions) && (
        <header className="panel-head">
          <div>
            {title && <h2>{title}</h2>}
            {description && <p>{description}</p>}
          </div>
          {actions && <div className="row">{actions}</div>}
        </header>
      )}
      <div className={`panel-body ${flush ? "flush" : ""}`}>{children}</div>
    </section>
  );
}

export function Kpi({ label, value, foot, marker }: { label: string; value: ReactNode; foot?: ReactNode; marker?: string }) {
  return (
    <div className="panel kpi">
      <div className="kpi-label">
        {marker && <span style={{ width: 8, height: 8, borderRadius: 2, background: marker, display: "inline-block" }} />}
        {label}
      </div>
      <div className="kpi-value">{value}</div>
      {foot && <div className="kpi-foot">{foot}</div>}
    </div>
  );
}

export function RiskBadge({ band, probability }: { band: RiskBand | null | undefined; probability?: number }) {
  if (!band) return <span className="badge neutral">Not assessed</span>;
  return (
    <span className={`badge ${band}`}>
      <span className="dot" aria-hidden />
      {band}
      {probability != null && <span className="num" style={{ color: "var(--text-2)" }}>· {riskPct(probability)}</span>}
    </span>
  );
}

export function Loading({ rows = 4 }: { rows?: number }) {
  return (
    <div className="stack" aria-busy="true" aria-label="Loading">
      {Array.from({ length: rows }).map((_, i) => <div key={i} className="skeleton" style={{ height: 14, width: `${90 - i * 12}%` }} />)}
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return <div className="state"><strong>{title}</strong>{children}</div>;
}

export function ErrorState({ error, retry }: { error: unknown; retry?: () => void }) {
  const msg = error instanceof ApiError
    ? (error.status === 403 ? "You do not have permission to view this." : error.message)
    : "Something went wrong.";
  return (
    <div className="alert error row between" role="alert">
      <span>{msg}</span>
      {retry && <button className="btn small" onClick={retry}>Retry</button>}
    </div>
  );
}

/** Renders loading / error / content for a react-query result. */
export function QueryState<T>({ q, children, rows }: {
  q: { isLoading: boolean; isError: boolean; error: unknown; data: T | undefined; refetch: () => unknown };
  children: (data: T) => ReactNode; rows?: number;
}) {
  if (q.isLoading) return <Loading rows={rows} />;
  if (q.isError) return <ErrorState error={q.error} retry={() => q.refetch()} />;
  if (q.data === undefined) return null;
  return <>{children(q.data)}</>;
}

export function FieldErrors({ error }: { error: unknown }) {
  if (!error) return null;
  if (error instanceof ApiError && error.fields.length) {
    return (
      <div className="alert error" role="alert">
        {error.message}
        <ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>
          {error.fields.map((f, i) => <li key={i}>{f.field ? `${f.field}: ` : ""}{f.message}</li>)}
        </ul>
      </div>
    );
  }
  return <ErrorState error={error} />;
}

export function Pager({ page, pageSize, total, onPage }: { page: number; pageSize: number; total: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  const from = total === 0 ? 0 : (page - 1) * pageSize + 1;
  return (
    <div className="pager">
      <span className="num">{from}–{Math.min(page * pageSize, total)} of {total.toLocaleString("en-GB")}</span>
      <div className="row">
        <button className="btn small" disabled={page <= 1} onClick={() => onPage(page - 1)}>Previous</button>
        <span className="num">Page {page} of {pages}</span>
        <button className="btn small" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next</button>
      </div>
    </div>
  );
}

export function Tabs<T extends string>({ value, onChange, options }: { value: T; onChange: (v: T) => void; options: { value: T; label: string }[] }) {
  return (
    <div className="tabs" role="tablist">
      {options.map((o) => (
        <button key={o.value} role="tab" aria-selected={value === o.value} onClick={() => onChange(o.value)}>{o.label}</button>
      ))}
    </div>
  );
}

/** Chart / table toggle so no value is reachable only through colour or a tooltip. */
export function ViewToggle({ value, onChange }: { value: "chart" | "table"; onChange: (v: "chart" | "table") => void }) {
  return (
    <div className="row" role="group" aria-label="View">
      <button className={`btn small ${value === "chart" ? "primary" : ""}`} onClick={() => onChange("chart")}>Chart</button>
      <button className={`btn small ${value === "table" ? "primary" : ""}`} onClick={() => onChange("table")}>Table</button>
    </div>
  );
}
