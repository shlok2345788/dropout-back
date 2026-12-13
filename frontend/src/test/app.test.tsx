import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import App from "../App";
import type { User } from "../api/types";
import { tokenStore } from "../api/client";
import { AuthProvider } from "../auth";

const viewer: User = {
  id: "u1", email: "viewer@demo.example.edu", full_name: "Viewer", role: "viewer", is_active: true,
  permissions: ["analytics:read", "reports:export", "models:read"], created_at: "2026-01-01T00:00:00Z", last_login_at: null,
};

function mockApi(routes: Record<string, unknown>) {
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
    const path = new URL(String(input), "http://x").pathname;
    if (path in routes) return new Response(JSON.stringify(routes[path]), { status: 200, headers: { "Content-Type": "application/json" } });
    return new Response(JSON.stringify({ detail: "Not found" }), { status: 404, headers: { "Content-Type": "application/json" } });
  }));
}

function renderAt(path: string) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[path]}>
        <AuthProvider><App /></AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

afterEach(() => vi.unstubAllGlobals());

describe("routing and access", () => {
  it("redirects to the sign-in page without a session", async () => {
    mockApi({});
    renderAt("/students");
    expect(await screen.findByRole("button", { name: /sign in/i })).toBeInTheDocument();
  });

  it("hides individual student pages from a leadership (viewer) account", async () => {
    tokenStore.set("test-token");
    mockApi({
      "/api/auth/me": viewer,
      "/api/analytics/overview": {
        total_students: 0, assessed: 0, unassessed: 0, by_band: { Low: 0, Medium: 0, High: 0 }, at_risk: 0,
        open_follow_ups: 0, overdue_follow_ups: 0, last_batch_run: null, data_source: { demo: true, description: "Synthetic demo" },
      },
    });
    renderAt("/students");
    expect(await screen.findByText("Not available for your role")).toBeInTheDocument();
    // The nav only lists what the role can open.
    await waitFor(() => expect(screen.queryByRole("link", { name: "Student Directory" })).not.toBeInTheDocument());
    expect(screen.getByRole("link", { name: "Department Analytics" })).toBeInTheDocument();
  });
});
