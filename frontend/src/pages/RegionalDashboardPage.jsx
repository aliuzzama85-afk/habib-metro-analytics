import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  BarChart, Bar, LineChart, Line, XAxis, YAxis, CartesianGrid,
  Tooltip, ResponsiveContainer, Legend, Cell,
} from 'recharts'
import { TrendingUp, TrendingDown, Building2, Users, DollarSign, AlertCircle } from 'lucide-react'
import LoadingSpinner from '../components/ui/LoadingSpinner'
import useAuth from '../hooks/useAuth'
import { analyticsApi } from '../api/analyticsApi'
import { branchApi } from '../api/branchApi'

function fmtPKR(v) {
  if (v == null) return '—'
  if (v >= 1_000_000_000) return `₨${(v / 1_000_000_000).toFixed(1)}B`
  if (v >= 1_000_000) return `₨${(v / 1_000_000).toFixed(1)}M`
  if (v >= 1_000) return `₨${(v / 1_000).toFixed(0)}K`
  return `₨${v.toFixed(0)}`
}
function fmtPct(v) { return v != null ? `${v.toFixed(1)}%` : '—' }
function fmt(v) { return v != null ? v.toLocaleString() : '—' }

function KpiCard({ label, value, icon: Icon, color = 'text-neutral-800', sub }) {
  return (
    <div className="card py-4">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-xs text-neutral-500 mb-1">{label}</p>
          <p className={`text-xl font-bold ${color}`}>{value}</p>
          {sub && <p className="text-xs text-neutral-400 mt-0.5">{sub}</p>}
        </div>
        {Icon && <Icon size={18} className="text-neutral-300 flex-shrink-0" />}
      </div>
    </div>
  )
}

