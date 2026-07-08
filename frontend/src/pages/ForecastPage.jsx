import { useState, useMemo, useEffect } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, Cell, ErrorBar, Line,
} from 'recharts'
import {
  Calendar, CloudRain, Sun, Cloud, Wind, AlertTriangle, Info,
  Download, Loader2, Users, Clock, TrendingUp, Zap,
} from 'lucide-react'
import toast from 'react-hot-toast'
import { predictApi } from '../api/predictApi'
import { branchApi } from '../api/branchApi'
import useAuth from '../hooks/useAuth'

// ── PKT timezone helpers (UTC+5, no DST) ─────────────────────────────────────
const PKT_OFFSET_MS  = 5 * 60 * 60 * 1000   // 5 hours in ms
const BANKING_END_HR = 17                    // 5 PM

function getPKTNow()        { return new Date(Date.now() + PKT_OFFSET_MS) }
function getTodayPKT()      { return getPKTNow().toISOString().slice(0, 10) }
function getPKTHour()       { return getPKTNow().getUTCHours() }
function getCurrentMonthPKT() { return getPKTNow().toISOString().slice(0, 7) }

function addDays(dateStr, n) {
  const d = new Date(dateStr + 'T12:00:00Z')
  d.setUTCDate(d.getUTCDate() + n)
  return d.toISOString().slice(0, 10)
}

function fmtShortDate(dateStr) {
  if (!dateStr) return '—'
  const [y, m, d] = dateStr.split('-')
  const names = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec']
  return `${names[+m - 1]} ${+d}`
}

// ── constants ─────────────────────────────────────────────────────────────────
const BRANCHES = [
  'Abbottabad','Bahawalpur','Faisalabad','Gujranwala','Gwadar',
  'Hub','Hyderabad','Islamabad','Karachi','Khuzdar','Lahore',
  'Larkana','Mardan','Mirpur Khas','Multan','Okara','Peshawar',
  'Quetta','Rahim Yar Khan','Rawalpindi','Sahiwal','Sialkot',
  'Sukkur','Turbat','Vehari',
]

const STATUS_COLORS = {
  low:      { bg: 'bg-emerald-50',  text: 'text-emerald-700', border: 'border-emerald-200', dot: 'bg-emerald-500',  hex: '#10b981' },
  optimal:  { bg: 'bg-blue-50',     text: 'text-blue-700',    border: 'border-blue-200',    dot: 'bg-blue-500',     hex: '#3b82f6' },
  busy:     { bg: 'bg-amber-50',    text: 'text-amber-700',   border: 'border-amber-200',   dot: 'bg-amber-500',    hex: '#f59e0b' },
  critical: { bg: 'bg-red-50',      text: 'text-red-700',     border: 'border-red-200',     dot: 'bg-red-500',      hex: '#ef4444' },
}

const WEATHER_ICONS = {
  rain:   <CloudRain size={16} className="text-blue-400"   />,
  cloudy: <Cloud     size={16} className="text-slate-400"  />,
  fog:    <Wind      size={16} className="text-slate-400"  />,
  storm:  <Zap       size={16} className="text-purple-400" />,
  clear:  <Sun       size={16} className="text-amber-400"  />,
}

// ── helpers ───────────────────────────────────────────────────────────────────
function colorHex(c) { return STATUS_COLORS[c]?.hex ?? '#6b7280' }

function dayBarColor(d) {
  if (d.is_holiday) return '#ef4444'
  if (d.is_ramadan) return '#a855f7'
  if (d.is_friday)  return '#f59e0b'
  return '#3b82f6'
}

function downloadCSV(filename, headers, rows) {
  const csv = [headers.join(','), ...rows.map(r => r.map(v => `"${v}"`).join(','))].join('\n')
  const blob = new Blob([csv], { type: 'text/csv' })
  const url  = URL.createObjectURL(blob)
  const a    = document.createElement('a')
  a.href = url; a.download = filename; a.click()
  URL.revokeObjectURL(url)
}

// ── shared components ─────────────────────────────────────────────────────────
function SummaryCard({ icon, label, value, sub, color = 'blue' }) {
  const palette = {
    blue:   'from-blue-500/10   to-blue-500/5   border-blue-500/20   text-blue-600',
    green:  'from-emerald-500/10 to-emerald-500/5 border-emerald-500/20 text-emerald-600',
    amber:  'from-amber-500/10  to-amber-500/5  border-amber-500/20  text-amber-600',
    purple: 'from-purple-500/10 to-purple-500/5 border-purple-500/20 text-purple-600',
  }
  return (
    <div className={`rounded-xl border bg-gradient-to-br p-4 ${palette[color]}`}>
      <div className="flex items-start justify-between">
        <div>
          <p className="text-xs font-medium text-neutral-500 uppercase tracking-wider">{label}</p>
          <p className="text-2xl font-bold text-neutral-800 mt-0.5">{value}</p>
          {sub && <p className="text-xs text-neutral-400 mt-0.5">{sub}</p>}
        </div>
        <div className="opacity-80">{icon}</div>
      </div>
    </div>
  )
}

