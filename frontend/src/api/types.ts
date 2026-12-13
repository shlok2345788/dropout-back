export type Role = "admin" | "counsellor" | "faculty" | "viewer";
export type RiskBand = "Low" | "Medium" | "High";
export type Stage = "enrolment" | "semester_1";

export interface User {
  id: string; email: string; full_name: string; role: Role; is_active: boolean;
  permissions: string[]; created_at: string; last_login_at: string | null;
}

export interface Page<T> { items: T[]; total: number; page: number; page_size: number }

export interface LatestRisk {
  probability: number; risk_band: RiskBand; stage: Stage; model_version: string; assessed_at: string;
}

export interface StudentSummary {
  id: string; student_number: string; first_name: string; last_name: string;
  department_code: string; department_name: string | null; intake_year: number; current_semester: number;
  status: "active" | "withdrawn" | "graduated"; latest_risk: LatestRisk | null; open_follow_ups: number;
  attendance_rate: number | null;
}

export interface Enrolment {
  admission_grade: number; previous_qualification_grade: number; age_at_enrollment: number;
  application_order: number; application_mode: number; previous_qualification: number;
  mother_qualification: number; father_qualification: number; daytime_attendance: boolean;
  displaced: boolean; scholarship_holder: boolean;
}

export interface StudentDetail extends StudentSummary {
  enrolment: Enrolment;
  financial: { tuition_fees_up_to_date: boolean | null; debtor: boolean | null };
  created_at: string; updated_at: string;
}

export interface AcademicRecord {
  id: string; semester: number; academic_year: string; units_credited: number; units_enrolled: number;
  units_evaluations: number; units_approved: number; grade_avg: number; units_without_evaluations: number;
  approval_rate: number | null;
}

export interface Attendance {
  student_id: string; overall_rate: number | null; source: string | null;
  weeks: { semester: number; week: number; sessions_scheduled: number; sessions_attended: number; rate: number }[];
}

export interface Factor {
  feature: string; label: string; value: unknown; display: string | null; contribution: number;
  direction: "increases_risk" | "reduces_risk";
}

export interface Prediction {
  id: string; student_id: string; probability: number; risk_band: RiskBand; stage: Stage;
  model_version: string; model_type: string | null; thresholds: { medium: number; high: number };
  factors: Factor[]; explanation_units: string | null; suggested_follow_up: string[];
  run_id: string | null; created_at: string; created_by: string; disclaimer: string;
}

export type FollowUpType = "advising_meeting" | "tutoring_referral" | "financial_support" |
  "wellbeing_referral" | "check_in_call" | "email" | "other";
export type FollowUpStatus = "open" | "in_progress" | "completed" | "cancelled";

export interface FollowUp {
  id: string; student_id: string; student_number: string | null; student_name: string | null;
  type: FollowUpType; status: FollowUpStatus; notes: string; outcome: string | null;
  due_date: string | null; assigned_to: string | null; prediction_id: string | null;
  created_by: string; created_at: string; updated_at: string;
}

export interface Overview {
  total_students: number; assessed: number; unassessed: number; by_band: Record<RiskBand, number>;
  at_risk: number; open_follow_ups: number; overdue_follow_ups: number;
  last_batch_run: { run_id: string; created_at: string; scored: number; model_versions: Record<string, string> } | null;
  data_source: { demo: boolean; description: string | null };
}

export interface TrendPoint { run_id: string; created_at: string; scored: number; Low: number; Medium: number; High: number }

export interface DepartmentRow {
  department_code: string; department_name: string; students: number; High: number; Medium: number; Low: number;
  unassessed: number; high_share: number; mean_probability: number | null; mean_attendance: number | null;
  historical_dropout_rate: number | null; historical_students: number; open_follow_ups: number;
}

export interface SemesterRow {
  semester: number; students: number; Low: number; Medium: number; High: number; Unassessed: number; high_share: number;
}

export interface AttendanceAnalytics {
  by_bucket: { bucket: string; students: number; high_share: number | null; mean_probability: number | null }[];
  weekly: { semester: number; week: number; rate: number | null }[];
  students_with_data: number; below_75_percent: number; source: string | null; note: string;
}

export interface PassBucket { bucket: string; students: number; mean_grade: number | null; rate: number }
export interface AcademicAnalytics {
  historical_dropout_by_sem1_pass_rate: PassBucket[];
  current_high_risk_by_sem1_pass_rate: PassBucket[];
  by_department: { department_code: string; department_name: string; students: number; mean_grade: number | null; pass_rate: number | null }[];
}

export interface Alerts {
  items: { severity: "high" | "medium" | "low"; code: string; count: number; message: string }[];
  high_risk_without_follow_up: { student_id: string; student_number: string; student_name: string; probability: number }[];
}

export interface RecentAssessment {
  prediction_id: string; student_id: string; student_number: string; student_name: string;
  department_name: string | null; risk_band: RiskBand; probability: number; stage: Stage;
  created_at: string; created_by: string;
}

export interface Department { code: string; name: string }

export interface AtThreshold {
  threshold: number; accuracy: number; precision: number; recall: number; f1: number; flagged_share: number;
  confusion_matrix: { tn: number; fp: number; fn: number; tp: number };
}

export interface FullReport {
  roc_auc: number; pr_auc: number; brier: number; base_rate: number; at_threshold: AtThreshold;
  classification_report: Record<string, Record<string, number> | number>;
}

export interface CvStat { mean: number; std: number }

export interface ModelMetadata {
  version: string; stage: Stage; model_type: string; created_at: string; training_seconds: number;
  dataset: { name: string; doi: string; license: string; sha256: string; rows_total: number; rows_labelled: number;
    rows_enrolled_unlabelled: number; train_rows: number; test_rows: number; dropout_rate: number };
  features: string[];
  protocol: Record<string, string | number>;
  cv: Record<string, Record<string, CvStat>>;
  thresholds: { medium: number; high: number };
  test: { medium: FullReport; high: FullReport; "at_0.5": AtThreshold;
    curves: { roc: { x: number; y: number }[]; pr: { x: number; y: number }[];
      calibration: { predicted: number; observed: number }[] } };
  fairness: Record<"gender" | "age_band" | "scholarship", { group: string; n: number; dropout_rate: number;
    recall: number; precision: number; false_positive_rate: number; roc_auc: number | null }[]> & { threshold: number };
  feature_importance: { feature: string; label: string; mean_abs_shap: number }[];
  explanation_units: string;
  ablation_financial: { removed: string[]; cv_pr_auc_without: number; cv_roc_auc_without: number;
    cv_pr_auc_with: number; cv_roc_auc_with: number } | null;
  enrolled_population: { n: number; share_medium_or_above: number; share_high: number };
  environment: Record<string, string>;
}

export interface ModelListItem {
  version: string; stage: Stage; model_type: string; created_at: string; is_active: boolean;
  test_roc_auc: number; test_pr_auc: number; thresholds: { medium: number; high: number };
}

export interface ThresholdStage {
  medium: number; high: number; source: "configured" | "model_default"; model_version: string;
  model_defaults: { medium: number; high: number };
  validation: { model_version: string; test_rows: number; medium: AtThreshold; high: AtThreshold };
}

export interface AuditEntry {
  id: string; at: string; actor: string; action: string; resource: string | null; resource_id: string | null;
  outcome: string; details: Record<string, unknown>; ip: string | null;
}

export interface BatchRun {
  run_id: string; scored: number; skipped: number; by_band: Partial<Record<RiskBand, number>>;
  by_stage: Record<string, number>; created_at: string;
}
