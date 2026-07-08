import axiosInstance from './axiosInstance'

export const branchApi = {
  listBranches: async () => {
    const { data } = await axiosInstance.get('/branches/')
    return data
  },

  getBranch: async (branchId) => {
    const { data } = await axiosInstance.get(`/branches/${branchId}/`)
    return data
  },

  createBranch: async (payload) => {
    const { data } = await axiosInstance.post('/branches/', payload)
    return data
  },

  updateBranch: async (branchId, payload) => {
    const { data } = await axiosInstance.put(`/branches/${branchId}/`, payload)
    return data
  },

  deactivateBranch: async (branchId) => {
    const { data } = await axiosInstance.delete(`/branches/${branchId}/`)
    return data
  },

  getFootfall: async (branchId, params = {}) => {
    const { data } = await axiosInstance.get(`/branches/${branchId}/footfall/`, { params })
    return data
  },

  getTransactions: async (branchId, params = {}) => {
    const { data } = await axiosInstance.get(`/branches/${branchId}/transactions/`, { params })
    return data
  },

  getStaff: async (branchId) => {
    const { data } = await axiosInstance.get(`/branches/${branchId}/staff/`)
    return data
  },
}
