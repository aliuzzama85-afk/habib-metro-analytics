import { useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Users,
  Clock,
  CreditCard,
  UserCheck,
  AlertTriangle,
  Upload,
  CheckCircle2,
} from 'lucide-react'
import KPICard from '../components/ui/KPICard'
import AlertBadge from '../components/ui/AlertBadge'
import TransactionChart from '../components/charts/TransactionChart'
import StaffUtilizationChart from '../components/charts/StaffUtilizationChart'
import LoadingSpinner from '../components/ui/LoadingSpinner'
import useAuth from '../hooks/useAuth'
import useDashboardStore from '../store/dashboardStore'
import { dashboardApi } from '../api/dashboardApi'
import { forecastApi } from '../api/forecastApi'
import axiosInstance from '../api/axiosInstance'
import toast from 'react-hot-toast'

function StaffingInsights({ branchId }) {
  const { data: staffing = [], isLoading } = useQuery({
    queryKey: ['staffing', branchId],
    queryFn: () => forecastApi.getStaffing(branchId, { days_ahead: 7 }),
    enabled: !!branchId,
    staleTime: 300_000,
  })

  if (isLoading) return <LoadingSpinner className="h-32" label="Loading staffing plan…" />
  if (!staffing.length) return (
    <p className="text-sm text-neutral-400 py-4">No forecast data available — generate a forecast first.</p>
  )

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-neutral-100">
            <th className="table-header">Date</th>
            <th className="table-header text-right">Predicted Visitors</th>
            <th className="table-header text-right">Recommended Tellers</th>
            <th className="table-header text-right">Expected Wait</th>
          </tr>
        </thead>
        <tbody>
          {staffing.map((row) => (
            <tr key={row.date} className="border-b border-neutral-50 hover:bg-neutral-50">
              <td className="table-cell font-medium">{row.date}</td>
              <td className="table-cell text-right">{Math.round(row.predicted_footfall).toLocaleString()}</td>
              <td className="table-cell text-right">
                <span className="inline-flex items-center justify-center w-7 h-7 rounded-full bg-primary-100 text-primary-700 font-semibold text-xs">
                  {row.recommended_tellers}
                </span>
              </td>
              <td className="table-cell text-right text-neutral-500">
                {row.expected_wait_minutes != null ? `${row.expected_wait_minutes} min` : '—'}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function FootfallUpload({ branchId, onSuccess }) {
  const fileRef = useRef(null)
  const [uploading, setUploading] = useState(false)
  const [result, setResult] = useState(null)

  const handleUpload = async (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    setUploading(true)
    setResult(null)
    try {
      const form = new FormData()
      form.append('file', file)
      const { data } = await axiosInstance.post(`/branches/${branchId}/upload-footfall`, form, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      setResult(data)
      toast.success(`Uploaded ${data.inserted} rows. Re-forecast queued.`)
      onSuccess?.()
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Upload failed')
    } finally {
      setUploading(false)
      if (fileRef.current) fileRef.current.value = ''
    }
  }

  return (
    <div className="space-y-3">
      <p className="text-sm text-neutral-500">
        Upload a CSV with columns: <code className="bg-neutral-100 px-1 rounded text-xs">timestamp</code>,{' '}
        <code className="bg-neutral-100 px-1 rounded text-xs">visitor_count</code>,{' '}
        <code className="bg-neutral-100 px-1 rounded text-xs">wait_time_minutes</code> (optional).
        A re-forecast will run automatically after upload.
      </p>
      <label className="flex items-center gap-2 cursor-pointer w-fit">
        <input
          ref={fileRef}
          type="file"
          accept=".csv,text/csv"
          className="hidden"
          onChange={handleUpload}
          disabled={uploading}
        />
        <span className={`btn-primary flex items-center gap-2 text-sm ${uploading ? 'opacity-60 pointer-events-none' : ''}`}>
          <Upload size={14} />
          {uploading ? 'Uploading…' : 'Choose CSV'}
        </span>
      </label>
      {result && (
        <div className="flex items-start gap-2 text-sm text-green-700 bg-green-50 rounded-lg px-3 py-2">
          <CheckCircle2 size={15} className="mt-0.5 shrink-0" />
          <span>
            {result.inserted} rows inserted, {result.skipped_duplicates} duplicates skipped.
            {result.errors.length > 0 && ` ${result.errors.length} row errors.`}
          </span>
        </div>
      )}
    </div>
  )
}

export default function DashboardPage() {
  const { user } = useAuth()
  const { selectedBranch } = useDashboardStore()
  const branchId = selectedBranch?.id || user?.branch_id || null
  const isBranchManager = user?.role === 'BRANCH_MANAGER'
  const qc = useQueryClient()

  const { data: kpis, isLoading: kpisLoading } = useQuery({
    queryKey: ['overview', branchId],
    queryFn: () => dashboardApi.getOverview(branchId),
    refetchInterval: 60_000,
  })

  const { data: txnSummary = [] } = useQuery({
    queryKey: ['txn-summary', branchId],
    queryFn: () => dashboardApi.getTransactionSummary(branchId),
    refetchInterval: 60_000,
  })

  const { data: alerts = [] } = useQuery({
    queryKey: ['alerts'],
    queryFn: dashboardApi.getAlerts,
    refetchInterval: 60_000,
  })

  const { data: staffUtil = [] } = useQuery({
    queryKey: ['staff-util'],
    queryFn: dashboardApi.getStaffUtilization,
    refetchInterval: 120_000,
  })

  const showStaff = ['ADMIN', 'EXECUTIVE', 'REGIONAL_SUPERVISOR'].includes(user?.role)

  return (
    <div className="space-y-6">
      {/* KPI Row */}
      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-5 gap-4">
        <KPICard
          title="Today's Footfall"
          value={kpis?.total_footfall_today}
          change={kpis?.footfall_change_pct}
          icon={Users}
          loading={kpisLoading}
          iconColor="bg-primary-700"
        />
        <KPICard
          title="Avg Wait Time"
          value={kpis?.avg_wait_time_minutes?.toFixed(1)}
          unit="min"
          icon={Clock}
          loading={kpisLoading}
          iconColor="bg-accent-500"
        />
        <KPICard
          title="Transactions Today"
          value={kpis?.transactions_today}
          change={kpis?.transaction_change_pct}
          icon={CreditCard}
          loading={kpisLoading}
          iconColor="bg-blue-600"
        />
        <KPICard
          title="Staff Utilization"
          value={kpis?.staff_utilization_pct?.toFixed(1)}
          unit="%"
          icon={UserCheck}
          loading={kpisLoading}
          iconColor="bg-purple-600"
        />
        <KPICard
          title="Active Alerts"
          value={kpis?.active_alerts ?? alerts.length}
          icon={AlertTriangle}
          loading={kpisLoading}
          iconColor={alerts.length > 0 ? 'bg-red-600' : 'bg-neutral-400'}
        />
      </div>

      {/* Charts row */}
      <div className="card">
        <h2 className="font-semibold text-neutral-800 mb-4">Transactions by Type</h2>
        {txnSummary.length === 0 ? (
          <div className="h-60 flex items-center justify-center text-neutral-400 text-sm">
            No transaction data today
          </div>
        ) : (
          <TransactionChart data={txnSummary} height={240} />
        )}
      </div>

      {/* Bottom row: Alerts + Staff */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        {/* Alerts panel */}
        <div className="card">
          <div className="flex items-center justify-between mb-4">
            <h2 className="font-semibold text-neutral-800">Active Alerts</h2>
            {alerts.length > 0 && (
              <span className="badge bg-red-100 text-red-700">{alerts.length} active</span>
            )}
          </div>
          {alerts.length === 0 ? (
            <div className="flex items-center justify-center h-28 text-green-600 text-sm font-medium">
              ✓ No active alerts — all branches operating normally
            </div>
          ) : (
            <div className="space-y-2 max-h-72 overflow-y-auto">
              {alerts.map((alert) => (
                <AlertBadge
                  key={alert.id}
                  severity={alert.severity}
                  message={alert.message}
                  branchName={alert.branch_name}
                  alertType={alert.alert_type}
                  timestamp={alert.timestamp}
                />
              ))}
            </div>
          )}
        </div>

        {/* Staff utilization */}
        {showStaff && (
          <div className="card">
            <h2 className="font-semibold text-neutral-800 mb-4">Staff Utilization by Branch</h2>
            {staffUtil.length === 0 ? (
              <div className="h-60 flex items-center justify-center text-neutral-400 text-sm">
                No staff data available
              </div>
            ) : (
              <StaffUtilizationChart data={staffUtil.slice(0, 10)} height={240} />
            )}
          </div>
        )}
      </div>

      {/* Branch Manager: Staffing Plan + Data Upload */}
      {isBranchManager && branchId && (
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
          <div className="card">
            <h2 className="font-semibold text-neutral-800 mb-1">7-Day Staffing Plan</h2>
            <p className="text-xs text-neutral-400 mb-4">
              Recommended tellers per day to keep wait times under 15 minutes (M/M/c model)
            </p>
            <StaffingInsights branchId={branchId} />
          </div>

          <div className="card">
            <h2 className="font-semibold text-neutral-800 mb-1">Upload Footfall Data</h2>
            <p className="text-xs text-neutral-400 mb-4">
              Submit actual daily footfall to improve future forecasts
            </p>
            <FootfallUpload
              branchId={branchId}
              onSuccess={() => qc.invalidateQueries({ queryKey: ['forecast-chart'] })}
            />
          </div>
        </div>
      )}
    </div>
  )
}