function WeatherBanner({ weather, holiday }) {
  if (!weather) return null
  const mult   = weather.weather_multiplier ?? 1.0
  const adjPct = Math.round((1 - mult) * 100)
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-xl border border-blue-100 bg-blue-50/60 px-4 py-3 text-sm">
      <span className="flex items-center gap-1.5 font-medium text-neutral-700">
        {WEATHER_ICONS[weather.weather_icon ?? 'clear']}
        {weather.weather_condition ?? 'Clear'}
        {weather.temp_c != null && <span className="text-neutral-400">· {weather.temp_c}°C</span>}
      </span>
      {mult !== 1.0 && (
        <span className="rounded-full bg-blue-100 px-2 py-0.5 text-xs text-blue-700 font-medium">
          -{adjPct}% footfall adjustment applied
        </span>
      )}
      {holiday && (
        <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs text-amber-700 font-medium">
          {holiday} detected — toggle below to override
        </span>
      )}
    </div>
  )
}

function DummyBanner() {
  return (
    <div className="flex items-center gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
      <AlertTriangle size={15} className="flex-shrink-0" />
      <span>Model files missing — showing dummy predictions. Add lgb_model.pkl / lgb_lo.pkl / lgb_hi.pkl to backend/models/.</span>
    </div>
  )
}

function RedirectBanner({ message }) {
  if (!message) return null
  return (
    <div className="flex items-center gap-2 rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-3 text-sm text-indigo-800">
      <Info size={15} className="flex-shrink-0" />
      <span>{message}</span>
    </div>
  )
}

