import type { RiskBand } from "./api/types";

export const BANDS: RiskBand[] = ["Low", "Medium", "High"];
export const BAND_COLOR: Record<RiskBand, string> = { Low: "#6aabf1", Medium: "#f2a600", High: "#c42b2c" };
export const ACCENT = "#2370cd";
export const GRID = "#e9ecf1";
export const AXIS = "#8a93a3";

const intFmt = new Intl.NumberFormat("en-GB");
export const int = (n: number | null | undefined) => (n == null ? "—" : intFmt.format(n));

/** Percentage. Model probabilities are never shown as certain (0% / 100%). */
export function pct(n: number | null | undefined, digits = 0): string {
  if (n == null || Number.isNaN(n)) return "—";
  return `${(n * 100).toFixed(digits)}%`;
}

export function riskPct(p: number | null | undefined): string {
  if (p == null) return "—";
  if (p >= 0.995) return "> 99%";
  if (p < 0.005) return "< 1%";
  return `${Math.round(p * 100)}%`;
}

export const dec = (n: number | null | undefined, d = 2) => (n == null ? "—" : n.toFixed(d));

export function date(s: string | null | undefined): string {
  if (!s) return "—";
  return new Date(s).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
}

export function dateTime(s: string | null | undefined): string {
  if (!s) return "—";
  return new Date(s).toLocaleString("en-GB", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

export const STAGE_LABEL: Record<string, string> = {
  enrolment: "Enrolment data only",
  semester_1: "Enrolment + semester 1 results",
};

export const MODEL_LABEL: Record<string, string> = {
  logistic_regression: "Logistic regression",
  decision_tree: "Decision tree",
  random_forest: "Random forest",
  gradient_boosting: "Gradient boosting",
  xgboost: "XGBoost",
};

export const FOLLOW_UP_TYPES: Record<string, string> = {
  advising_meeting: "Advising meeting",
  tutoring_referral: "Tutoring referral",
  financial_support: "Financial support",
  wellbeing_referral: "Wellbeing referral",
  check_in_call: "Check-in call",
  email: "Email",
  other: "Other",
};

export const FOLLOW_UP_STATUS: Record<string, string> = {
  open: "Open", in_progress: "In progress", completed: "Completed", cancelled: "Cancelled",
};

export const fullName = (s: { first_name: string; last_name: string }) => `${s.first_name} ${s.last_name}`;
