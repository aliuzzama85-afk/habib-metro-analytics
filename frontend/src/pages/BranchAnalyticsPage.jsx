import { useState, useRef, useMemo, useEffect } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import {
  LineChart, Line, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, Legend,
} from 'recharts'
import { Download, Upload, CheckCircle, TrendingUp, TrendingDown, Calendar, X } from 'lucide-react'
import LoadingSpinner from '../components/ui/LoadingSpinner'
import useAuth from '../hooks/useAuth'
import { analyticsApi } from '../api/analyticsApi'
import { branchApi } from '../api/branchApi'
import toast from 'react-hot-toast'

// ── KPI card ──────────────────────────────────────────────────────────────────
function KpiCard({ label, value, sub, positive }) {
  const colour =
    positive === true  ? 'text-green-600' :
    positive === false ? 'text-red-500'   :
    'text-neutral-800'
  return (
    <div className="card py-4">
      <p className="text-xs text-neutral-500 mb-1">{label}</p>
      <p className={`text-xl font-bold ${colour}`}>{value ?? '—'}</p>
      {sub && <p className="text-xs text-neutral-400 mt-0.5">{sub}</p>}
    </div>
  )
}

// ── formatters ────────────────────────────────────────────────────────────────
function fmtPKR(v) {
  if (v == null) return '—'
  if (v >= 1_000_000) return `₨${(v / 1_000_000).toFixed(1)}M`
  if (v >= 1_000)     return `₨${(v / 1_000).toFixed(1)}K`
  return `₨${v.toFixed(0)}`
}
function fmtPct(v) { return v != null ? `${v.toFixed(1)}%` : '—' }

// ── chart colours ─────────────────────────────────────────────────────────────
const CHART_COLORS = {
  deposits:        '#3b82f6',
  withdrawals:     '#ef4444',
  accounts:        '#10b981',
  loans:           '#f59e0b',
  recoveries:      '#8b5cf6',
  complaints_recv: '#f97316',
  complaints_res:  '#22c55e',
  active:          '#06b6d4',
  target_dep:      '#93c5fd',
}

// ── time-range config ─────────────────────────────────────────────────────────
const RANGES = ['7D', '1M', '3M', '6M', 'YTD', '1Y', 'All']

const RANGE_LABELS = {
  '7D':  'Last 7 Days',
  '1M':  'Last 30 Days',
  '3M':  'Last 90 Days',
  '6M':  'Last 180 Days',
  'YTD': 'Year to Date',
  '1Y':  'Last 365 Days',
  'All': 'All Time',
}

function getCutoff(range) {
  const now = new Date()
  const y   = now.getFullYear()
  switch (range) {
    case '7D':  return new Date(now - 7   * 86_400_000)
    case '1M':  return new Date(now - 30  * 86_400_000)
    case '3M':  return new Date(now - 90  * 86_400_000)
    case '6M':  return new Date(now - 180 * 86_400_000)
    case 'YTD': return new Date(y, 0, 1)
    case '1Y':  return new Date(now - 365 * 86_400_000)
    default:    return new Date(0)
  }
}

// Normalise "YYYY-MM" (month grouping) → "YYYY-MM-01" for reliable Date parsing
function parseRecordDate(raw) {
  if (!raw) return new Date(0)
  const s = String(raw)
  return new Date(s.length === 7 ? s + '-01' : s)
}

function filterByRange(data, range, customFrom, customTo) {
  if (!data?.length) return data ?? []

  if (range === 'custom') {
    const from = customFrom ? new Date(customFrom)               : new Date(0)
    const to   = customTo   ? new Date(customTo   + 'T23:59:59') : new Date()
    return data.filter(d => { const dt = parseRecordDate(d.date); return dt >= from && dt <= to })
  }

  const cutoff = getCutoff(range)
  return data.filter(d => parseRecordDate(d.date) >= cutoff)
}

