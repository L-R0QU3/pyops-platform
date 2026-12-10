import { Navigate, Route, Routes } from "react-router-dom";
import AppLayout from "./layouts/AppLayout";
import ProtectedRoute from "./components/ProtectedRoute";
import DashboardPage from "./features/dashboard/DashboardPage";
import UsersPage from "./features/users/UsersPage";
import AssetsPage from "./features/assets/AssetsPage";
import AssetDetailPage from "./features/assets/AssetDetailPage";
import MonitorsPage from "./features/monitors/MonitorsPage";
import MonitorDetailPage from "./features/monitors/MonitorDetailPage";
import EventsPage from "./features/events/EventsPage";
import AlertsPage from "./features/alerts/AlertsPage";
import HistoryPage from "./features/history/HistoryPage";
import AutomationsPage from "./features/automations/AutomationsPage";
import AuditPage from "./features/audit/AuditPage";
import LandingPage from "./pages/LandingPage";
import DemoRequestsPage from "./features/demo-requests/DemoRequestsPage";
import ProfilePage from "./features/profile/ProfilePage";

export default function App() {
  return (
    <Routes>
      <Route path="login" element={<LandingPage />} />
      <Route element={<ProtectedRoute />}>
        <Route element={<AppLayout />}>
          <Route index element={<DashboardPage />} />
          <Route path="assets" element={<AssetsPage />} />
          <Route path="assets/:id" element={<AssetDetailPage />} />
          <Route path="monitors" element={<MonitorsPage />} />
          <Route path="monitors/:id" element={<MonitorDetailPage />} />
          <Route path="history" element={<HistoryPage />} />
          <Route path="events" element={<EventsPage />} />
          <Route path="alerts" element={<AlertsPage />} />
          <Route path="automations" element={<AutomationsPage />} />
          <Route element={<ProtectedRoute roles={["admin"]} />}>
            <Route path="audit" element={<AuditPage />} />
          </Route>
          <Route path="profile" element={<ProfilePage />} />
          <Route path="settings" element={<Navigate to="/profile" replace />} />
          <Route element={<ProtectedRoute roles={["admin"]} />}>
            <Route path="users" element={<UsersPage />} />
            <Route path="demo-requests" element={<DemoRequestsPage />} />
          </Route>
        </Route>
      </Route>
    </Routes>
  );
}
