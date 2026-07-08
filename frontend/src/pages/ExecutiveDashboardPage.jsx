import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  BarChart, Bar, LineChart, Line, XAxis, YAxis, CartesianGrid,
  Tooltip, ResponsiveContainer, Legend, Cell, PieChart, Pie,
} from 'recharts'
import { TrendingUp, TrendingDown, Globe, Trophy } from 'lucide-react'
import LoadingSpinner from '../components/ui/LoadingSpinner'
import { analyticsApi } from '../api/analyticsApi'
import { branchApi } from '../api/branchApi'

function fmtPKR(v) {
  if (v == null) return '—'
  if (v >= 1_000_000_000) return `₨${(v / 1_000_000_000).toFixed(2)}B`
  if (v >= 1_000_000) return `₨${(v / 1_000_000).toFixed(1)}M`
  return `₨${(v / 1_000).toFixed(0)}K`
}
function fmtPct(v) { return v != null ? `${v.toFixed(1)}%` : '—' }
function fmt(v) { return v != null ? Number(v).toLocaleString() : '—' }

function KpiCard({ label, value, color = 'text-neutral-800', sub }) {
  return (
    <div className="card py-4">
      <p className="text-xs text-neutral-500 mb-1">{label}</p>
      <p className={`text-xl font-bold ${color}`}>{value}</p>
      {sub && <p className="text-xs text-neutral-400 mt-0.5">{sub}</p>}
    </div>
  )
}

