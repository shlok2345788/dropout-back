import type { ReactNode } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import type { Overview } from "../api/types";
import { useAuth } from "../auth";

interface NavItem { to: string; label: string; perms: string[] }

export const NAV: { section: string; items: NavItem[] }[] = [
  { section: "Overview", items: [
    { to: "/", label: "Dashboard", perms: ["analytics:read"] },
  ] },
  { section: "Students", items: [
    { to: "/students", label: "Student Directory", perms: ["students:read"] },
    { to: "/prediction", label: "Dropout Prediction", perms: ["students:read", "predictions:read"] },
    { to: "/risk", label: "Risk Analysis", perms: ["analytics:read"] },
  ] },
  { section: "Analytics", items: [
    { to: "/academic", label: "Academic Analytics", perms: ["analytics:read"] },
    { to: "/departments", label: "Department Analytics", perms: ["analytics:read"] },
    { to: "/attendance", label: "Attendance Analytics", perms: ["analytics:read"] },
    { to: "/reports", label: "Reports & Export", perms: ["reports:export"] },
  ] },
  { section: "System", items: [
    { to: "/model", label: "ML Model Performance", perms: ["models:read"] },
    { to: "/settings", label: "Settings", perms: [] },
  ] },
];

const ROLE_LABEL: Record<string, string> = { admin: "Administrator", counsellor: "Counsellor", faculty: "Faculty", viewer: "Leadership (read-only)" };

export function Layout() {
  const { user, logout, can } = useAuth();
  const overview = useQuery({
    queryKey: ["overview"], queryFn: () => api.get<Overview>("/api/analytics/overview"),
    enabled: can("analytics:read"), staleTime: 60_000,
  });
  const source = overview.data?.data_source;
  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-name">Student Retention Analytics</div>
          <div className="brand-sub">Dropout risk platform</div>
        </div>
        <nav className="nav" aria-label="Main">
          {NAV.map((sec) => {
            const items = sec.items.filter((i) => can(...i.perms));
            if (!items.length) return null;
            return (
              <div key={sec.section}>
                <div className="nav-section">{sec.section}</div>
                {items.map((i) => <NavLink key={i.to} to={i.to} end={i.to === "/"}>{i.label}</NavLink>)}
              </div>
            );
          })}
        </nav>
        <div className="sidebar-foot">
          <div className="who" title={user?.email}>{user?.full_name}</div>
          <div>{user && ROLE_LABEL[user.role]}</div>
          <button onClick={logout}>Sign out</button>
        </div>
      </aside>
      <div className="main">
        {source?.demo && (
          <div className="demo-banner" role="note">
            <strong>Demonstration data.</strong> {source.description}
          </div>
        )}
        <Outlet />
      </div>
    </div>
  );
}

export function PageHeader({ title, crumb, actions, children }: { title: string; crumb?: string; actions?: ReactNode; children?: ReactNode }) {
  return (
    <>
      <div className="topbar">
        <div>
          {crumb && <div className="crumb">{crumb}</div>}
          <h1>{title}</h1>
          {children && <div className="muted" style={{ fontSize: 13, marginTop: 2 }}>{children}</div>}
        </div>
        {actions && <div className="row">{actions}</div>}
      </div>
    </>
  );
}
