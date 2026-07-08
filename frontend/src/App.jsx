import { Routes, Route, Navigate } from 'react-router-dom'
import ProtectedRoute from './components/layout/ProtectedRoute'
import LoginPage from './pages/LoginPage'
import DashboardPage from './pages/DashboardPage'
import ForecastPage from './pages/ForecastPage'
import BranchesPage from './pages/BranchesPage'
import AdminPage from './pages/AdminPage'
import AuditLogPage from './pages/AuditLogPage'
import BranchAnalyticsPage from './pages/BranchAnalyticsPage'
import RegionalDashboardPage from './pages/RegionalDashboardPage'
import ExecutiveDashboardPage from './pages/ExecutiveDashboardPage'

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />

      <Route element={<ProtectedRoute />}>
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/forecasts" element={<ForecastPage />} />
        <Route path="/analytics" element={<BranchAnalyticsPage />} />

        <Route
          path="/regional"
          element={<ProtectedRoute allowedRoles={['ADMIN', 'EXECUTIVE', 'REGIONAL_SUPERVISOR']} />}
        >
          <Route index element={<RegionalDashboardPage />} />
        </Route>

        <Route
          path="/executive"
          element={<ProtectedRoute allowedRoles={['ADMIN', 'EXECUTIVE']} />}
        >
          <Route index element={<ExecutiveDashboardPage />} />
        </Route>

        <Route
          path="/branches"
          element={<ProtectedRoute allowedRoles={['ADMIN', 'EXECUTIVE', 'REGIONAL_SUPERVISOR']} />}
        >
          <Route index element={<BranchesPage />} />
        </Route>

        <Route
          path="/admin"
          element={<ProtectedRoute allowedRoles={['ADMIN']} />}
        >
          <Route index element={<AdminPage />} />
        </Route>

        <Route
          path="/audit"
          element={<ProtectedRoute allowedRoles={['ADMIN']} />}
        >
          <Route index element={<AuditLogPage />} />
        </Route>
      </Route>

      <Route path="/" element={<Navigate to="/dashboard" replace />} />
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  )
}