// X-axis tick interval: fewer ticks for dense data
function xTickInterval(n) {
  if (n <= 7)   return 0
  if (n <= 14)  return 1
  if (n <= 31)  return 3
  if (n <= 90)  return 6
  if (n <= 180) return 13
  if (n <= 365) return 29
  return Math.floor(n / 12)
}

// ── main page ─────────────────────────────────────────────────────────────────
export default function BranchAnalyticsPage() {
  const { user, isBranchManager } = useAuth()
  const qc = useQueryClient()

  // existing state
  const [selectedBranchId, setSelectedBranchId] = useState(
    isBranchManager ? (user?.branch_id || '') : ''
  )

  const [startDate,     setStartDate]     = useState('')
  const [endDate,       setEndDate]       = useState('')
  const [groupBy,       setGroupBy]       = useState('day')
  const [uploadPreview, setUploadPreview] = useState(null)
  const fileRef = useRef(null)

  // time-range selector state
  const [timeRange,        setTimeRange]        = useState('3M')
  const [customFrom,       setCustomFrom]       = useState('')
  const [customTo,         setCustomTo]         = useState('')
  const [showCustomPicker, setShowCustomPicker] = useState(false)

  const dateParams = {
    ...(startDate && { start_date: startDate }),
    ...(endDate   && { end_date:   endDate   }),
  }

  // ── queries ───────────────────────────────────────────────────────────────
  const { data: branches = [] } = useQuery({
    queryKey: ['branches'],
    queryFn:  branchApi.listBranches,
    staleTime: 300_000,
  })

  // Auto-set branch for BM when auth store hydrates after first render
  useEffect(() => {
    if (isBranchManager && !selectedBranchId && user?.branch_id) {
      setSelectedBranchId(user.branch_id)
    }
  }, [isBranchManager, user?.branch_id, selectedBranchId])

  const { data: kpis, isLoading: kpiLoading, error: kpiError } = useQuery({
    queryKey: ['analytics-kpis', selectedBranchId, startDate, endDate],
    queryFn:  () => analyticsApi.getKpis(selectedBranchId, dateParams),
    enabled:  !!selectedBranchId,
    retry: false,
  })

  const { data: chartData = [], isLoading: chartLoading } = useQuery({
    queryKey: ['analytics-chart', selectedBranchId, startDate, endDate, groupBy],
    queryFn:  () => analyticsApi.getChartData(selectedBranchId, { ...dateParams, group_by: groupBy }),
    enabled:  !!selectedBranchId,
  })

  // ── frontend time-range filter ────────────────────────────────────────────
  const filteredData = useMemo(
    () => filterByRange(chartData, timeRange, customFrom, customTo),
    [chartData, timeRange, customFrom, customTo]
  )

  const xInterval = xTickInterval(filteredData.length)
  const showDots  = filteredData.length <= 30

  const rangeLabel =
    timeRange === 'custom'
      ? (customFrom && customTo ? `${customFrom} – ${customTo}` : 'Custom Range')
      : RANGE_LABELS[timeRange]

  const applyCustomRange = () => {
    if (!customFrom && !customTo) return
    setTimeRange('custom')
    setShowCustomPicker(false)
  }

  // ── mutations ─────────────────────────────────────────────────────────────
  const uploadMutation = useMutation({
    mutationFn: (file) => analyticsApi.uploadCsv(selectedBranchId, file, false),
    onSuccess: (data) => {
      setUploadPreview(data)
      if (data.errors.length) toast.error(`${data.errors.length} row errors — check preview`)
      else toast.success(`Parsed ${data.preview.length} rows`)
    },
    onError: (err) => toast.error(err.response?.data?.detail || 'Upload failed'),
  })

  const confirmMutation = useMutation({
    mutationFn: () => analyticsApi.confirmCsv(selectedBranchId, fileRef.current.files[0]),
    onSuccess: (data) => {
      toast.success(`Saved: ${data.inserted} inserted, ${data.updated} updated`)
      setUploadPreview(null)
      if (fileRef.current) fileRef.current.value = ''
      qc.invalidateQueries({ queryKey: ['analytics-kpis',  selectedBranchId] })
      qc.invalidateQueries({ queryKey: ['analytics-chart', selectedBranchId] })
    },
    onError: (err) => toast.error(err.response?.data?.detail || 'Save failed'),
  })

  // ── render ────────────────────────────────────────────────────────────────
  return (
    <div className="space-y-6">

      {/* ── Controls ── */}
      <div className="card">
        <div className="flex flex-wrap items-end gap-4">
          {/* Branch selector */}
          {isBranchManager ? (
            <div className="flex-1 min-w-40">
              <label className="label">Branch</label>
              <p className="input bg-neutral-50 text-neutral-600 flex items-center">
                {branches.find((b) => b.id === selectedBranchId)?.name || 'Your branch'}
              </p>
            </div>
          ) : (
            <div className="flex-1 min-w-40">
              <label className="label">Branch</label>
              <select
                value={selectedBranchId}
                onChange={(e) => { setSelectedBranchId(e.target.value); setUploadPreview(null) }}
                className="input"
              >
                <option value="">— Select branch —</option>
                {branches.map((b) => (
                  <option key={b.id} value={b.id}>{b.code} — {b.name}</option>
                ))}
              </select>
            </div>
          )}

          {/* Server-side date range (sent to API) */}
          <div>
            <label className="label">From</label>
            <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className="input" />
          </div>
          <div>
            <label className="label">To</label>
            <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} className="input" />
          </div>

          {/* Group by */}
          <div>
            <label className="label">Group by</label>
            <select value={groupBy} onChange={(e) => setGroupBy(e.target.value)} className="input">
              <option value="day">Day</option>
              <option value="month">Month</option>
            </select>
          </div>

          <button
            onClick={() => analyticsApi.downloadTemplate()}
            className="btn-secondary flex items-center gap-2 text-sm pb-0"
          >
            <Download size={14} />
            Template
          </button>
        </div>
      </div>

      {/* ── Upload CSV ── */}
      {selectedBranchId && (
        <div className="card space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-semibold text-neutral-800 flex items-center gap-2">
              <Upload size={16} />
              Upload Daily Operations CSV
            </h2>
          </div>

          <input
            ref={fileRef}
            type="file"
            accept=".csv"
            className="input text-sm"
            onChange={(e) => {
              const file = e.target.files?.[0]
              if (file) uploadMutation.mutate(file)
            }}
          />

          {uploadMutation.isPending && <LoadingSpinner label="Parsing…" />}

          {uploadPreview && (
            <div className="space-y-3">
              <p className="text-sm text-neutral-700">
                Preview — {uploadPreview.preview.length} rows parsed
                {uploadPreview.errors.length > 0 && (
                  <span className="ml-2 text-red-500">({uploadPreview.errors.length} errors)</span>
                )}
              </p>
              {uploadPreview.errors.length > 0 && (
                <ul className="text-xs text-red-500 space-y-0.5 list-disc list-inside">
                  {uploadPreview.errors.map((e, i) => <li key={i}>{e}</li>)}
                </ul>
              )}
              <div className="overflow-x-auto rounded-lg border border-neutral-200 max-h-48">
                <table className="w-full text-xs">
                  <thead className="bg-neutral-50 sticky top-0">
                    <tr>
                      {['Date','New Accounts','Deposits (PKR)','Withdrawals (PKR)','Transactions','Active Customers'].map(h => (
                        <th key={h} className="px-3 py-2 text-left font-medium text-neutral-600 whitespace-nowrap">{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {uploadPreview.preview.map((row, i) => (
                      <tr key={i} className="border-t border-neutral-100 hover:bg-neutral-50">
                        <td className="px-3 py-1.5 whitespace-nowrap">{String(row.date)}</td>
                        <td className="px-3 py-1.5">{row.new_accounts_opened ?? '—'}</td>
                        <td className="px-3 py-1.5">{fmtPKR(row.total_deposits_pkr)}</td>
                        <td className="px-3 py-1.5">{fmtPKR(row.total_withdrawals_pkr)}</td>
                        <td className="px-3 py-1.5">{row.total_transactions ?? '—'}</td>
                        <td className="px-3 py-1.5">{row.active_customers ?? '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="flex gap-2">
                <button
                  onClick={() => confirmMutation.mutate()}
                  disabled={confirmMutation.isPending}
                  className="btn-primary flex items-center gap-2"
                >
                  <CheckCircle size={15} />
                  {confirmMutation.isPending ? 'Saving…' : 'Confirm & Save'}
                </button>
                <button
                  onClick={() => { setUploadPreview(null); if (fileRef.current) fileRef.current.value = '' }}
                  className="btn-secondary"
                >
                  Cancel
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* ── KPI Cards ── */}
      {selectedBranchId && (
        <>
          {kpiLoading ? (
            <LoadingSpinner label="Loading KPIs…" />
          ) : kpiError ? (
            <div className="card text-center text-neutral-400 py-6">
              No analytics data for the selected range. Upload a CSV to get started.
            </div>
          ) : kpis ? (
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
              <KpiCard label="New Accounts"       value={kpis.new_accounts_opened?.toFixed(0)} />
              <KpiCard label="Total Deposits"      value={fmtPKR(kpis.total_deposits_pkr)}    positive={true} />
              <KpiCard label="Total Withdrawals"   value={fmtPKR(kpis.total_withdrawals_pkr)} />
              <KpiCard label="Net Position"        value={fmtPKR(kpis.net_position_pkr)}      positive={kpis.net_position_pkr >= 0} />
              <KpiCard label="Total Transactions"  value={kpis.total_transactions?.toFixed(0)} />
              <KpiCard label="Active Customers"    value={kpis.active_customers?.toFixed(0)} />
              <KpiCard label="Loans Disbursed"     value={fmtPKR(kpis.loans_disbursed_amount_pkr)} />
              <KpiCard label="Loan Recovery Rate"  value={fmtPct(kpis.loan_recovery_rate_pct)}
                positive={kpis.loan_recovery_rate_pct != null && kpis.loan_recovery_rate_pct >= 80} />
              <KpiCard label="Complaint Resolution" value={fmtPct(kpis.complaints_resolution_rate_pct)}
                positive={kpis.complaints_resolution_rate_pct != null && kpis.complaints_resolution_rate_pct >= 90} />
              <KpiCard label="Deposit Target"      value={fmtPct(kpis.deposit_target_achievement_pct)}
                positive={kpis.deposit_target_achievement_pct != null && kpis.deposit_target_achievement_pct >= 100} />
            </div>
          ) : null}

          {/* ── Time Range Selector ── */}
          {chartData.length > 0 && (
            <div className="flex flex-wrap items-center gap-2">
              {/* Preset pills */}
              {RANGES.map(r => (
                <button
                  key={r}
                  onClick={() => { setTimeRange(r); setShowCustomPicker(false) }}
                  className={[
                    'px-3 py-1 rounded-full text-xs font-semibold border transition-all duration-150',
                    timeRange === r && r !== 'custom'
                      ? 'bg-teal-500 border-teal-500 text-white shadow-sm'
                      : 'border-neutral-300 text-neutral-600 hover:border-teal-400 hover:text-teal-600 bg-white',
                  ].join(' ')}
                >
                  {r}
                </button>
              ))}

              {/* Separator */}
              <span className="text-neutral-300 select-none">|</span>

              {/* Custom range button */}
              <button
                onClick={() => setShowCustomPicker(p => !p)}
                className={[
                  'flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold border transition-all duration-150',
                  timeRange === 'custom'
                    ? 'bg-teal-500 border-teal-500 text-white shadow-sm'
                    : 'border-neutral-300 text-neutral-600 hover:border-teal-400 hover:text-teal-600 bg-white',
                ].join(' ')}
              >
                <Calendar size={11} />
                {timeRange === 'custom' && customFrom && customTo
                  ? `${customFrom} – ${customTo}`
                  : 'Custom'}
              </button>

              {/* Inline custom date picker */}
              {showCustomPicker && (
                <div className="flex items-center gap-2 bg-white border border-neutral-200 rounded-xl px-3 py-2 shadow-md">
                  <input
                    type="date"
                    value={customFrom}
                    onChange={e => setCustomFrom(e.target.value)}
                    className="input text-xs py-1 h-7 w-36"
                  />
                  <span className="text-neutral-400 text-xs">–</span>
                  <input
                    type="date"
                    value={customTo}
                    onChange={e => setCustomTo(e.target.value)}
                    className="input text-xs py-1 h-7 w-36"
                  />
                  <button
                    onClick={applyCustomRange}
                    className="btn-primary text-xs px-3 py-1 h-7"
                  >
                    Apply
                  </button>
                  <button
                    onClick={() => setShowCustomPicker(false)}
                    className="p-1 text-neutral-400 hover:text-neutral-600"
                  >
                    <X size={13} />
                  </button>
                </div>
              )}

              {/* Data point count badge */}
              {filteredData.length > 0 && (
                <span className="ml-auto text-xs text-neutral-400 font-mono">
                  {filteredData.length} data point{filteredData.length !== 1 ? 's' : ''}
                </span>
              )}
            </div>
          )}

          {/* ── Charts ── */}
          {chartLoading ? (
            <LoadingSpinner label="Loading charts…" />
          ) : filteredData.length > 0 ? (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">

              {/* Deposits vs Withdrawals */}
              <div className="card">
                <h3 className="font-medium text-neutral-700 mb-3 text-sm">
                  Deposits vs Withdrawals
                  <span className="ml-2 text-neutral-400 font-normal text-xs">· {rangeLabel}</span>
                </h3>
                <ResponsiveContainer width="100%" height={220}>
                  <LineChart data={filteredData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                    <XAxis dataKey="date" tick={{ fontSize: 10 }} interval={xInterval} />
                    <YAxis tickFormatter={fmtPKR} tick={{ fontSize: 10 }} />
                    <Tooltip formatter={fmtPKR} />
                    <Legend iconSize={10} wrapperStyle={{ fontSize: 11 }} />
                    <Line type="monotone" dataKey="total_deposits_pkr"    name="Deposits"    stroke={CHART_COLORS.deposits}    dot={showDots} />
                    <Line type="monotone" dataKey="total_withdrawals_pkr" name="Withdrawals" stroke={CHART_COLORS.withdrawals} dot={showDots} />
                  </LineChart>
                </ResponsiveContainer>
              </div>

              {/* Deposits vs Target */}
              <div className="card">
                <h3 className="font-medium text-neutral-700 mb-3 text-sm">
                  Deposits vs Target
                  <span className="ml-2 text-neutral-400 font-normal text-xs">· {rangeLabel}</span>
                </h3>
                <ResponsiveContainer width="100%" height={220}>
                  <BarChart data={filteredData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                    <XAxis dataKey="date" tick={{ fontSize: 10 }} interval={xInterval} />
                    <YAxis tickFormatter={fmtPKR} tick={{ fontSize: 10 }} />
                    <Tooltip formatter={fmtPKR} />
                    <Legend iconSize={10} wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="total_deposits_pkr"  name="Actual" fill={CHART_COLORS.deposits}   radius={[3,3,0,0]} />
                    <Bar dataKey="target_deposits_pkr" name="Target" fill={CHART_COLORS.target_dep} radius={[3,3,0,0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>

              {/* New Accounts Opened */}
              <div className="card">
                <h3 className="font-medium text-neutral-700 mb-3 text-sm">
                  New Accounts Opened
                  <span className="ml-2 text-neutral-400 font-normal text-xs">· {rangeLabel}</span>
                </h3>
                <ResponsiveContainer width="100%" height={220}>
                  <BarChart data={filteredData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                    <XAxis dataKey="date" tick={{ fontSize: 10 }} interval={xInterval} />
                    <YAxis tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Bar dataKey="new_accounts_opened" name="New Accounts" fill={CHART_COLORS.accounts} radius={[3,3,0,0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>

              {/* Loans Disbursed vs Recoveries */}
              <div className="card">
                <h3 className="font-medium text-neutral-700 mb-3 text-sm">
                  Loans Disbursed vs Recoveries
                  <span className="ml-2 text-neutral-400 font-normal text-xs">· {rangeLabel}</span>
                </h3>
                <ResponsiveContainer width="100%" height={220}>
                  <BarChart data={filteredData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                    <XAxis dataKey="date" tick={{ fontSize: 10 }} interval={xInterval} />
                    <YAxis tickFormatter={fmtPKR} tick={{ fontSize: 10 }} />
                    <Tooltip formatter={fmtPKR} />
                    <Legend iconSize={10} wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="loans_disbursed_amount_pkr" name="Disbursed" fill={CHART_COLORS.loans}      radius={[3,3,0,0]} />
                    <Bar dataKey="loan_recoveries_pkr"        name="Recovered" fill={CHART_COLORS.recoveries} radius={[3,3,0,0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>

              {/* Complaints Received vs Resolved */}
              <div className="card">
                <h3 className="font-medium text-neutral-700 mb-3 text-sm">
                  Complaints Received vs Resolved
                  <span className="ml-2 text-neutral-400 font-normal text-xs">· {rangeLabel}</span>
                </h3>
                <ResponsiveContainer width="100%" height={220}>
                  <LineChart data={filteredData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                    <XAxis dataKey="date" tick={{ fontSize: 10 }} interval={xInterval} />
                    <YAxis tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Legend iconSize={10} wrapperStyle={{ fontSize: 11 }} />
                    <Line type="monotone" dataKey="complaints_received" name="Received" stroke={CHART_COLORS.complaints_recv} dot={showDots} />
                    <Line type="monotone" dataKey="complaints_resolved" name="Resolved" stroke={CHART_COLORS.complaints_res}  dot={showDots} />
                  </LineChart>
                </ResponsiveContainer>
              </div>

              {/* Active Customers */}
              <div className="card">
                <h3 className="font-medium text-neutral-700 mb-3 text-sm">
                  Active Customers
                  <span className="ml-2 text-neutral-400 font-normal text-xs">· {rangeLabel}</span>
                </h3>
                <ResponsiveContainer width="100%" height={220}>
                  <LineChart data={filteredData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                    <XAxis dataKey="date" tick={{ fontSize: 10 }} interval={xInterval} />
                    <YAxis tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Line type="monotone" dataKey="active_customers" name="Active Customers" stroke={CHART_COLORS.active} dot={showDots} />
                  </LineChart>
                </ResponsiveContainer>
              </div>

              {/* Daily Transactions */}
              <div className="card lg:col-span-2">
                <h3 className="font-medium text-neutral-700 mb-3 text-sm">
                  Daily Transactions
                  <span className="ml-2 text-neutral-400 font-normal text-xs">· {rangeLabel}</span>
                </h3>
                <ResponsiveContainer width="100%" height={220}>
                  <BarChart data={filteredData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                    <XAxis dataKey="date" tick={{ fontSize: 10 }} interval={xInterval} />
                    <YAxis tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Bar dataKey="total_transactions" name="Transactions" fill={CHART_COLORS.active} radius={[3,3,0,0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>

            </div>
          ) : chartData.length > 0 && filteredData.length === 0 ? (
            // Data exists but filtered range returns nothing
            <div className="card text-center text-neutral-400 py-10 space-y-2">
              <p className="text-sm">No data in the selected range (<b>{rangeLabel}</b>).</p>
              <p className="text-xs">Try a wider range or use <b>All</b> to see the full dataset.</p>
            </div>
          ) : selectedBranchId && !chartLoading ? (
            <div className="card text-center text-neutral-400 py-10">
              No data for this range. Upload a CSV to populate charts.
            </div>
          ) : null}
        </>
      )}

      {!selectedBranchId && (
        <div className="card text-center text-neutral-400 py-16">
          Select a branch to view analytics
        </div>
      )}
    </div>
  )
}
