import axiosInstance from './axiosInstance'
import axios from 'axios'

export const authApi = {
  login: async (email, password) => {
    const form = new URLSearchParams()
    form.append('username', email)
    form.append('password', password)
    const { data } = await axios.post('/api/auth/login', form, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    })
    return data
  },

  refresh: async (refreshToken) => {
    const { data } = await axios.post('/api/auth/refresh', { refresh_token: refreshToken })
    return data
  },

  logout: async () => {
    await axiosInstance.post('/auth/logout')
  },

  getMe: async () => {
    const { data } = await axiosInstance.get('/auth/me')
    return data
  },

  enableMfa: async () => {
    const { data } = await axiosInstance.post('/auth/mfa/enable')
    return data
  },

  verifyMfa: async (token) => {
    const { data } = await axiosInstance.post('/auth/mfa/verify', { token })
    return data
  },

  disableMfa: async (token) => {
    const { data } = await axiosInstance.post('/auth/mfa/disable', { token })
    return data
  },
}
