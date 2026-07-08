import { Navigate, Outlet, useLocation } from 'react-router-dom'
import PropTypes from 'prop-types'
import useAuth from '../../hooks/useAuth'
import Sidebar from './Sidebar'
import Topbar from './Topbar'
import ChatPanel from '../chat/ChatPanel'

export default function ProtectedRoute({ allowedRoles }) {
  const { isAuthenticated, user } = useAuth()
  const location = useLocation()

  if (!isAuthenticated || !user) {
    return <Navigate to="/login" state={{ from: location }} replace />
  }

  if (allowedRoles && allowedRoles.length > 0 && !allowedRoles.includes(user.role)) {
    return (
      <div className="flex h-screen items-center justify-center bg-vault-900">
        <div className="text-center max-w-md p-8 card">
          <div className="text-6xl font-display font-bold text-neon mb-4">403</div>
          <h2 className="text-xl font-semibold text-vault-100 mb-2">Access Denied</h2>
          <p className="text-vault-400 text-sm mb-6">
            Your role <span className="font-mono text-vault-200">({user.role})</span> does not
            have permission to view this page.
          </p>
          <a href="/dashboard" className="btn-primary inline-block">
            Return to Dashboard
          </a>
        </div>
      </div>
    )
  }

  // If no allowedRoles it's just an auth wrapper — render layout
  if (!allowedRoles) {
    return (
      <div className="flex h-screen overflow-hidden bg-vault-900">
        <Sidebar />
        <div className="flex flex-col flex-1 overflow-hidden">
          <Topbar />
          <main className="flex-1 overflow-y-auto p-6">
            <Outlet />
          </main>
        </div>
        <ChatPanel />
      </div>
    )
  }

  return <Outlet />
}

ProtectedRoute.propTypes = {
  allowedRoles: PropTypes.arrayOf(PropTypes.string),
}

ProtectedRoute.defaultProps = {
  allowedRoles: null,
}