const REGION_COLORS = ['#6366f1', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#06b6d4']

export default function ExecutiveDashboardPage() {
  const [view, setView] = useState('company') // 'company' | 'region' | 'branch'
  const [selectedRegion, setSelectedRegion] = useState('')
  const [selectedBranchId, setSelectedBranchId] = useState('')
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [groupBy, setGroupBy] = useState('month')

  const dateParams = {
    ...(startDate && { start_date: startDate }),
    ...(endDate && { end_date: endDate }),
  }

  const { data: regions = [] } = useQuery({
    queryKey: ['regions'],
    queryFn: analyticsApi.getRegions,
    staleTime: 300_000,
  })

  const { data: branches = [] } = useQuery({
    queryKey: ['branches'],
    queryFn: branchApi.listBranches,
    staleTime: 300_000,
  })

  const regionBranches = branches.filter((b) => b.region === selectedRegion)

  // ── Company KPIs ──────────────────────────────────────────────────────────
  const { data: companyKpis, isLoading: compKpiLoading, error: compKpiError } = useQuery({
    queryKey: ['company-kpis', startDate, endDate],
    queryFn: () => analyticsApi.getCompanyKpis(dateParams),
    enabled: view === 'company',
    retry: false,
  })

  const { data: companyChart = [] } = useQuery({
    queryKey: ['company-chart', startDate, endDate, groupBy],
    queryFn: () => analyticsApi.getCompanyChartData({ ...dateParams, group_by: groupBy }),
    enabled: view === 'company',
  })

  const { data: rankings } = useQuery({
    queryKey: ['company-rankings', startDate, endDate],
    queryFn: () => analyticsApi.getCompanyRankings({ ...dateParams, limit: 5 }),
    enabled: view === 'company',
  })

  // Per-region KPIs for comparison chart
  const { data: regionComparison } = useQuery({
    queryKey: ['region-comparison', startDate, endDate],
    queryFn: async () => {
      const results = await Promise.allSettled(
        regions.map(async (r) => {
          try {
            const k = await analyticsApi.getRegionKpis(r, dateParams)
            return { region: r, ...k }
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
    enabled: view === 'company' && regions.length > 0,
    staleTime: 120_000,
  })

  // ── Region KPIs ───────────────────────────────────────────────────────────
  const { data: regionKpis, error: regionKpiError } = useQuery({
    queryKey: ['region-kpis', selectedRegion, startDate, endDate],
    queryFn: () => analyticsApi.getRegionKpis(selectedRegion, dateParams),
    enabled: view === 'region' && !!selectedRegion,
    retry: false,
  })
  const { data: regionChart = [] } = useQuery({
    queryKey: ['region-chart', selectedRegion, startDate, endDate, groupBy],
    queryFn: () => analyticsApi.getRegionChartData(selectedRegion, { ...dateParams, group_by: groupBy }),
    enabled: view === 'region' && !!selectedRegion,
  })

  // ── Branch KPIs ───────────────────────────────────────────────────────────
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

  const activeKpis = view === 'company' ? companyKpis : view === 'region' ? regionKpis : branchKpis
  const activeChart = view === 'company' ? companyChart : view === 'region' ? regionChart : branchChart

  return (
    <div className="space-y-6">
      {/* Controls */}
      <div className="card bg-gradient-to-r from-amber-50 to-yellow-50 border border-amber-200">
        <div className="flex flex-wrap items-end gap-4">
          {/* View switcher */}
          <div className="flex gap-1">
            {[
              { k: 'company', label: 'Company' },
              { k: 'region', label: 'By Region' },
              { k: 'branch', label: 'By Branch' },
            ].map(({ k, label }) => (
              <button
                key={k}
                onClick={() => setView(k)}
                className={`px-3 py-1.5 rounded-lg text-sm font-medium transition-colors ${
                  view === k
                    ? 'bg-amber-600 text-white'
                    : 'bg-amber-100 text-amber-700 hover:bg-amber-200'
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          {(view === 'region' || view === 'branch') && (
            <div className="flex-1 min-w-36">
              <label className="label">Region</label>
              <select
                value={selectedRegion}
                onChange={(e) => { setSelectedRegion(e.target.value); setSelectedBranchId('') }}
                className="input"
              >
                <option value="">— Select region —</option>
                {regions.map((r) => <option key={r} value={r}>{r}</option>)}
              </select>
            </div>
          )}

          {view === 'branch' && selectedRegion && (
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
              <option value="month">Month</option>
              <option value="day">Day</option>
            </select>
          </div>
        </div>
      </div>

      {/* KPI Cards */}
      {compKpiLoading && view === 'company' ? (
        <LoadingSpinner label="Loading company KPIs…" />
      ) : activeKpis ? (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
          <KpiCard label="Total Deposits" value={fmtPKR(activeKpis.total_deposits_pkr)} color="text-green-600" />
          <KpiCard label="Net Position" value={fmtPKR(activeKpis.net_position_pkr)} color={activeKpis.net_position_pkr >= 0 ? 'text-green-600' : 'text-red-500'} />
          <KpiCard label="New Accounts" value={fmt(activeKpis.new_accounts_opened)} />
          <KpiCard label="Total Transactions" value={fmt(activeKpis.total_transactions)} />
          <KpiCard label="Deposit Target" value={fmtPct(activeKpis.deposit_target_achievement_pct)} color={activeKpis.deposit_target_achievement_pct >= 100 ? 'text-green-600' : 'text-amber-600'} />
          <KpiCard label="Loans Disbursed" value={fmtPKR(activeKpis.loans_disbursed_amount_pkr)} />
          <KpiCard label="Loan Recovery" value={fmtPct(activeKpis.loan_recovery_rate_pct)} />
          <KpiCard label="Active Customers" value={fmt(Math.round(activeKpis.active_customers))} />
          <KpiCard label="Avg CASA Ratio" value={fmtPct(activeKpis.casa_ratio)} />
          <KpiCard label="Avg NPL Ratio" value={fmtPct(activeKpis.npl_ratio)} color={activeKpis.npl_ratio > 5 ? 'text-red-500' : 'text-green-600'} />
        </div>
      ) : (view === 'region' && !selectedRegion) ? (
        <div className="card text-center text-neutral-400 py-8">Select a region to view KPIs</div>
      ) : (view === 'branch' && !selectedBranchId) ? (
        <div className="card text-center text-neutral-400 py-8">Select a region and branch</div>
      ) : (compKpiError || regionKpiError || branchKpiError) ? (
        <div className="card text-center text-neutral-400 py-8">No analytics data available for this selection.</div>
      ) : null}

      {/* ── COMPANY-SPECIFIC CHARTS ─────────────────────────────────────── */}
      {view === 'company' && (
        <>
          {/* Region comparison */}
          {regionComparison && regionComparison.length > 0 && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="card">
                <h3 className="font-medium text-neutral-700 mb-3 text-sm flex items-center gap-2">
                  <Globe size={14} /> Revenue by Region
                </h3>
                <ResponsiveContainer width="100%" height={240}>
                  <BarChart data={regionComparison}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                    <XAxis dataKey="region" tick={{ fontSize: 10 }} />
                    <YAxis tickFormatter={(v) => fmtPKR(v)} tick={{ fontSize: 10 }} />
                    <Tooltip formatter={(v) => fmtPKR(v)} />
                    <Bar dataKey="total_deposits_pkr" name="Deposits" radius={[3,3,0,0]}>
                      {regionComparison.map((_, i) => (
                        <Cell key={i} fill={REGION_COLORS[i % REGION_COLORS.length]} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>

              <div className="card">
                <h3 className="font-medium text-neutral-700 mb-3 text-sm">Loan Portfolio by Region</h3>
                <ResponsiveContainer width="100%" height={240}>
                  <BarChart data={regionComparison}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                    <XAxis dataKey="region" tick={{ fontSize: 10 }} />
                    <YAxis tickFormatter={(v) => fmtPKR(v)} tick={{ fontSize: 10 }} />
                    <Tooltip formatter={(v) => fmtPKR(v)} />
                    <Legend iconSize={10} wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="loans_disbursed_amount_pkr" name="Loans" fill="#f59e0b" radius={[3,3,0,0]} />
                    <Bar dataKey="loan_recoveries_pkr" name="Recoveries" fill="#8b5cf6" radius={[3,3,0,0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>

              <div className="card">
                <h3 className="font-medium text-neutral-700 mb-3 text-sm">NPL Ratio by Region</h3>
                <ResponsiveContainer width="100%" height={200}>
                  <BarChart data={regionComparison}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                    <XAxis dataKey="region" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 10 }} />
                    <Tooltip formatter={(v) => `${v?.toFixed(2)}%`} />
                    <Bar dataKey="npl_ratio" name="NPL %" radius={[3,3,0,0]}>
                      {regionComparison.map((r, i) => (
                        <Cell key={i} fill={r.npl_ratio > 5 ? '#ef4444' : '#10b981'} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>

              <div className="card">
                <h3 className="font-medium text-neutral-700 mb-3 text-sm">CASA Ratio by Region</h3>
                <ResponsiveContainer width="100%" height={200}>
                  <BarChart data={regionComparison}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                    <XAxis dataKey="region" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 10 }} />
                    <Tooltip formatter={(v) => `${v?.toFixed(1)}%`} />
                    <Bar dataKey="casa_ratio" name="CASA %" fill="#06b6d4" radius={[3,3,0,0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          {/* Top / Bottom branches */}
          {rankings && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="card">
                <h3 className="font-medium text-neutral-700 mb-3 text-sm flex items-center gap-2">
                  <Trophy size={14} className="text-amber-500" /> Top 5 Branches — Deposits
                </h3>
                <div className="space-y-2">
                  {rankings.top?.map((b, i) => (
                    <div key={b.id} className="flex items-center gap-3">
                      <span className="w-5 h-5 rounded-full bg-green-100 text-green-700 text-xs font-bold flex items-center justify-center flex-shrink-0">
                        {i + 1}
                      </span>
                      <div className="flex-1 min-w-0">
                        <p className="text-sm font-medium truncate">{b.name || b.code}</p>
                        <p className="text-xs text-neutral-400">{b.region}</p>
                      </div>
                      <span className="text-sm font-semibold text-green-600">{fmtPKR(b.value)}</span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="card">
                <h3 className="font-medium text-neutral-700 mb-3 text-sm flex items-center gap-2">
                  <TrendingDown size={14} className="text-red-500" /> Bottom 5 Branches — Deposits
                </h3>
                <div className="space-y-2">
                  {rankings.bottom?.map((b, i) => (
                    <div key={b.id} className="flex items-center gap-3">
                      <span className="w-5 h-5 rounded-full bg-red-100 text-red-600 text-xs font-bold flex items-center justify-center flex-shrink-0">
                        {i + 1}
                      </span>
                      <div className="flex-1 min-w-0">
                        <p className="text-sm font-medium truncate">{b.name || b.code}</p>
                        <p className="text-xs text-neutral-400">{b.region}</p>
                      </div>
                      <span className="text-sm font-semibold text-red-500">{fmtPKR(b.value)}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
        </>
      )}

      {/* ── SHARED TREND CHART ──────────────────────────────────────────── */}
      {activeChart.length > 0 && (
        <div className="card">
          <h3 className="font-medium text-neutral-700 mb-3 text-sm">
            {view === 'company' ? 'Company-wide' : view === 'region' ? `${selectedRegion} Region` : 'Branch'} Deposit Trend
          </h3>
          <ResponsiveContainer width="100%" height={240}>
            <LineChart data={activeChart}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
              <XAxis dataKey="date" tick={{ fontSize: 10 }} />
              <YAxis tickFormatter={(v) => fmtPKR(v)} tick={{ fontSize: 10 }} />
              <Tooltip formatter={(v) => fmtPKR(v)} />
              <Legend iconSize={10} wrapperStyle={{ fontSize: 11 }} />
              <Line type="monotone" dataKey="total_deposits_pkr" name="Deposits" stroke="#d97706" dot={false} strokeWidth={2} />
              <Line type="monotone" dataKey="total_withdrawals_pkr" name="Withdrawals" stroke="#ef4444" dot={false} />
              <Line type="monotone" dataKey="loans_disbursed_amount_pkr" name="Loans" stroke="#8b5cf6" dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  )
}
