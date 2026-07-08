import useAuthStore from '../store/authStore'

export default function useAuth() {
  const { user, isAuthenticated, isLoading, login, logout, hasRole } = useAuthStore()

  return {
    user,
    isAuthenticated,
    isLoading,
    login,
    logout,
    hasRole,
    isAdmin: user?.role === 'ADMIN',
    isExecutive: user?.role === 'EXECUTIVE',
    isRegionalSupervisor: user?.role === 'REGIONAL_SUPERVISOR',
    isBranchManager: user?.role === 'BRANCH_MANAGER',
    isAnalyst: user?.role === 'ANALYST',
    canAccess: (requiredRoles) => {
      if (!user) return false
      return requiredRoles.includes(user.role)
    },
  }
}
