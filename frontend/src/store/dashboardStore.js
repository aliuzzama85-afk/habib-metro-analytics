import { create } from 'zustand'
import { dashboardApi } from '../api/dashboardApi'
import { subDays } from 'date-fns'

const useDashboardStore = create((set, get) => ({
  selectedBranch: null,
  dateRange: {
    start: subDays(new Date(), 30),
    end: new Date(),
  },
  kpis: null,
  footfallData: [],
  transactionSummary: [],
  alerts: [],
  staffUtilization: [],
  benchmarks: [],
  isLoadingKpis: false,
  isLoadingFootfall: false,
  isLoadingAlerts: false,
  error: null,

  setSelectedBranch: (branch) => set({ selectedBranch: branch }),

  setDateRange: (start, end) => set({ dateRange: { start, end } }),

  fetchKPIs: async () => {
    set({ isLoadingKpis: true, error: null })
    try {
      const { selectedBranch } = get()
      const kpis = await dashboardApi.getOverview(selectedBranch?.id)
      set({ kpis, isLoadingKpis: false })
    } catch (e) {
      set({ isLoadingKpis: false, error: e.message })
    }
  },

  fetchFootfall: async () => {
    set({ isLoadingFootfall: true })
    try {
      const { selectedBranch } = get()
      const footfallData = await dashboardApi.getRealtimeFootfall(selectedBranch?.id)
      set({ footfallData, isLoadingFootfall: false })
    } catch (e) {
      set({ isLoadingFootfall: false, error: e.message })
    }
  },

  fetchTransactionSummary: async () => {
    try {
      const { selectedBranch } = get()
      const transactionSummary = await dashboardApi.getTransactionSummary(selectedBranch?.id)
      set({ transactionSummary })
    } catch {
      // silently fail
    }
  },

  fetchAlerts: async () => {
    set({ isLoadingAlerts: true })
    try {
      const alerts = await dashboardApi.getAlerts()
      set({ alerts, isLoadingAlerts: false })
    } catch (e) {
      set({ isLoadingAlerts: false, error: e.message })
    }
  },

  fetchStaffUtilization: async () => {
    try {
      const staffUtilization = await dashboardApi.getStaffUtilization()
      set({ staffUtilization })
    } catch {
      // silently fail
    }
  },

  fetchBenchmarks: async () => {
    try {
      const benchmarks = await dashboardApi.getBenchmarks()
      set({ benchmarks })
    } catch {
      // silently fail
    }
  },

  appendLiveFootfall: (record) => {
    set((state) => ({
      footfallData: [...state.footfallData.slice(-200), record],
    }))
  },

  addLiveAlert: (alert) => {
    set((state) => ({
      alerts: [alert, ...state.alerts.slice(0, 49)],
    }))
  },
}))

export default useDashboardStore
