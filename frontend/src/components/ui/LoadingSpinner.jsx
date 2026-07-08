import PropTypes from 'prop-types'
import clsx from 'clsx'

export default function LoadingSpinner({ size, className, label }) {
  const sizeClasses = {
    sm: 'w-4 h-4 border-2',
    md: 'w-8 h-8 border-2',
    lg: 'w-12 h-12 border-[3px]',
    xl: 'w-16 h-16 border-4',
  }

  return (
    <div className={clsx('flex flex-col items-center justify-center gap-3', className)}>
      <div
        className={clsx(
          'rounded-full border-vault-600 border-t-neon animate-spin',
          sizeClasses[size] || sizeClasses.md,
        )}
      />
      {label && <p className="font-mono text-[11px] tracking-widest uppercase text-vault-400">{label}</p>}
    </div>
  )
}

LoadingSpinner.propTypes = {
  size:      PropTypes.oneOf(['sm', 'md', 'lg', 'xl']),
  className: PropTypes.string,
  label:     PropTypes.string,
}

LoadingSpinner.defaultProps = {
  size:      'md',
  className: '',
  label:     undefined,
}
