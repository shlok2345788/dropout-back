import { render, screen } from "@testing-library/react";
import { ApiError } from "../api/client";
import { ErrorState, QueryState, RiskBadge } from "../components/ui";
import { pct, riskPct } from "../format";
import { safeReturnPath } from "../pages/Login";

describe("formatting", () => {
  it("never shows a model probability as certain", () => {
    expect(riskPct(0.9991)).toBe("> 99%");
    expect(riskPct(0.001)).toBe("< 1%");
    expect(riskPct(0.416)).toBe("42%");
    expect(riskPct(null)).toBe("—");
  });
  it("formats percentages and missing values", () => {
    expect(pct(0.2155, 1)).toBe("21.6%");
    expect(pct(undefined)).toBe("—");
  });
});

describe("safeReturnPath", () => {
  it.each([
    ["/students?risk_band=High", "/students?risk_band=High"],
    ["//evil.example", "/"],
    ["/\\evil.example", "/"],
    ["/\tevil", "/"],
    ["https://evil.example", "/"],
    ["/login", "/"],
    [undefined, "/"],
    [42, "/"],
  ])("%s -> %s", (input, expected) => expect(safeReturnPath(input)).toBe(expected));
});

describe("UI states", () => {
  it("labels a risk band with text, not colour alone", () => {
    render(<RiskBadge band="High" probability={0.73} />);
    expect(screen.getByText("High")).toBeInTheDocument();
    expect(screen.getByText(/73%/)).toBeInTheDocument();
  });
  it("shows 'Not assessed' when no band", () => {
    render(<RiskBadge band={null} />);
    expect(screen.getByText("Not assessed")).toBeInTheDocument();
  });
  it("explains a 403 without leaking details", () => {
    render(<ErrorState error={new ApiError(403, "Missing permission: students:read")} />);
    expect(screen.getByRole("alert")).toHaveTextContent("You do not have permission to view this.");
  });
  it("QueryState renders loading, error and data", () => {
    const base = { isLoading: false, isError: false, error: null, data: undefined as string | undefined, refetch: () => {} };
    const { rerender } = render(<QueryState q={{ ...base, isLoading: true }}>{(d) => <p>{d}</p>}</QueryState>);
    expect(screen.getByLabelText("Loading")).toBeInTheDocument();
    rerender(<QueryState q={{ ...base, isError: true, error: new ApiError(500, "Server error") }}>{(d) => <p>{d}</p>}</QueryState>);
    expect(screen.getByRole("alert")).toHaveTextContent("Server error");
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
    rerender(<QueryState q={{ ...base, data: "hello" }}>{(d) => <p>{d}</p>}</QueryState>);
    expect(screen.getByText("hello")).toBeInTheDocument();
  });
});