// ── HOURLY VIEW components ─────────────────────────────────────────────────────
function HourlyChart({ hours }) {
  const data = hours.map(h => ({
    label:    h.hour_label,
    footfall: h.adjusted_footfall,
    lo:       h.ci_lower,
    hi:       h.ci_upper,
    tellers:  h.recommended_tellers,
    color:    colorHex(h.queue_status),
  }))

  return (
    <ResponsiveContainer width="100%" height={280}>
      <BarChart data={data} margin={{ top: 10, right: 24, left: 0, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
        <XAxis dataKey="label" tick={{ fontSize: 12 }} />
        <YAxis yAxisId="left" tick={{ fontSize: 12 }}
          label={{ value: 'Visitors', angle: -90, position: 'insideLeft', style: { fontSize: 11 } }} />
        <YAxis yAxisId="right" orientation="right" tick={{ fontSize: 12 }}
          label={{ value: 'Tellers', angle: 90, position: 'insideRight', style: { fontSize: 11 } }} />
        <Tooltip
          content={({ active, payload, label }) => {
            if (!active || !payload?.length) return null
            const d = payload[0]?.payload
            return (
              <div className="rounded-lg border border-neutral-200 bg-white p-3 shadow-lg text-xs space-y-1">
                <p className="font-semibold text-neutral-700">{label}</p>
                <p>Footfall: <b>{d?.footfall}</b></p>
                <p className="text-neutral-400">80% CI: {d?.lo}–{d?.hi}</p>
                <p>Tellers: <b>{d?.tellers}</b></p>
              </div>
            )
          }}
        />
        <Bar yAxisId="left" dataKey="footfall" name="Footfall" radius={[4,4,0,0]}>
          {data.map((d, i) => <Cell key={i} fill={d.color} fillOpacity={0.75} />)}
        </Bar>
        <Line yAxisId="right" type="monotone" dataKey="tellers" name="Tellers"
          stroke="#6366f1" strokeWidth={2} dot={{ r: 4, fill: '#6366f1' }} />
      </BarChart>
    </ResponsiveContainer>
  )
}

function TellerTimeline({ hours }) {
  return (
    <div className="space-y-2">
      <p className="text-xs font-medium text-neutral-500 uppercase tracking-wide">Teller Deployment Plan</p>
      <div className="flex flex-wrap gap-2">
        {hours.map(h => {
          const sc = STATUS_COLORS[h.queue_status] ?? STATUS_COLORS.low
          return (
            <div key={h.hour}
              className={`flex flex-col items-center rounded-lg border px-3 py-2 min-w-[60px] ${sc.bg} ${sc.border}`}
            >
              <span className="text-[10px] text-neutral-500">{h.hour_label}</span>
              <span className={`text-xl font-bold ${sc.text}`}>{h.recommended_tellers}</span>
              <span className={`text-[9px] ${sc.text} opacity-70`}>{h.queue_status}</span>
            </div>
          )
        })}
      </div>
      <p className="text-[11px] text-neutral-400">Screenshot this to share with your supervisor.</p>
    </div>
  )
}

function HourlyTable({ hours }) {
  return (
    <div className="overflow-x-auto rounded-xl border border-neutral-200">
      <table className="w-full text-sm">
        <thead className="bg-neutral-50 border-b border-neutral-200">
          <tr>
            {['Hour','Footfall','80% CI','Weather','Adj%','Tellers','Worst','Wait','ρ','Status'].map(h => (
              <th key={h} className="px-3 py-2.5 text-left text-xs font-semibold text-neutral-500 uppercase tracking-wide whitespace-nowrap">{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {hours.map(h => {
            const sc     = STATUS_COLORS[h.queue_status] ?? STATUS_COLORS.low
            const adjPct = Math.round((1 - h.final_multiplier) * 100)
            return (
              <tr key={h.hour}
                className={`border-t border-neutral-100 hover:bg-neutral-50 cursor-help transition-colors ${sc.bg}`}
                title={h.multiplier_breakdown}
              >
                <td className="px-3 py-2 font-mono font-medium text-neutral-700">{h.hour_label}</td>
                <td className="px-3 py-2 font-semibold">{h.adjusted_footfall}</td>
                <td className="px-3 py-2 text-neutral-500 text-xs">{h.ci_lower}–{h.ci_upper}</td>
                <td className="px-3 py-2">
                  <span className="flex items-center gap-1">
                    {WEATHER_ICONS[h.weather_icon] ?? WEATHER_ICONS.clear}
                    <span className="text-xs text-neutral-500">{h.weather_condition}</span>
                  </span>
                </td>
                <td className="px-3 py-2 text-xs text-neutral-500">{adjPct === 0 ? '—' : `-${adjPct}%`}</td>
                <td className="px-3 py-2 font-semibold text-neutral-800">{h.recommended_tellers}</td>
                <td className="px-3 py-2 text-neutral-500">{h.tellers_worst_case}</td>
                <td className="px-3 py-2 text-neutral-500">{h.expected_wait_minutes} min</td>
                <td className="px-3 py-2 font-mono text-xs text-neutral-600">{h.traffic_intensity?.toFixed(2) ?? '—'}</td>
                <td className="px-3 py-2">
                  <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium border ${sc.bg} ${sc.text} ${sc.border}`}>
                    <span className={`w-1.5 h-1.5 rounded-full ${sc.dot}`} />
                    {h.queue_status}
                  </span>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

// ── DAILY VIEW components ──────────────────────────────────────────────────────
function MonthlyChart({ days }) {
  const data = days.map(d => ({
    label:    String(d.day_of_month),
    date:     d.date,
    day:      d.day_short,
    footfall: d.total_footfall,
    errorY:   [
      Math.max(0, d.total_footfall - d.ci_lower),
      Math.max(0, d.ci_upper - d.total_footfall),
    ],
    color:      dayBarColor(d),
    opacity:    d.is_holiday ? 0.45 : 0.78,
    notes:      d.notes,
    is_friday:  d.is_friday,
    is_holiday: d.is_holiday,
    is_ramadan: d.is_ramadan,
    holiday_name: d.holiday_name,
  }))

  return (
    <ResponsiveContainer width="100%" height={300}>
      <BarChart data={data} margin={{ top: 16, right: 16, left: 0, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
        <XAxis dataKey="label" tick={{ fontSize: 10 }} interval={0} tickLine={false} />
        <YAxis tick={{ fontSize: 12 }} />
        <Tooltip
          content={({ active, payload }) => {
            if (!active || !payload?.length) return null
            const d = payload[0]?.payload
            const ciLo = d.footfall - (d.errorY?.[0] ?? 0)
            const ciHi = d.footfall + (d.errorY?.[1] ?? 0)
            return (
              <div className="rounded-lg border border-neutral-200 bg-white p-3 shadow-lg text-xs space-y-1 max-w-[200px]">
                <p className="font-semibold text-neutral-700">{d?.date} ({d?.day})</p>
                <p>Total footfall: <b>{d?.footfall?.toLocaleString()}</b></p>
                <p className="text-neutral-400">80% CI: {ciLo}–{ciHi}</p>
                {d?.notes && <p className="text-amber-600 font-medium">{d?.notes}</p>}
              </div>
            )
          }}
        />
        <Bar dataKey="footfall" name="Footfall" radius={[3,3,0,0]}>
          {data.map((d, i) => <Cell key={i} fill={d.color} fillOpacity={d.opacity} />)}
          <ErrorBar dataKey="errorY" width={3} strokeWidth={1.5} stroke="#94a3b8" />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  )
}

function MonthlyTable({ days }) {
  return (
    <div className="overflow-x-auto rounded-xl border border-neutral-200">
      <table className="w-full text-sm">
        <thead className="bg-neutral-50 border-b border-neutral-200">
          <tr>
            {['Date','Day','Total Footfall','80% CI','Peak Hour','Max Tellers','Avg Wait','Notes'].map(h => (
              <th key={h} className="px-3 py-2.5 text-left text-xs font-semibold text-neutral-500 uppercase tracking-wide whitespace-nowrap">{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {days.map(d => (
            <tr key={d.date}
              className={`border-t border-neutral-100 hover:bg-neutral-50 transition-colors
                ${d.is_holiday ? 'bg-red-50' : d.is_ramadan ? 'bg-purple-50' : d.is_friday ? 'bg-amber-50' : ''}`}
            >
              <td className="px-3 py-2 font-mono text-xs text-neutral-600">{d.date}</td>
              <td className="px-3 py-2 font-medium">
                {d.day_name}
                {d.is_friday && <span className="ml-1 text-[11px]">🕌</span>}
              </td>
              <td className="px-3 py-2 font-semibold">{d.total_footfall.toLocaleString()}</td>
              <td className="px-3 py-2 text-xs text-neutral-400">{d.ci_lower}–{d.ci_upper}</td>
              <td className="px-3 py-2">{d.peak_hour}</td>
              <td className="px-3 py-2 font-semibold">{d.max_tellers_needed}</td>
              <td className="px-3 py-2">{d.avg_wait_minutes} min</td>
              <td className="px-3 py-2 text-xs text-neutral-500">{d.notes || '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

// ── WEEKLY VIEW components ─────────────────────────────────────────────────────
function WeekChart({ days }) {
  const data = days.map(d => ({
    label:    d.day_name.slice(0, 3),
    date:     d.date,
    footfall: d.total_footfall,
    lo:       d.ci_lower,
    hi:       d.ci_upper,
    friday:   d.is_friday,
    holiday:  d.is_holiday,
  }))

  return (
    <ResponsiveContainer width="100%" height={240}>
      <BarChart data={data} margin={{ top: 10, right: 16, left: 0, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
        <XAxis dataKey="label" tick={{ fontSize: 12 }} />
        <YAxis tick={{ fontSize: 12 }} />
        <Tooltip
          content={({ active, payload, label }) => {
            if (!active || !payload?.length) return null
            const d = payload[0]?.payload
            return (
              <div className="rounded-lg border border-neutral-200 bg-white p-3 shadow-lg text-xs space-y-1">
                <p className="font-semibold">{d?.date} ({label})</p>
                <p>Total footfall: <b>{d?.footfall}</b></p>
                <p className="text-neutral-400">CI: {d?.lo}–{d?.hi}</p>
                {d?.friday  && <p className="text-amber-600">Juma prayer dip 12–1 PM</p>}
                {d?.holiday && <p className="text-red-600">Public holiday</p>}
              </div>
            )
          }}
        />
        <Bar dataKey="footfall" name="Footfall" radius={[4,4,0,0]}>
          {data.map((d, i) => (
            <Cell key={i}
              fill={d.holiday ? '#ef4444' : d.friday ? '#f59e0b' : '#3b82f6'}
              fillOpacity={0.75}
            />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  )
}

function WeekTable({ days }) {
  return (
    <div className="overflow-x-auto rounded-xl border border-neutral-200">
      <table className="w-full text-sm">
        <thead className="bg-neutral-50 border-b border-neutral-200">
          <tr>
            {['Date','Day','Footfall','CI','Peak Hour','Peak','Tellers','Wait','Weather'].map(h => (
              <th key={h} className="px-3 py-2.5 text-left text-xs font-semibold text-neutral-500 uppercase tracking-wide whitespace-nowrap">{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {days.map(d => (
            <tr key={d.date}
              className={`border-t border-neutral-100 hover:bg-neutral-50 transition-colors
                ${d.is_holiday ? 'bg-red-50' : d.is_friday ? 'bg-amber-50' : ''}`}
            >
              <td className="px-3 py-2 font-mono text-xs text-neutral-600">{d.date}</td>
              <td className="px-3 py-2 font-medium">
                {d.day_name}
                {d.is_friday  && <span className="ml-1 text-[10px] text-amber-600 font-normal">Juma</span>}
                {d.is_holiday && <span className="ml-1 text-[10px] text-red-600 font-normal">Holiday</span>}
              </td>
              <td className="px-3 py-2 font-semibold">{d.total_footfall}</td>
              <td className="px-3 py-2 text-xs text-neutral-400">{d.ci_lower}–{d.ci_upper}</td>
              <td className="px-3 py-2">{d.peak_hour}</td>
              <td className="px-3 py-2">{d.peak_footfall}</td>
              <td className="px-3 py-2 font-semibold">{d.max_tellers_needed}</td>
              <td className="px-3 py-2">{d.avg_wait_minutes} min</td>
              <td className="px-3 py-2 text-xs text-neutral-500">{d.weather_summary}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function WeeklyHeatmap({ heatmap }) {
  const { hours, day_labels, teller_counts, status_colors } = heatmap
  const hourLabels = hours.map(h => `${h % 12 || 12}${h < 12 ? 'AM' : 'PM'}`)

  return (
    <div className="overflow-x-auto rounded-xl border border-neutral-200">
      <table className="w-full text-xs border-collapse">
        <thead>
          <tr>
            <th className="px-2 py-2 text-neutral-400 font-medium text-left bg-neutral-50 border-b border-neutral-200 whitespace-nowrap">Hour</th>
            {day_labels.map((d, i) => (
              <th key={i} className="px-2 py-2 text-neutral-600 font-semibold bg-neutral-50 border-b border-neutral-200 text-center whitespace-nowrap min-w-[80px]">{d}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {hours.map((hour, ri) => (
            <tr key={hour} className="border-t border-neutral-100">
              <td className="px-2 py-2 font-mono font-medium text-neutral-500 bg-neutral-50 border-r border-neutral-200 whitespace-nowrap">{hourLabels[ri]}</td>
              {day_labels.map((_, ci) => {
                const count = teller_counts[ri]?.[ci] ?? 0
                const color = status_colors[ri]?.[ci] ?? 'low'
                const sc    = STATUS_COLORS[color] ?? STATUS_COLORS.low
                return (
                  <td key={ci} className={`text-center py-2 px-1 ${sc.bg}`}>
                    <span className={`inline-block rounded-md px-2 py-1 font-bold text-sm ${sc.text} border ${sc.border}`}>
                      {count}
                    </span>
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <div className="flex items-center gap-4 px-3 py-2 bg-neutral-50 border-t border-neutral-200">
        {Object.entries(STATUS_COLORS).map(([k, v]) => (
          <span key={k} className="flex items-center gap-1 text-xs text-neutral-500">
            <span className={`w-2 h-2 rounded-sm ${v.bg} border ${v.border}`} />
            {k}
          </span>
        ))}
        <span className="text-xs text-neutral-400 ml-auto">Numbers = tellers required</span>
      </div>
    </div>
  )
}

// ── API error banner ──────────────────────────────────────────────────────────
function ApiErrorBanner({ message }) {
  if (!message) return null
  return (
    <div className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
      <AlertTriangle size={15} className="flex-shrink-0 mt-0.5" />
      <div>
        <p className="font-semibold">Prediction failed</p>
        <p className="text-xs mt-0.5 text-red-600">{message}</p>
      </div>
    </div>
  )
}

// ── main page ──────────────────────────────────────────────────────────────────
export default function ForecastPage() {
  const { user, isBranchManager } = useAuth()

  // Current PKT state (computed once on mount; stable for the session)
  const todayPKT    = getTodayPKT()
  const currentHour = getPKTHour()

  // ── form state ───────────────────────────────────────────────────────────
  const [branch,     setBranch]     = useState('')
  const [selDate,    setSelDate]    = useState(todayPKT)
  const [selMonth,   setSelMonth]   = useState(getCurrentMonthPKT())
  const [isHoliday,  setIsHoliday]  = useState(false)
  const [activeView, setActiveView] = useState('hourly')  // 'hourly' | 'daily' | 'weekly'

  // ── result state ─────────────────────────────────────────────────────────
  const [result,      setResult]      = useState(null)
  const [redirectMsg, setRedirectMsg] = useState(null)
  const [usedDate,    setUsedDate]    = useState(null)   // actual date API used
  const [apiError,    setApiError]    = useState(null)   // persistent error banner

  // ── Bug 1 fix: auto-fill branch city for Branch Managers ─────────────────
  // GET /api/branches/ already returns only the BM's own branch (RBAC-filtered).
  const { data: bmBranches = [] } = useQuery({
    queryKey:  ['bm-branch-city', user?.branch_id],
    queryFn:   branchApi.listBranches,
    enabled:   !!isBranchManager,
    staleTime: 300_000,
  })

  useEffect(() => {
    if (isBranchManager && bmBranches.length > 0 && !branch) {
      const city = bmBranches[0]?.city
      if (city) setBranch(city)
    }
  }, [isBranchManager, bmBranches])

  // Derive branch synchronously so button is enabled on the same render bmBranches arrives
  // (the useEffect above updates state one cycle later; this covers that gap)
  const effectiveBranch = (isBranchManager && !branch && bmBranches.length > 0)
    ? (bmBranches[0]?.city ?? '')
    : branch

  const mutation = useMutation({
    mutationFn: (payload) => predictApi.predictFootfall(payload),
    onSuccess: (data) => {
      setResult(data)
      setApiError(null)
      setRedirectMsg(data.redirect_message ?? null)
      setUsedDate(data.date)
      if (data.holiday_detected && data.holiday_detected !== 'Ramadan' && !isHoliday) {
        setIsHoliday(true)
      }
    },
    onError: (err) => {
      const msg = err.response?.data?.detail || err.message || 'Prediction failed. Check the backend logs.'
      setApiError(msg)
      toast.error(msg)
    },
  })

  const handleGenerate = () => {
    const b = effectiveBranch
    if (!b) { toast.error('Select a branch city'); return }

    if (activeView === 'daily') {
      mutation.mutate({ branch: b, month: selMonth, view: 'month' })
      return
    }

    if (activeView === 'weekly') {
      mutation.mutate({ branch: b, date: selDate, is_holiday: isHoliday, view: 'week' })
      return
    }

    // Hourly: redirect to tomorrow when outside banking hours (< 9 AM or >= 5 PM)
    // Backend does the same check, but doing it here avoids one round-trip.
    const outsideBankingHours = currentHour >= BANKING_END_HR || currentHour < 9
    const effectiveDate = (selDate === todayPKT && outsideBankingHours)
      ? addDays(selDate, 1)
      : selDate
    mutation.mutate({ branch: b, date: effectiveDate, is_holiday: isHoliday, view: 'day' })
  }

  // Always show the full 9-hour banking window (9 AM – 5 PM).
  // We never filter out past hours — the planner shows the complete day plan.
  const visibleHours = useMemo(() => result?.hours ?? [], [result])

  // Recalculate summary from visible hours (subset may be smaller on today)
  const hourlySummary = useMemo(() => {
    if (!visibleHours.length) return null
    const total   = visibleHours.reduce((s, h) => s + h.adjusted_footfall, 0)
    const peak    = visibleHours.reduce((m, h) => h.adjusted_footfall > m.adjusted_footfall ? h : m, visibleHours[0])
    const maxTel  = Math.max(...visibleHours.map(h => h.recommended_tellers))
    const avgWait = +(visibleHours.reduce((s, h) => s + h.expected_wait_minutes, 0) / visibleHours.length).toFixed(1)
    return { total_footfall: total, peak_hour: peak.hour_label, peak_footfall: peak.adjusted_footfall, max_tellers_needed: maxTel, avg_wait_minutes: avgWait }
  }, [visibleHours])

  // Weekly summary stats (computed outside JSX)
  const weeklySummary = useMemo(() => {
    const wd = result?.weekly_days
    if (!wd?.length) return null
    const busiest   = wd.reduce((m, d) => d.total_footfall > m.total_footfall ? d : m, wd[0])
    const weekTotal = wd.reduce((s, d) => s + d.total_footfall, 0)
    const maxTel    = Math.max(...wd.map(d => d.max_tellers_needed))
    const avgDaily  = Math.round(weekTotal / wd.length)
    return { busiest, weekTotal, maxTel, avgDaily }
  }, [result])

  // ── CSV download ──────────────────────────────────────────────────────────
  const DL_LABELS = {
    hourly: 'Download Hourly Plan (CSV)',
    daily:  'Download Monthly Report (CSV)',
    weekly: 'Download Weekly Plan (CSV)',
  }

  const handleDownload = () => {
    if (activeView === 'hourly' && visibleHours.length) {
      downloadCSV(
        `staffing_${branch}_${usedDate ?? selDate}.csv`,
        ['Hour','Footfall','CI Lower','CI Upper','Weather','Adj%','Tellers','Worst Case','Wait (min)','ρ (Traffic Intensity)','Status'],
        visibleHours.map(h => [
          h.hour_label, h.adjusted_footfall, h.ci_lower, h.ci_upper,
          h.weather_condition, Math.round((1 - h.final_multiplier) * 100) + '%',
          h.recommended_tellers, h.tellers_worst_case, h.expected_wait_minutes,
          h.traffic_intensity?.toFixed(3) ?? '', h.queue_status,
        ]),
      )
    } else if (activeView === 'daily' && result?.monthly_days) {
      downloadCSV(
        `monthly_staffing_${branch}_${selMonth}.csv`,
        ['Date','Day','Total Footfall','CI Lower','CI Upper','Peak Hour','Max Tellers','Avg Wait (min)','Notes'],
        result.monthly_days.map(d => [
          d.date, d.day_name, d.total_footfall, d.ci_lower, d.ci_upper,
          d.peak_hour, d.max_tellers_needed, d.avg_wait_minutes, d.notes,
        ]),
      )
    } else if (activeView === 'weekly' && result?.weekly_days) {
      downloadCSV(
        `weekly_staffing_${branch}_${selDate}.csv`,
        ['Date','Day','Total Footfall','CI Lower','CI Upper','Peak Hour','Peak Footfall','Max Tellers','Avg Wait','Weather'],
        result.weekly_days.map(d => [
          d.date, d.day_name, d.total_footfall, d.ci_lower, d.ci_upper,
          d.peak_hour, d.peak_footfall, d.max_tellers_needed, d.avg_wait_minutes, d.weather_summary,
        ]),
      )
    }
  }

  const isLoading   = mutation.isPending
  const weatherFirst = result?.hours?.[0] ?? null

  // ── render ────────────────────────────────────────────────────────────────
  return (
    <div className="space-y-5 pb-10">

      {/* Header */}
      <div>
        <h1 className="text-xl font-bold text-neutral-900">Staffing Planner</h1>
        <p className="text-sm text-neutral-400 mt-0.5">
          LightGBM · R²=0.918 · MAE=2.5 · 80% CI · Banking hours 9 AM–5 PM PKT
        </p>
      </div>

      {/* View tabs */}
      <div className="flex rounded-xl border border-neutral-200 overflow-hidden w-fit">
        {[
          { id: 'hourly', label: 'Hourly'  },
          { id: 'daily',  label: 'Daily'   },
          { id: 'weekly', label: 'Weekly'  },
        ].map(v => (
          <button
            key={v.id}
            onClick={() => {
              setActiveView(v.id)
              setResult(null)
              setRedirectMsg(null)
              setApiError(null)
              // Hourly view is locked to today/tomorrow — reset if an out-of-range date is set
              if (v.id === 'hourly') {
                const tomorrow = addDays(todayPKT, 1)
                if (selDate < todayPKT || selDate > tomorrow) setSelDate(todayPKT)
              }
            }}
            className={`px-5 py-2 text-sm font-medium transition-colors ${
              activeView === v.id
                ? 'bg-blue-500 text-white'
                : 'text-neutral-600 hover:bg-neutral-50'
            }`}
          >
            {v.label}
          </button>
        ))}
      </div>

      {/* Input panel */}
      <div className="card">
        <div className="flex flex-wrap gap-4 items-end">

          {/* Branch — locked for Branch Managers, free-select for others */}
          {isBranchManager ? (
            <div className="flex-1 min-w-44">
              <label className="label">Branch City</label>
              <p className="input bg-neutral-50 text-neutral-600 cursor-not-allowed flex items-center gap-2">
                {effectiveBranch
                  ? <><span className="w-2 h-2 rounded-full bg-teal-500 inline-block" />{effectiveBranch}</>
                  : <span className="text-neutral-400 text-xs">Loading branch…</span>
                }
              </p>
            </div>
          ) : (
            <div className="flex-1 min-w-44">
              <label className="label">Branch City</label>
              <select
                value={branch}
                onChange={e => { setBranch(e.target.value); setResult(null); setApiError(null) }}
                className="input"
              >
                <option value="">— Select city —</option>
                {BRANCHES.map(b => <option key={b} value={b}>{b}</option>)}
              </select>
            </div>
          )}

          {/* Date picker — hourly view locked to today/tomorrow; weekly uses free range */}
          {activeView !== 'daily' && (
            <div>
              <label className="label">Date</label>
              <input
                type="date"
                value={selDate}
                onChange={e => { setSelDate(e.target.value); setResult(null) }}
                className="input"
                min={activeView === 'hourly' ? todayPKT : '2025-01-01'}
                max={activeView === 'hourly' ? addDays(todayPKT, 1) : '2027-12-31'}
              />
              {activeView === 'hourly' && (
                <p className="text-[10px] text-neutral-400 mt-0.5">Fixed window: 9 AM – 5 PM PKT</p>
              )}
            </div>
          )}

          {/* Month picker — daily view */}
          {activeView === 'daily' && (
            <div>
              <label className="label">Month</label>
              <input
                type="month"
                value={selMonth}
                onChange={e => { setSelMonth(e.target.value); setResult(null) }}
                className="input"
                min="2025-01"
                max="2027-12"
              />
            </div>
          )}

          {/* Holiday toggle — hourly & weekly views */}
          {activeView !== 'daily' && (
            <div className="flex items-center gap-2 pb-1.5">
              <label className="relative inline-flex items-center cursor-pointer">
                <input type="checkbox" className="sr-only peer"
                  checked={isHoliday} onChange={e => setIsHoliday(e.target.checked)} />
                <div className="w-10 h-5 bg-neutral-200 peer-focus:ring-2 peer-focus:ring-blue-300 rounded-full peer peer-checked:after:translate-x-5 peer-checked:bg-blue-500 after:content-[''] after:absolute after:top-0.5 after:left-0.5 after:bg-white after:rounded-full after:h-4 after:w-4 after:transition-all" />
                <span className="ml-2 text-sm text-neutral-600">Holiday</span>
              </label>
            </div>
          )}

          {/* Generate button */}
          <button
            onClick={handleGenerate}
            disabled={isLoading || !effectiveBranch}
            className="btn-primary flex items-center gap-2 h-9 px-5"
          >
            {isLoading
              ? <><Loader2 size={15} className="animate-spin" /> Generating…</>
              : <><TrendingUp size={15} /> Generate Forecast</>
            }
          </button>
        </div>
      </div>

      {/* Persistent API error — shown even when result is null */}
      {apiError && !isLoading && <ApiErrorBanner message={apiError} />}

      {/* Results */}
      {result && (
        <>
          {result.using_dummy && <DummyBanner />}
          {redirectMsg        && <RedirectBanner message={redirectMsg} />}

          {/* ═══ HOURLY VIEW ═══ */}
          {activeView === 'hourly' && result.hours && (
            <>
              <WeatherBanner weather={weatherFirst} holiday={result.holiday_detected} />

              {/* Summary cards */}
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                <SummaryCard
                  icon={<Calendar   size={22} className="text-blue-500"   />}
                  label="Peak Hour"    value={hourlySummary?.peak_hour ?? '—'}
                  sub={`${hourlySummary?.peak_footfall} visitors`}           color="blue"
                />
                <SummaryCard
                  icon={<Users      size={22} className="text-emerald-500" />}
                  label="Daily Total"  value={hourlySummary?.total_footfall ?? '—'}
                  sub="banking hours 9 AM–5 PM"                              color="green"
                />
                <SummaryCard
                  icon={<TrendingUp size={22} className="text-purple-500"  />}
                  label="Max Tellers"  value={hourlySummary?.max_tellers_needed ?? '—'}
                  sub="peak hour staffing"                                    color="purple"
                />
                <SummaryCard
                  icon={<Clock      size={22} className="text-amber-500"   />}
                  label="Avg Wait"     value={`${hourlySummary?.avg_wait_minutes ?? '—'} min`}
                  sub="across shown hours"                                    color="amber"
                />
              </div>

              {/* Chart + timeline */}
              <div className="card space-y-5">
                <div className="flex items-center justify-between">
                  <div>
                    <h2 className="font-semibold text-neutral-800">Hourly Forecast — {branch}</h2>
                    <p className="text-xs text-neutral-400 mt-0.5">
                      {usedDate ?? selDate} · bars = footfall · line = tellers · banking hours 9 AM–5 PM
                    </p>
                  </div>
                  <button onClick={handleDownload} className="btn-secondary flex items-center gap-1.5 text-xs">
                    <Download size={13} /> {DL_LABELS.hourly}
                  </button>
                </div>
                <HourlyChart hours={visibleHours} />
                <TellerTimeline hours={visibleHours} />
              </div>

              {/* Hourly table */}
              <div className="card space-y-3">
                <h2 className="font-semibold text-neutral-800">Hourly Breakdown</h2>
                <p className="text-xs text-neutral-400">Hover any row to see full multiplier breakdown</p>
                <HourlyTable hours={visibleHours} />
              </div>
            </>
          )}

          {/* ═══ DAILY VIEW ═══ */}
          {activeView === 'daily' && result.monthly_days && (
            <>
              {/* Summary cards */}
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                <SummaryCard
                  icon={<TrendingUp size={22} className="text-amber-500"  />}
                  label="Busiest Day"
                  value={fmtShortDate(result.monthly_summary?.busiest_day)}
                  sub={`${result.monthly_summary?.busiest_footfall?.toLocaleString()} visitors`}
                  color="amber"
                />
                <SummaryCard
                  icon={<Users      size={22} className="text-blue-500"   />}
                  label="Monthly Total"
                  value={result.monthly_summary?.total_footfall?.toLocaleString() ?? '—'}
                  sub={result.monthly_summary?.month_label ?? ''}
                  color="blue"
                />
                <SummaryCard
                  icon={<Calendar   size={22} className="text-green-500"  />}
                  label="Avg Daily"
                  value={result.monthly_summary?.avg_daily_footfall ?? '—'}
                  sub="visitors per day"
                  color="green"
                />
                <SummaryCard
                  icon={<Clock      size={22} className="text-purple-500" />}
                  label="Most Tellers"
                  value={result.monthly_summary?.max_tellers_needed ?? '—'}
                  sub="max needed any day"
                  color="purple"
                />
              </div>

              {/* Monthly chart */}
              <div className="card space-y-4">
                <div className="flex items-center justify-between">
                  <div>
                    <h2 className="font-semibold text-neutral-800">
                      Daily Footfall — {branch} — {result.monthly_summary?.month_label}
                    </h2>
                    <div className="flex flex-wrap items-center gap-4 mt-1 text-xs text-neutral-400">
                      <span className="flex items-center gap-1"><span className="inline-block w-3 h-3 rounded-sm bg-blue-400/75"   /> Normal</span>
                      <span className="flex items-center gap-1"><span className="inline-block w-3 h-3 rounded-sm bg-amber-400/75"  /> Friday</span>
                      <span className="flex items-center gap-1"><span className="inline-block w-3 h-3 rounded-sm bg-purple-400/75" /> Ramadan</span>
                      <span className="flex items-center gap-1"><span className="inline-block w-3 h-3 rounded-sm bg-red-400/50"    /> Holiday</span>
                      <span className="text-neutral-300">·</span>
                      <span>Error bars = 80% CI</span>
                    </div>
                  </div>
                  <button onClick={handleDownload} className="btn-secondary flex items-center gap-1.5 text-xs">
                    <Download size={13} /> {DL_LABELS.daily}
                  </button>
                </div>
                <MonthlyChart days={result.monthly_days} />
              </div>

              {/* Monthly table */}
              <div className="card space-y-3">
                <h2 className="font-semibold text-neutral-800">
                  Daily Breakdown — {result.monthly_summary?.month_label}
                </h2>
                <MonthlyTable days={result.monthly_days} />
              </div>
            </>
          )}

          {/* ═══ WEEKLY VIEW ═══ */}
          {activeView === 'weekly' && result.weekly_days && (
            <>
              {/* Summary cards */}
              {weeklySummary && (
                <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                  <SummaryCard
                    icon={<TrendingUp size={22} className="text-amber-500"  />}
                    label="Busiest Day"
                    value={weeklySummary.busiest.day_name.slice(0,3)}
                    sub={`${weeklySummary.busiest.total_footfall} visitors`}
                    color="amber"
                  />
                  <SummaryCard
                    icon={<Users      size={22} className="text-blue-500"   />}
                    label="Week Total"
                    value={weeklySummary.weekTotal.toLocaleString()}
                    sub="7 days"
                    color="blue"
                  />
                  <SummaryCard
                    icon={<Calendar   size={22} className="text-purple-500" />}
                    label="Max Tellers"
                    value={weeklySummary.maxTel}
                    sub="busiest hour"
                    color="purple"
                  />
                  <SummaryCard
                    icon={<Clock      size={22} className="text-green-500"  />}
                    label="Avg Daily"
                    value={weeklySummary.avgDaily.toLocaleString()}
                    sub="visitors per day"
                    color="green"
                  />
                </div>
              )}

              {/* Week chart */}
              <div className="card space-y-4">
                <div className="flex items-center justify-between">
                  <div>
                    <h2 className="font-semibold text-neutral-800">7-Day Footfall Forecast — {branch}</h2>
                    <div className="flex items-center gap-4 mt-1 text-xs text-neutral-400">
                      <span className="flex items-center gap-1"><span className="inline-block w-3 h-3 rounded-sm bg-blue-400/75"  /> Normal</span>
                      <span className="flex items-center gap-1"><span className="inline-block w-3 h-3 rounded-sm bg-amber-400/75" /> Friday</span>
                      <span className="flex items-center gap-1"><span className="inline-block w-3 h-3 rounded-sm bg-red-400/75"   /> Holiday</span>
                    </div>
                  </div>
                  <button onClick={handleDownload} className="btn-secondary flex items-center gap-1.5 text-xs">
                    <Download size={13} /> {DL_LABELS.weekly}
                  </button>
                </div>
                <WeekChart days={result.weekly_days} />
              </div>

              {/* Week table */}
              <div className="card space-y-3">
                <h2 className="font-semibold text-neutral-800">Weekly Summary</h2>
                <WeekTable days={result.weekly_days} />
              </div>

              {/* Staffing heatmap */}
              {result.weekly_heatmap && (
                <div className="card space-y-3">
                  <div>
                    <h2 className="font-semibold text-neutral-800">Weekly Staffing Heatmap</h2>
                    <p className="text-xs text-neutral-400 mt-0.5">
                      Tellers required per hour per day — 9 AM to 5 PM banking hours only.
                    </p>
                  </div>
                  <WeeklyHeatmap heatmap={result.weekly_heatmap} />
                </div>
              )}
            </>
          )}
        </>
      )}

      {/* Empty state — only when no result, no error, not loading */}
      {!result && !isLoading && !apiError && (
        <div className="card flex flex-col items-center justify-center py-20 text-neutral-400 space-y-3">
          <TrendingUp size={40} className="opacity-20" />
          <p className="text-sm">
            {isBranchManager && !effectiveBranch
              ? 'Loading your branch…'
              : <>
                  {activeView === 'daily' ? 'Select a month' : 'Select a date'}, then click{' '}
                  <b className="text-neutral-600">Generate Forecast</b>
                </>
            }
          </p>
        </div>
      )}

    </div>
  )
}
