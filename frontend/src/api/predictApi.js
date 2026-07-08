import axiosInstance from './axiosInstance'

export const predictApi = {
  /**
   * POST /api/predict/footfall
   * @param {object} payload { branch, date, is_holiday, view }
   */
  predictFootfall: async (payload) => {
    const { data } = await axiosInstance.post('/predict/footfall', payload)
    return data
  },
}
