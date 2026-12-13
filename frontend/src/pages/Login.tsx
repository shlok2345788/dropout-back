import { useState, type FormEvent } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { ApiError } from "../api/client";
import { useAuth } from "../auth";

export default function Login() {
  const { user, login } = useAuth();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to={safeReturnPath((location.state as { from?: unknown } | null)?.from)} replace />;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email.trim(), password);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Sign-in failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login-wrap">
      <div className="login-side">
        <div>
          <div className="brand-sub">Student Retention Analytics</div>
          <h1 style={{ marginTop: 12 }}>Identify students who may need support, early enough to help.</h1>
          <p style={{ marginTop: 16 }}>
            Risk estimates are produced from historical enrolment and academic patterns. They prioritise
            outreach by advisors and counsellors and are never used to make academic decisions about a student.
          </p>
        </div>
        <p className="subtle" style={{ color: "#7d89a3" }}>Access is restricted to authorised staff. Activity is logged.</p>
      </div>
      <div className="login-form">
        <form onSubmit={submit} noValidate>
          <div>
            <h1>Sign in</h1>
            <p className="muted" style={{ margin: "4px 0 0" }}>Use the account issued by your administrator.</p>
          </div>
          {error && <div className="alert error" role="alert">{error}</div>}
          <label className="field">Email
            <input type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required />
          </label>
          <label className="field">Password
            <input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
          </label>
          <button className="btn primary" type="submit" disabled={busy || !email || !password} style={{ justifyContent: "center", padding: "8px 12px" }}>
            {busy ? "Signing in…" : "Sign in"}
          </button>
        </form>
      </div>
    </div>
  );
}

/** Only same-app paths: "/x" but never "//host", "/\\host" or anything with control characters. */
export function safeReturnPath(from: unknown): string {
  if (typeof from !== "string" || !from.startsWith("/") || from.startsWith("//") || /[\\\s]/.test(from) || from.startsWith("/login")) return "/";
  return from;
}
