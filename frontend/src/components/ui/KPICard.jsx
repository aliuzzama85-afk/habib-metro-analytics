import PropTypes from 'prop-types'
import clsx from 'clsx'
import { TrendingUp, TrendingDown, Minus } from 'lucide-react'

function KPICardSkeleton() {
  return (
    <div className="card animate-pulse">
      <div className="h-3 bg-vault-600 rounded w-2/3 mb-4" />
      <div className="h-8 bg-vault-600 rounded w-1/2 mb-2" />
      <div className="h-2 bg-vault-700 rounded w-1/3" />
    </div>
  )
}

export default function KPICard({ title, value, unit, change, icon: Icon, loading, iconColor }) {
  if (loading) return <KPICardSkeleton />

  const isPositive = change > 0
  const isNeutral  = change === 0

  return (
    <div className="card hover:border-neon-mid transition-colors duration-200">
      <div className="flex items-start justify-between mb-3">
        <p className="label">{title}</p>
        {Icon && (
          <div
            className="w-9 h-9 rounded-lg flex items-center justify-center flex-shrink-0"
            style={{
              background: iconColor ? `${iconColor}20` : 'rgba(0,232,122,0.1)',
              border: `1px solid ${iconColor ? `${iconColor}40` : 'rgba(0,232,122,0.2)'}`,
            }}
          >
            <Icon size={17} style={{ color: iconColor || '#00e87a' }} />
          </div>
        )}
      </div>

      <div className="flex items-end gap-2 mb-1">
        <p className="stat-num text-2xl">
          {typeof value === 'number' ? value.toLocaleString() : value}
        </p>
        {unit && <span className="text-xs text-vault-400 mb-0.5">{unit}</span>}
      </div>

      {change !== undefined && change !== null && (
        <div className="flex items-center gap-1 mt-2">
          {isNeutral ? (
            <Minus size={12} className="text-vault-500" />
          ) : isPositive ? (
            <TrendingUp size={12} className="text-neon" />
          ) : (
            <TrendingDown size={12} className="text-red-400" />
          )}
          <span
            className={clsx(
              'font-mono text-[10px]',
              isNeutral ? 'text-vault-500' : isPositive ? 'text-neon' : 'text-red-400',
            )}
          >
            {isNeutral ? 'No change' : `${isPositive ? '+' : ''}${change.toFixed(1)}% vs yesterday`}
          </span>
        </div>
      )}
    </div>
  )
}

KPICard.propTypes = {
  title:     PropTypes.string.isRequired,
  value:     PropTypes.oneOfType([PropTypes.number, PropTypes.string]),
  unit:      PropTypes.string,
  change:    PropTypes.number,
  icon:      PropTypes.elementType,
  loading:   PropTypes.bool,
  iconColor: PropTypes.string,
}

KPICard.defaultProps = {
  value:     '—',
  unit:      undefined,
  change:    undefined,
  icon:      undefined,
  loading:   false,
  iconColor: undefined,
}
