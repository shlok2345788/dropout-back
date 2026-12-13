import type { ReactNode } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { useAuth } from "./auth";
import { Layout } from "./components/Layout";
import { Empty, Loading } from "./components/ui";
import AddStudent from "./pages/AddStudent";
import { AcademicAnalytics, AttendanceAnalytics, DepartmentAnalytics } from "./pages/Analytics";
import Dashboard from "./pages/Dashboard";
import Login from "./pages/Login";
import ModelPerformance from "./pages/ModelPerformance";
import PredictionPage from "./pages/Prediction";
import Reports from "./pages/Reports";
import RiskAnalysis from "./pages/RiskAnalysis";
import Settings from "./pages/Settings";
import Students from "./pages/Students";

function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <div style={{ padding: 40 }}><Loading /></div>;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  return <>{children}</>;
}

/** Hides a page the role cannot use. The API enforces the same rule; this only avoids a page of 403s. */
function Guard({ perms, children }: { perms: string[]; children: ReactNode }) {
  const { can } = useAuth();
  if (!can(...perms)) {
    return <div className="page"><Empty title="Not available for your role">Ask an administrator if you need access.</Empty></div>;
  }
  return <>{children}</>;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<RequireAuth><Layout /></RequireAuth>}>
        <Route index element={<Guard perms={["analytics:read"]}><Dashboard /></Guard>} />
        <Route path="students" element={<Guard perms={["students:read"]}><Students /></Guard>} />
        <Route path="students/new" element={<Guard perms={["students:write"]}><AddStudent /></Guard>} />
        <Route path="prediction" element={<Guard perms={["students:read", "predictions:read"]}><PredictionPage /></Guard>} />
        <Route path="prediction/:id" element={<Guard perms={["students:read", "predictions:read"]}><PredictionPage /></Guard>} />
        <Route path="risk" element={<Guard perms={["analytics:read"]}><RiskAnalysis /></Guard>} />
        <Route path="academic" element={<Guard perms={["analytics:read"]}><AcademicAnalytics /></Guard>} />
        <Route path="departments" element={<Guard perms={["analytics:read"]}><DepartmentAnalytics /></Guard>} />
        <Route path="attendance" element={<Guard perms={["analytics:read"]}><AttendanceAnalytics /></Guard>} />
        <Route path="reports" element={<Guard perms={["reports:export"]}><Reports /></Guard>} />
        <Route path="model" element={<Guard perms={["models:read"]}><ModelPerformance /></Guard>} />
        <Route path="settings" element={<Settings />} />
        <Route path="*" element={<div className="page"><Empty title="Page not found" /></div>} />
      </Route>
    </Routes>
  );
}
