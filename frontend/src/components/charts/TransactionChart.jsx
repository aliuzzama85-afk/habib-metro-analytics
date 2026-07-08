import PropTypes from 'prop-types'
import {
  PieChart,
  Pie,
  Cell,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from 'recharts'

const COLORS = [
  '#1d6443', '#2d8a5e', '#349d68', '#57b886', '#8dd4ae',
  '#B8860B', '#e5b030', '#ecc757',
]

const CustomTooltip = ({ active, payload }) => {
  if (!active || !payload?.length) return null
  const item = payload[0]
  return (
    <div className="bg-white border border-neutral-200 rounded-lg shadow-lg p-3 text-sm">
      <p className="font-medium text-neutral-800">{item.name?.replace(/_/g, ' ')}</p>
      <p className="text-neutral-600">
        Count: <span className="font-semibold">{item.value?.toLocaleString()}</span>
      </p>
      <p className="text-neutral-600">
        Share: <span className="font-semibold">{item.payload?.percentage?.toFixed(1)}%</span>
      </p>
    </div>
  )
}

const renderCustomLabel = ({ cx, cy, midAngle, innerRadius, outerRadius, percentage }) => {
  if (percentage < 5) return null
  const RADIAN = Math.PI / 180
  const radius = innerRadius + (outerRadius - innerRadius) * 0.5
  const x = cx + radius * Math.cos(-midAngle * RADIAN)
  const y = cy + radius * Math.sin(-midAngle * RADIAN)
  return (
    <text x={x} y={y} fill="white" textAnchor="middle" dominantBaseline="central" fontSize={11} fontWeight="600">
      {`${percentage.toFixed(0)}%`}
    </text>
  )
}

export default function TransactionChart({ data, height }) {
  const chartData = data.map((d) => ({
    name: d.transaction_type?.replace(/_/g, ' '),
    value: d.count,
    percentage: d.percentage,
  }))

  return (
    <ResponsiveContainer width="100%" height={height}>
      <PieChart>
        <Pie
          data={chartData}
          cx="50%"
          cy="50%"
          outerRadius={80}
          dataKey="value"
          labelLine={false}
          label={renderCustomLabel}
        >
          {chartData.map((_, index) => (
            <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
          ))}
        </Pie>
        <Tooltip content={<CustomTooltip />} />
        <Legend
          wrapperStyle={{ fontSize: 11, paddingTop: 8 }}
          formatter={(value) => <span className="text-neutral-600">{value}</span>}
        />
      </PieChart>
    </ResponsiveContainer>
  )
}

TransactionChart.propTypes = {
  data: PropTypes.arrayOf(PropTypes.object).isRequired,
  height: PropTypes.number,
}

TransactionChart.defaultProps = {
  height: 260,
}
