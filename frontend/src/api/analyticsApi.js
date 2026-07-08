import axiosInstance from './axiosInstance'

export const analyticsApi = {
  downloadTemplate: () => {
    window.open('/api/analytics/sample-template', '_blank')
  },

  uploadCsv: async (branchId, file, save = false) => {
    const form = new FormData()
    form.append('file', file)
    const { data } = await axiosInstance.post(
      `/analytics/${branchId}/upload-csv?save=${save}`,
      form,
      { headers: { 'Content-Type': 'multipart/form-data' } },
    )
    return data
  },

  confirmCsv: async (branchId, file) => {
    const form = new FormData()
    form.append('file', file)
    const { data } = await axiosInstance.post(`/analytics/${branchId}/confirm-csv`, form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    return data
  },

  getKpis: async (branchId, params = {}) => {
    const { data } = await axiosInstance.get(`/analytics/${branchId}/kpis`, { params })
    return data
  },

  getChartData: async (branchId, params = {}) => {
    const { data } = await axiosInstance.get(`/analytics/${branchId}/chart-data`, { params })
    return data
  },

  getRecords: async (branchId, params = {}) => {
    const { data } = await axiosInstance.get(`/analytics/${branchId}/records`, { params })
    return data
  },

  // Region-level
  getRegions: async () => {
    const { data } = await axiosInstance.get('/analytics/regions')
    return data
  },

  getRegionKpis: async (region, params = {}) => {
    const { data } = await axiosInstance.get(`/analytics/region/${encodeURIComponent(region)}/kpis`, { params })
    return data
  },

  getRegionChartData: async (region, params = {}) => {
    const { data } = await axiosInstance.get(`/analytics/region/${encodeURIComponent(region)}/chart-data`, { params })
    return data
  },

  // Company-level
  getCompanyKpis: async (params = {}) => {
    const { data } = await axiosInstance.get('/analytics/company/kpis', { params })
    return data
  },

  getCompanyChartData: async (params = {}) => {
    const { data } = await axiosInstance.get('/analytics/company/chart-data', { params })
    return data
  },

  getCompanyRankings: async (params = {}) => {
    const { data } = await axiosInstance.get('/analytics/company/rankings', { params })
    return data
  },

  seedSample: async () => {
    const { data } = await axiosInstance.post('/analytics/seed-sample')
    return data
  },
}
