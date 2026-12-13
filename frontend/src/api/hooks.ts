import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api } from "./client";
import type {
  AcademicAnalytics, AcademicRecord, Alerts, Attendance, AttendanceAnalytics, AuditEntry, Department, DepartmentRow,
  FollowUp, ModelListItem, ModelMetadata, Overview, Page, Prediction, RecentAssessment, SemesterRow, StudentDetail,
  StudentSummary, ThresholdStage, TrendPoint, User,
} from "./types";

export const useOverview = () => useQuery({ queryKey: ["overview"], queryFn: () => api.get<Overview>("/api/analytics/overview") });
export const useTrend = () => useQuery({ queryKey: ["trend"], queryFn: () => api.get<TrendPoint[]>("/api/analytics/risk-trend") });
export const useDepartmentsAnalytics = () => useQuery({ queryKey: ["analytics", "departments"], queryFn: () => api.get<DepartmentRow[]>("/api/analytics/departments") });
export const useSemesters = () => useQuery({ queryKey: ["analytics", "semesters"], queryFn: () => api.get<SemesterRow[]>("/api/analytics/semesters") });
export const useAttendanceAnalytics = () => useQuery({ queryKey: ["analytics", "attendance"], queryFn: () => api.get<AttendanceAnalytics>("/api/analytics/attendance") });
export const useAcademicAnalytics = () => useQuery({ queryKey: ["analytics", "academic"], queryFn: () => api.get<AcademicAnalytics>("/api/analytics/academic") });
export const useAlerts = () => useQuery({ queryKey: ["alerts"], queryFn: () => api.get<Alerts>("/api/analytics/alerts") });
export const useRecent = (enabled = true) => useQuery({ queryKey: ["recent"], queryFn: () => api.get<RecentAssessment[]>("/api/analytics/recent-assessments"), enabled });
export const useDepartments = () => useQuery({ queryKey: ["departments"], queryFn: () => api.get<Department[]>("/api/departments"), staleTime: Infinity });

export interface Reference {
  application_modes: { code: number; label: string }[];
  previous_qualifications: { code: number; label: string }[];
  parent_qualifications: { code: number; label: string }[];
  feature_labels: Record<string, string>;
}
export const useReference = () => useQuery({ queryKey: ["reference"], queryFn: () => api.get<Reference>("/api/reference"), staleTime: Infinity });

export interface StudentQuery {
  q?: string; department?: string; risk_band?: string; status?: string; semester?: number | ""; sort?: string; page: number; page_size: number;
}
export const useStudents = (params: StudentQuery, enabled = true) => useQuery({
  queryKey: ["students", params], queryFn: () => api.get<Page<StudentSummary>>("/api/students", { ...params }),
  placeholderData: keepPreviousData, enabled,
});
export const useStudent = (id?: string) => useQuery({ queryKey: ["student", id], queryFn: () => api.get<StudentDetail>(`/api/students/${id}`), enabled: Boolean(id) });
export const useAcademic = (id?: string) => useQuery({ queryKey: ["student", id, "academic"], queryFn: () => api.get<AcademicRecord[]>(`/api/students/${id}/academic-records`), enabled: Boolean(id) });
export const useStudentAttendance = (id?: string) => useQuery({ queryKey: ["student", id, "attendance"], queryFn: () => api.get<Attendance>(`/api/students/${id}/attendance`), enabled: Boolean(id) });
export const usePredictions = (id?: string) => useQuery({ queryKey: ["student", id, "predictions"], queryFn: () => api.get<Prediction[]>(`/api/students/${id}/predictions`), enabled: Boolean(id) });
export const useStudentFollowUps = (id?: string) => useQuery({ queryKey: ["student", id, "follow-ups"], queryFn: () => api.get<FollowUp[]>(`/api/students/${id}/follow-ups`), enabled: Boolean(id) });

export const useFollowUps = (params: { status?: string; mine?: boolean; page: number; page_size: number }, enabled = true) => useQuery({
  queryKey: ["follow-ups", params], queryFn: () => api.get<Page<FollowUp>>("/api/follow-ups", params), placeholderData: keepPreviousData, enabled,
});

export const useModels = () => useQuery({ queryKey: ["models"], queryFn: () => api.get<ModelListItem[]>("/api/models") });
export const useActiveModels = () => useQuery({ queryKey: ["models", "active"], queryFn: () => api.get<Record<string, ModelMetadata>>("/api/models/active") });
export const useModel = (version?: string) => useQuery({ queryKey: ["model", version], queryFn: () => api.get<ModelMetadata>(`/api/models/${version}`), enabled: Boolean(version) });
export const useThresholds = () => useQuery({ queryKey: ["thresholds"], queryFn: () => api.get<{ stages: Record<string, ThresholdStage>; updated_by: string | null; updated_at: string | null }>("/api/settings/thresholds") });
export const useUsers = (enabled: boolean) => useQuery({ queryKey: ["users"], queryFn: () => api.get<User[]>("/api/users"), enabled });
export const useAudit = (params: { page: number; page_size: number; actor?: string; action?: string }, enabled: boolean) => useQuery({
  queryKey: ["audit", params], queryFn: () => api.get<Page<AuditEntry>>("/api/audit-logs", params), enabled, placeholderData: keepPreviousData,
});
export const useJobs = (enabled: boolean) => useQuery({
  queryKey: ["jobs"], queryFn: () => api.get<{ id: string; status: string; created_by: string; created_at: string; finished_at: string | null; versions: string[]; error: string | null }[]>("/api/models/jobs"),
  enabled, refetchInterval: (q) => (q.state.data?.some((j) => j.status === "queued" || j.status === "running") ? 4000 : false),
});
