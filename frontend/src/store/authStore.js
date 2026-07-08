import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import { authApi } from '../api/authApi'
import toast from 'react-hot-toast'

const useAuthStore = create(
  persist(
    (set, get) => ({
      user: null,
      accessToken: null,
      refreshToken: null,
      isAuthenticated: false,
      isLoading: false,

      login: async (email, password) => {
        set({ isLoading: true })
        try {
          const tokens = await authApi.login(email, password)
          localStorage.setItem('access_token', tokens.access_token)
          localStorage.setItem('refresh_token', tokens.refresh_token)

          const user = await authApi.getMe()
          set({
            user,
            accessToken: tokens.access_token,
            refreshToken: tokens.refresh_token,
            isAuthenticated: true,
            isLoading: false,
          })
          toast.success(`Welcome back, ${user.full_name}!`)
          return { success: true }
        } catch (error) {
          set({ isLoading: false })
          const msg = error.response?.data?.detail || 'Login failed'
          toast.error(msg)
          return { success: false, error: msg }
        }
      },

      logout: async () => {
        try {
          await authApi.logout()
        } catch {
          // ignore errors on logout
        }
        localStorage.removeItem('access_token')
        localStorage.removeItem('refresh_token')
        set({ user: null, accessToken: null, refreshToken: null, isAuthenticated: false })
        toast.success('Logged out successfully.')
      },

      refreshTokenAction: async () => {
        const rt = get().refreshToken || localStorage.getItem('refresh_token')
        if (!rt) {
          set({ isAuthenticated: false })
          return false
        }
        try {
          const tokens = await authApi.refresh(rt)
          localStorage.setItem('access_token', tokens.access_token)
          localStorage.setItem('refresh_token', tokens.refresh_token)
          set({ accessToken: tokens.access_token, refreshToken: tokens.refresh_token })
          return true
        } catch {
          set({ user: null, accessToken: null, refreshToken: null, isAuthenticated: false })
          return false
        }
      },

      loadUser: async () => {
        const token = localStorage.getItem('access_token')
        if (!token) return
        try {
          const user = await authApi.getMe()
          set({ user, isAuthenticated: true, accessToken: token })
        } catch {
          localStorage.removeItem('access_token')
          localStorage.removeItem('refresh_token')
          set({ user: null, isAuthenticated: false })
        }
      },

      hasRole: (...roles) => {
        const { user } = get()
        return user ? roles.includes(user.role) : false
      },
    }),
    {
      name: 'habib-auth',
      partialize: (state) => ({
        user: state.user,
        accessToken: state.accessToken,
        refreshToken: state.refreshToken,
        isAuthenticated: state.isAuthenticated,
      }),
    },
  ),
)

export default useAuthStore
