import axiosInstance from './axiosInstance'

export const dashboardApi = {
  getOverview: async (branchId) => {
    const params = branchId ? { branch_id: branchId } : {}
    const { data } = await axiosInstance.get('/dashboard/overview', { params })
    return data
  },

  getRealtimeFootfall: async (branchId) => {
    const params = branchId ? { branch_id: branchId } : {}
    const { data } = await axiosInstance.get('/dashboard/footfall/realtime', { params })
    return data
  },

  getHistoricalFootfall: async (params = {}) => {
    const { data } = await axiosInstance.get('/dashboard/footfall/historical', { params })
    return data
  },

  getTransactionSummary: async (branchId) => {
    const params = branchId ? { branch_id: branchId } : {}
    const { data } = await axiosInstance.get('/dashboard/transactions/summary', { params })
    return data
  },

  getStaffUtilization: async () => {
    const { data } = await axiosInstance.get('/dashboard/staff/utilization')
    return data
  },

  getBenchmarks: async () => {
    const { data } = await axiosInstance.get('/dashboard/benchmarks')
    return data
  },

  getAlerts: async () => {
    const { data } = await axiosInstance.get('/dashboard/alerts')
    return data
  },
}
