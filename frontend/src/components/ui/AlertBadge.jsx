import PropTypes from 'prop-types'
import clsx from 'clsx'
import { AlertTriangle, AlertCircle, Info, XCircle } from 'lucide-react'

const SEVERITY_CONFIG = {
  LOW:      { color: '#3b82f6', icon: Info,          dot: '#3b82f6' },
  MEDIUM:   { color: '#f59e0b', icon: AlertCircle,   dot: '#f59e0b' },
  HIGH:     { color: '#f97316', icon: AlertTriangle,  dot: '#f97316' },
  CRITICAL: { color: '#ef4444', icon: XCircle,        dot: '#ef4444' },
}

export default function AlertBadge({ severity, message, branchName, alertType, timestamp }) {
  const config = SEVERITY_CONFIG[severity] || SEVERITY_CONFIG.MEDIUM
  const Icon   = config.icon

  return (
    <div
      className="flex items-start gap-3 p-3 rounded-lg"
      style={{
        background: `${config.color}10`,
        border: `1px solid ${config.color}30`,
      }}
    >
      <span
        className="w-1.5 h-1.5 rounded-full mt-1.5 flex-shrink-0"
        style={{ background: config.color, boxShadow: `0 0 6px ${config.color}` }}
      />
      <div className="flex-1 min-w-0">
        <div className="flex items-start gap-2">
          <Icon size={13} style={{ color: config.color }} className="mt-0.5 flex-shrink-0" />
          <div>
            <p className="text-xs font-medium leading-tight" style={{ color: config.color }}>
              {message}
            </p>
            {branchName && (
              <p className="text-[11px] mt-0.5 text-vault-400">
                {branchName}
                {alertType && ` · ${alertType.replace(/_/g, ' ')}`}
              </p>
            )}
            {timestamp && (
              <p className="font-mono text-[10px] mt-0.5 text-vault-500">
                {new Date(timestamp).toLocaleTimeString()}
              </p>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}

AlertBadge.propTypes = {
  severity:  PropTypes.oneOf(['LOW', 'MEDIUM', 'HIGH', 'CRITICAL']).isRequired,
  message:   PropTypes.string.isRequired,
  branchName: PropTypes.string,
  alertType:  PropTypes.string,
  timestamp:  PropTypes.oneOfType([PropTypes.string, PropTypes.instanceOf(Date)]),
}

AlertBadge.defaultProps = {
  branchName: undefined,
  alertType:  undefined,
  timestamp:  undefined,
}
