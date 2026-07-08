import PropTypes from 'prop-types'
import {
  ComposedChart,
  Line,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from 'recharts'

const CustomTooltip = ({ active, payload, label }) => {
  if (!active || !payload?.length) return null
  return (
    <div className="bg-white border border-neutral-200 rounded-lg shadow-lg p-3 text-sm min-w-44">
      <p className="font-medium text-neutral-700 mb-2">{label}</p>
      {payload.map((entry) =>
        entry.value != null && (
          <p key={entry.dataKey} className="flex justify-between gap-4" style={{ color: entry.color }}>
            <span>{entry.name}</span>
            <span className="font-semibold">{Math.round(entry.value).toLocaleString()}</span>
          </p>
        ),
      )}
    </div>
  )
}

/**
 * ForecastChart — single "Actual Footfall" line + single "Predicted Footfall" line
 * with a confidence band, joined at the data ceiling junction point.
 *
 * Expects `chartData` from GET /forecasts/{branch_id}/chart-data:
 *   [{date, actual, predicted, lower, upper}, ...]
 */
export default function ForecastChart({ chartData, height }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <ComposedChart data={chartData} margin={{ top: 5, right: 10, left: 0, bottom: 5 }}>
        <defs>
          <linearGradient id="ciGradient" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%"  stopColor="#1d6443" stopOpacity={0.18} />
            <stop offset="95%" stopColor="#1d6443" stopOpacity={0.02} />
          </linearGradient>
        </defs>

        <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
        <XAxis
          dataKey="date"
          tick={{ fontSize: 11, fill: '#94a3b8' }}
          tickLine={false}
          axisLine={false}
          interval="preserveStartEnd"
        />
        <YAxis
          tick={{ fontSize: 11, fill: '#94a3b8' }}
          tickLine={false}
          axisLine={false}
          width={42}
        />
        <Tooltip content={<CustomTooltip />} />
        <Legend wrapperStyle={{ fontSize: 12 }} />

        {/* Confidence band */}
        <Area
          type="monotone"
          dataKey="upper"
          stroke="none"
          fill="url(#ciGradient)"
          legendType="none"
          connectNulls
        />
        <Area
          type="monotone"
          dataKey="lower"
          stroke="none"
          fill="white"
          legendType="none"
          connectNulls
        />

        {/* Actual footfall (solid) */}
        <Line
          type="monotone"
          dataKey="actual"
          name="Actual Footfall"
          stroke="#0f172a"
          strokeWidth={2}
          dot={false}
          connectNulls
          activeDot={{ r: 4 }}
        />

        {/* Predicted footfall (dashed) */}
        <Line
          type="monotone"
          dataKey="predicted"
          name="Predicted Footfall"
          stroke="#1d6443"
          strokeWidth={2}
          strokeDasharray="6 3"
          dot={false}
          connectNulls
          activeDot={{ r: 4 }}
        />
      </ComposedChart>
    </ResponsiveContainer>
  )
}

ForecastChart.propTypes = {
  chartData: PropTypes.arrayOf(PropTypes.object),
  height: PropTypes.number,
}

ForecastChart.defaultProps = {
  chartData: [],
  height: 320,
}
