import PropTypes from 'prop-types'
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
  ReferenceLine,
} from 'recharts'

const CustomTooltip = ({ active, payload, label }) => {
  if (!active || !payload?.length) return null
  const d = payload[0]?.payload
  return (
    <div className="bg-white border border-neutral-200 rounded-lg shadow-lg p-3 text-sm">
      <p className="font-medium text-neutral-800 mb-1">{label}</p>
      <p className="text-neutral-600">
        Utilization: <span className="font-semibold">{d?.utilization_pct?.toFixed(1)}%</span>
      </p>
      <p className="text-neutral-500">
        Tellers active: {d?.tellers_active} · Staff: {d?.staff_on_duty}
      </p>
      <p className="text-neutral-500">
        Visitors/teller: {d?.visitors_per_teller?.toFixed(1)}
      </p>
    </div>
  )
}

function getBarColor(pct) {
  if (pct >= 90) return '#dc2626'
  if (pct >= 70) return '#f97316'
  if (pct >= 40) return '#1d6443'
  return '#57b886'
}

export default function StaffUtilizationChart({ data, height }) {
  const chartData = data.map((d) => ({
    ...d,
    name: d.branch_name?.length > 14 ? d.branch_name.slice(0, 13) + '…' : d.branch_name,
  }))

  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={chartData} margin={{ top: 5, right: 10, left: 0, bottom: 40 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
        <XAxis
          dataKey="name"
          tick={{ fontSize: 10, fill: '#94a3b8' }}
          tickLine={false}
          axisLine={false}
          angle={-35}
          textAnchor="end"
          interval={0}
        />
        <YAxis
          domain={[0, 100]}
          tickFormatter={(v) => `${v}%`}
          tick={{ fontSize: 11, fill: '#94a3b8' }}
          tickLine={false}
          axisLine={false}
          width={40}
        />
        <Tooltip content={<CustomTooltip />} />
        <ReferenceLine y={80} stroke="#f97316" strokeDasharray="4 4" strokeWidth={1} />
        <Bar dataKey="utilization_pct" name="Utilization %" radius={[4, 4, 0, 0]}>
          {chartData.map((entry, index) => (
            <Cell key={`cell-${index}`} fill={getBarColor(entry.utilization_pct)} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  )
}

StaffUtilizationChart.propTypes = {
  data: PropTypes.arrayOf(PropTypes.object).isRequired,
  height: PropTypes.number,
}

StaffUtilizationChart.defaultProps = {
  height: 260,
}
