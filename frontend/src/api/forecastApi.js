import axiosInstance from './axiosInstance'

export const forecastApi = {
  getFootfallForecast: async (branchId, params = {}) => {
    const { data } = await axiosInstance.get(`/forecasts/${branchId}/footfall`, { params })
    return data
  },

  generateForecast: async (branchId, payload) => {
    const { data } = await axiosInstance.post(`/forecasts/${branchId}/generate`, payload)
    return data
  },

  getAccuracy: async (branchId) => {
    const params = branchId ? { branch_id: branchId } : {}
    const { data } = await axiosInstance.get('/forecasts/accuracy', { params })
    return data
  },

  getComparison: async (branchId, daysAhead = 7) => {
    const { data } = await axiosInstance.get('/forecasts/comparison', {
      params: { branch_id: branchId, days_ahead: daysAhead },
    })
    return data
  },

  getChartData: async (branchId, params = {}) => {
    const { data } = await axiosInstance.get(`/forecasts/${branchId}/chart-data`, { params })
    return data
  },

  getStaffing: async (branchId, params = {}) => {
    const { data } = await axiosInstance.get(`/forecasts/${branchId}/staffing`, { params })
    return data
  },

  downloadTokenTemplate: () => {
    window.open('/api/forecasts/token-csv-template', '_blank')
  },

  uploadTokenCsv: async (branchId, file) => {
    const form = new FormData()
    form.append('file', file)
    const { data } = await axiosInstance.post(`/forecasts/${branchId}/upload-token-csv`, form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    return data
  },

  confirmTokenData: async (branchId, payload) => {
    const { data } = await axiosInstance.post(`/forecasts/${branchId}/confirm-token-data`, payload)
    return data
  },

  getMLComparison: async (branchId) => {
    const { data } = await axiosInstance.get(`/forecasts/${branchId}/ml-comparison`)
    return data
  },

  triggerMLRetrain: async (branchId) => {
    const { data } = await axiosInstance.post(`/forecasts/${branchId}/ml-retrain`)
    return data
  },
}