const COLORS = ['#3b82f6', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#06b6d4', '#f97316', '#22c55e', '#ec4899', '#6366f1']

export default function RegionalDashboardPage() {
  const { user } = useAuth()
  const [view, setView] = useState('region') // 'region' | 'branch'
  const [selectedBranchId, setSelectedBranchId] = useState('')
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [groupBy, setGroupBy] = useState('month')

  // Regional supervisor is locked to their own region
  const region = user?.region || ''

  const dateParams = {
    ...(startDate && { start_date: startDate }),
    ...(endDate && { end_date: endDate }),
  }

  const { data: branches = [] } = useQuery({
    queryKey: ['branches'],
    queryFn: branchApi.listBranches,
    staleTime: 300_000,
  })

  const regionBranches = branches.filter(
    (b) => b.region === region || !region
  )

  const { data: kpis, isLoading: kpiLoading, error: kpiError } = useQuery({
    queryKey: ['region-kpis', region, startDate, endDate],
    queryFn: () => analyticsApi.getRegionKpis(region, dateParams),
    enabled: !!region && view === 'region',
    retry: false,
  })

  const { data: chartData = [], isLoading: chartLoading } = useQuery({
    queryKey: ['region-chart', region, startDate, endDate, groupBy],
    queryFn: () => analyticsApi.getRegionChartData(region, { ...dateParams, group_by: groupBy }),
    enabled: !!region && view === 'region',
  })

  // Per-branch KPIs for comparison (fetch individually and merge)
  const { data: rankings } = useQuery({
    queryKey: ['region-rankings', region, startDate, endDate],
    queryFn: async () => {
      // Build per-branch deposit totals from individual kpi calls
      const results = await Promise.allSettled(
        regionBranches.map(async (b) => {
          try {
            const k = await analyticsApi.getKpis(b.id, dateParams)
            return { id: b.id, code: b.code, name: b.name, ...k }
          } catch {
            return null
          }
        })
      )
      return results
        .filter((r) => r.status === 'fulfilled' && r.value)
        .map((r) => r.value)
        .sort((a, b) => b.total_deposits_pkr - a.total_deposits_pkr)
    },
    enabled: view === 'region' && regionBranches.length > 0,
    staleTime: 120_000,
  })

  const bestBranch = rankings?.[0]
  const worstBranch = rankings?.[rankings.length - 1]

  // Branch-level view
  const { data: branchKpis, error: branchKpiError } = useQuery({
    queryKey: ['branch-kpis', selectedBranchId, startDate, endDate],
    queryFn: () => analyticsApi.getKpis(selectedBranchId, dateParams),
    enabled: view === 'branch' && !!selectedBranchId,
    retry: false,
  })
  const { data: branchChart = [] } = useQuery({
    queryKey: ['branch-chart', selectedBranchId, startDate, endDate, groupBy],
    queryFn: () => analyticsApi.getChartData(selectedBranchId, { ...dateParams, group_by: groupBy }),
    enabled: view === 'branch' && !!selectedBranchId,
  })

  return (
    <div className="space-y-6">
      {/* Topbar controls */}
      <div className="card theme-purple">
        <div className="flex flex-wrap items-end gap-4">
          <div>
            <p className="text-xs font-medium text-purple-700 mb-1">Region</p>
            <p className="text-lg font-bold text-purple-900">{region || '—'}</p>
          </div>

          <div className="flex gap-1 ml-2">
            {['region', 'branch'].map((v) => (
              <button
                key={v}
                onClick={() => setView(v)}
                className={`px-3 py-1.5 rounded-lg text-sm font-medium transition-colors ${
                  view === v
                    ? 'bg-purple-600 text-white'
                    : 'bg-purple-100 text-purple-700 hover:bg-purple-200'
                }`}
              >
                {v === 'region' ? 'Region Overview' : 'Individual Branch'}
              </button>
            ))}
          </div>

          {view === 'branch' && (
            <div className="flex-1 min-w-40">
              <label className="label">Branch</label>
              <select
                value={selectedBranchId}
                onChange={(e) => setSelectedBranchId(e.target.value)}
                className="input"
              >
                <option value="">— Select branch —</option>
                {regionBranches.map((b) => (
                  <option key={b.id} value={b.id}>{b.code} — {b.name}</option>
                ))}
              </select>
            </div>
          )}

          <div>
            <label className="label">From</label>
            <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className="input" />
          </div>
          <div>
            <label className="label">To</label>
            <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} className="input" />
          </div>
          <div>
            <label className="label">Group by</label>
            <select value={groupBy} onChange={(e) => setGroupBy(e.target.value)} className="input">
              <option value="day">Day</option>
              <option value="month">Month</option>
            </select>
          </div>
        </div>
      </div>

      {/* ── REGION OVERVIEW ────────────────────────────────────────────── */}
      {view === 'region' && (
        <>
          {kpiLoading ? (
            <LoadingSpinner label="Loading region KPIs…" />
          ) : kpiError ? (
            <div className="card text-center text-neutral-400 py-8">No analytics data for this region yet.</div>
          ) : kpis ? (
            <>
              {/* KPI Cards */}
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
                <KpiCard label="Total Deposits" value={fmtPKR(kpis.total_deposits_pkr)} icon={DollarSign} color="text-green-600" />
                <KpiCard label="Net Position" value={fmtPKR(kpis.net_position_pkr)} color={kpis.net_position_pkr >= 0 ? 'text-green-600' : 'text-red-500'} />
                <KpiCard label="New Accounts" value={fmt(kpis.new_accounts_opened)} icon={Users} />
                <KpiCard label="Total Transactions" value={fmt(kpis.total_transactions)} />
                <KpiCard label="Deposit Target" value={fmtPct(kpis.deposit_target_achievement_pct)} color={kpis.deposit_target_achievement_pct >= 100 ? 'text-green-600' : 'text-amber-600'} />
                <KpiCard label="Loans Disbursed" value={fmtPKR(kpis.loans_disbursed_amount_pkr)} />
                <KpiCard label="Loan Recovery" value={fmtPct(kpis.loan_recovery_rate_pct)} color={kpis.loan_recovery_rate_pct >= 80 ? 'text-green-600' : 'text-red-500'} />
                <KpiCard label="Avg Active Customers" value={fmt(Math.round(kpis.active_customers))} />
                <KpiCard label="Complaint Resolution" value={fmtPct(kpis.complaints_resolution_rate_pct)} />
                <KpiCard label="CASA Ratio" value={fmtPct(kpis.casa_ratio)} />
              </div>

              {/* Best / Worst branch callouts */}
              {rankings && rankings.length > 0 && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div className="card border-l-4 border-green-400">
                    <div className="flex items-center gap-2 mb-1">
                      <TrendingUp size={16} className="text-green-500" />
                      <span className="text-xs font-semibold text-green-600">Best Performing Branch</span>
                    </div>
                    <p className="font-bold text-neutral-800">{bestBranch?.name || bestBranch?.code}</p>
                    <p className="text-sm text-neutral-500">Deposits: {fmtPKR(bestBranch?.total_deposits_pkr)}</p>
                  </div>
                  <div className="card border-l-4 border-red-400">
                    <div className="flex items-center gap-2 mb-1">
                      <TrendingDown size={16} className="text-red-500" />
                      <span className="text-xs font-semibold text-red-600">Needs Attention</span>
                    </div>
                    <p className="font-bold text-neutral-800">{worstBranch?.name || worstBranch?.code}</p>
                    <p className="text-sm text-neutral-500">Deposits: {fmtPKR(worstBranch?.total_deposits_pkr)}</p>
                  </div>
                </div>
              )}
            </>
          ) : null}

          {/* Branch comparison charts */}
          {rankings && rankings.length > 0 && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              {/* Deposits by branch */}
              <div className="card">
                <h3 className="font-medium text-neutral-700 mb-3 text-sm">Deposits by Branch</h3>
                <ResponsiveContainer width="100%" height={220}>
                  <BarChart data={rankings}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                    <XAxis dataKey="code" tick={{ fontSize: 10 }} />
                    <YAxis tickFormatter={(v) => fmtPKR(v)} tick={{ fontSize: 10 }} />
                    <Tooltip formatter={(v) => fmtPKR(v)} />
                    <Bar dataKey="total_deposits_pkr" name="Deposits" radius={[3,3,0,0]}>
                      {rankings.map((_, i) => (
                        <Cell key={i} fill={i === 0 ? '#10b981' : i === rankings.length - 1 ? '#ef4444' : '#3b82f6'} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>

              {/* Target achievement by branch */}
              <div className="card">
                <h3 className="font-medium text-neutral-700 mb-3 text-sm">Deposit Target Achievement %</h3>
                <ResponsiveContainer width="100%" height={220}>
                  <BarChart data={rankings}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                    <XAxis dataKey="code" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 10 }} domain={[0, 'auto']} />
                    <Tooltip formatter={(v) => `${v?.toFixed(1)}%`} />
                    <Bar dataKey="deposit_target_achievement_pct" name="Target %" radius={[3,3,0,0]}>
                      {rankings.map((r, i) => (
                        <Cell key={i} fill={r.deposit_target_achievement_pct >= 100 ? '#10b981' : '#f59e0b'} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>

              {/* New accounts by branch */}
              <div className="card">
                <h3 className="font-medium text-neutral-700 mb-3 text-sm">New Accounts Opened</h3>
                <ResponsiveContainer width="100%" height={220}>
                  <BarChart data={rankings}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                    <XAxis dataKey="code" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Bar dataKey="new_accounts_opened" name="New Accounts" fill="#8b5cf6" radius={[3,3,0,0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>

              {/* Complaints by branch */}
              <div className="card">
                <h3 className="font-medium text-neutral-700 mb-3 text-sm">Complaints Received vs Resolved</h3>
                <ResponsiveContainer width="100%" height={220}>
                  <BarChart data={rankings}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                    <XAxis dataKey="code" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Legend iconSize={10} wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="complaints_received" name="Received" fill="#f97316" radius={[3,3,0,0]} />
                    <Bar dataKey="complaints_resolved" name="Resolved" fill="#22c55e" radius={[3,3,0,0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          {/* Region trend line */}
          {chartData.length > 0 && (
            <div className="card">
              <h3 className="font-medium text-neutral-700 mb-3 text-sm">Region Monthly Deposit Trend</h3>
              <ResponsiveContainer width="100%" height={220}>
                <LineChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                  <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                  <YAxis tickFormatter={(v) => fmtPKR(v)} tick={{ fontSize: 10 }} />
                  <Tooltip formatter={(v) => fmtPKR(v)} />
                  <Legend iconSize={10} wrapperStyle={{ fontSize: 11 }} />
                  <Line type="monotone" dataKey="total_deposits_pkr" name="Deposits" stroke="#7c3aed" dot={false} strokeWidth={2} />
                  <Line type="monotone" dataKey="total_withdrawals_pkr" name="Withdrawals" stroke="#ef4444" dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </>
      )}

      {/* ── INDIVIDUAL BRANCH VIEW ─────────────────────────────────────── */}
      {view === 'branch' && (
        <>
          {!selectedBranchId ? (
            <div className="card text-center text-neutral-400 py-12">
              Select a branch from your region to view its analytics
            </div>
          ) : branchKpiError ? (
            <div className="card text-center text-neutral-400 py-8">No data for this branch yet.</div>
          ) : branchKpis ? (
            <>
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
                <KpiCard label="Total Deposits" value={fmtPKR(branchKpis.total_deposits_pkr)} color="text-green-600" />
                <KpiCard label="Net Position" value={fmtPKR(branchKpis.net_position_pkr)} color={branchKpis.net_position_pkr >= 0 ? 'text-green-600' : 'text-red-500'} />
                <KpiCard label="New Accounts" value={fmt(branchKpis.new_accounts_opened)} />
                <KpiCard label="Transactions" value={fmt(branchKpis.total_transactions)} />
                <KpiCard label="Deposit Target" value={fmtPct(branchKpis.deposit_target_achievement_pct)} color={branchKpis.deposit_target_achievement_pct >= 100 ? 'text-green-600' : 'text-amber-600'} />
                <KpiCard label="Loans Disbursed" value={fmtPKR(branchKpis.loans_disbursed_amount_pkr)} />
                <KpiCard label="Loan Recovery" value={fmtPct(branchKpis.loan_recovery_rate_pct)} />
                <KpiCard label="Active Customers" value={fmt(Math.round(branchKpis.active_customers))} />
                <KpiCard label="Complaint Resolution" value={fmtPct(branchKpis.complaints_resolution_rate_pct)} />
                <KpiCard label="NPL Ratio" value={fmtPct(branchKpis.npl_ratio)} color={branchKpis.npl_ratio > 5 ? 'text-red-500' : 'text-green-600'} />
              </div>

              {branchChart.length > 0 && (
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                  <div className="card">
                    <h3 className="font-medium text-neutral-700 mb-3 text-sm">Deposits vs Withdrawals</h3>
                    <ResponsiveContainer width="100%" height={220}>
                      <LineChart data={branchChart}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                        <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                        <YAxis tickFormatter={(v) => fmtPKR(v)} tick={{ fontSize: 10 }} />
                        <Tooltip formatter={(v) => fmtPKR(v)} />
                        <Legend iconSize={10} wrapperStyle={{ fontSize: 11 }} />
                        <Line type="monotone" dataKey="total_deposits_pkr" name="Deposits" stroke="#3b82f6" dot={false} />
                        <Line type="monotone" dataKey="total_withdrawals_pkr" name="Withdrawals" stroke="#ef4444" dot={false} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="card">
                    <h3 className="font-medium text-neutral-700 mb-3 text-sm">Loans Disbursed vs Recoveries</h3>
                    <ResponsiveContainer width="100%" height={220}>
                      <BarChart data={branchChart}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                        <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                        <YAxis tickFormatter={(v) => fmtPKR(v)} tick={{ fontSize: 10 }} />
                        <Tooltip formatter={(v) => fmtPKR(v)} />
                        <Legend iconSize={10} wrapperStyle={{ fontSize: 11 }} />
                        <Bar dataKey="loans_disbursed_amount_pkr" name="Disbursed" fill="#f59e0b" radius={[3,3,0,0]} />
                        <Bar dataKey="loan_recoveries_pkr" name="Recovered" fill="#8b5cf6" radius={[3,3,0,0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              )}
            </>
          ) : (
            <LoadingSpinner label="Loading branch data…" />
          )}
        </>
      )}
    </div>
  )
}
