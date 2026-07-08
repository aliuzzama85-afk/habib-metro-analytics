import { useState } from 'react'
import { NavLink, useNavigate } from 'react-router-dom'
import {
  LayoutDashboard,
  TrendingUp,
  Building2,
  ShieldCheck,
  ClipboardList,
  LogOut,
  ChevronLeft,
  ChevronRight,
  BarChart3,
  PieChart,
  Globe,
  Briefcase,
  Users,
} from 'lucide-react'
import clsx from 'clsx'
import useAuth from '../../hooks/useAuth'
import useThemeStore, { getRoleAccent } from '../../store/themeStore'

const ROLE_LABELS = {
  ADMIN:               'Admin',
  EXECUTIVE:           'Executive',
  REGIONAL_SUPERVISOR: 'Regional Sup.',
  BRANCH_MANAGER:      'Branch Mgr',
  ANALYST:             'Analyst',
}

const NAV_ITEMS = [
  { to: '/dashboard', label: 'Dashboard',       icon: LayoutDashboard, roles: null },
  { to: '/forecasts', label: 'Staffing Planner',  icon: Users,           roles: null },
  { to: '/analytics', label: 'Branch Analytics', icon: PieChart,        roles: null },
  { to: '/regional',  label: 'Regional View',    icon: Globe,           roles: ['ADMIN','EXECUTIVE','REGIONAL_SUPERVISOR'] },
  { to: '/executive', label: 'Executive View',   icon: Briefcase,       roles: ['ADMIN','EXECUTIVE'] },
  { to: '/branches',  label: 'Branches',         icon: Building2,       roles: ['ADMIN','EXECUTIVE','REGIONAL_SUPERVISOR'] },
  { to: '/admin',     label: 'Admin Panel',      icon: ShieldCheck,     roles: ['ADMIN'] },
  { to: '/audit',     label: 'Audit Logs',       icon: ClipboardList,   roles: ['ADMIN'] },
]

export default function Sidebar() {
  const [collapsed, setCollapsed] = useState(false)
  const { user, logout } = useAuth()
  const navigate = useNavigate()

  const { colorblind } = useThemeStore()
  const role   = user?.role || 'ANALYST'
  const accent = getRoleAccent(role, colorblind)

  const visible = NAV_ITEMS.filter(item => !item.roles || item.roles.includes(role))

  const initials = user?.full_name
    ? user.full_name.split(' ').map(w => w[0]).join('').slice(0, 2).toUpperCase()
    : '??'

  const handleLogout = async () => {
    await logout()
    navigate('/login')
  }

  return (
    <aside
      style={{ '--accent': accent }}
      className={clsx(
        'flex flex-col h-full transition-all duration-300 ease-in-out flex-shrink-0 relative',
        collapsed ? 'w-16' : 'w-60',
      )}
    >
      {/* Background layers */}
      <div className="absolute inset-0 bg-vault-900" />
      <div
        className="absolute inset-0 bg-grid opacity-60"
        style={{ backgroundSize: '32px 32px' }}
      />
      {/* Right edge line */}
      <div
        className="absolute right-0 top-0 bottom-0 w-px"
        style={{ background: `linear-gradient(to bottom, transparent, ${accent}33, transparent)` }}
      />

      <div className="relative flex flex-col h-full z-10">

        {/* Logo */}
        <div className="px-3 py-5 mb-2">
          <div className={clsx('flex items-center', collapsed ? 'justify-center' : 'gap-3 px-1')}>
            <div
              className="flex-shrink-0 relative w-9 h-9 rounded-lg flex items-center justify-center"
              style={{
                background: `linear-gradient(135deg, ${accent}22, ${accent}08)`,
                border: `1px solid ${accent}44`,
                boxShadow: `0 0 16px ${accent}20`,
                animation: 'borderGlow 3s ease-in-out infinite',
              }}
            >
              <BarChart3 size={18} style={{ color: accent }} />
              {/* Corner accents */}
              <span className="absolute top-0.5 left-0.5 w-1.5 h-1.5 border-t border-l" style={{ borderColor: accent }} />
              <span className="absolute bottom-0.5 right-0.5 w-1.5 h-1.5 border-b border-r" style={{ borderColor: accent }} />
            </div>
            {!collapsed && (
              <div>
                <p className="font-display font-700 text-xs tracking-widest uppercase" style={{ color: accent }}>
                  Habib Metro
                </p>
                <p className="font-mono text-[10px] tracking-[0.15em] text-vault-300 uppercase">
                  Analytics
                </p>
              </div>
            )}
          </div>
        </div>

        {/* Divider */}
        <div className="mx-3 mb-3 h-px" style={{ background: `linear-gradient(90deg, transparent, ${accent}30, transparent)` }} />

        {/* Role pill */}
        {!collapsed && (
          <div className="mx-3 mb-4 px-2 py-1 rounded-md flex items-center gap-2" style={{ background: `${accent}10`, border: `1px solid ${accent}20` }}>
            <span className="w-1.5 h-1.5 rounded-full flex-shrink-0" style={{ background: accent, boxShadow: `0 0 6px ${accent}` }} />
            <span className="font-mono text-[10px] tracking-widest uppercase" style={{ color: accent }}>
              {ROLE_LABELS[role] || role}
            </span>
          </div>
        )}

        {/* Nav */}
        <nav className="flex-1 px-2 space-y-0.5 overflow-y-auto">
          {visible.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              title={collapsed ? label : undefined}
              className={({ isActive }) =>
                clsx(
                  'group relative flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm transition-all duration-150',
                  collapsed && 'justify-center px-0',
                  isActive
                    ? 'text-white'
                    : 'text-vault-300 hover:text-white',
                )
              }
              style={({ isActive }) => isActive ? {
                background: `linear-gradient(90deg, ${accent}18, ${accent}08)`,
                border: `1px solid ${accent}25`,
              } : {
                border: '1px solid transparent',
              }}
            >
              {({ isActive }) => (
                <>
                  {/* Active left bar */}
                  {isActive && (
                    <span
                      className="absolute left-0 top-1/2 -translate-y-1/2 w-0.5 h-4 rounded-r"
                      style={{ background: accent, boxShadow: `0 0 8px ${accent}` }}
                    />
                  )}
                  <Icon
                    size={16}
                    className="flex-shrink-0 transition-all duration-150"
                    style={{ color: isActive ? accent : undefined }}
                  />
                  {!collapsed && (
                    <span className="font-medium text-[13px] tracking-wide">{label}</span>
                  )}
                  {/* Hover glow */}
                  {!isActive && (
                    <span
                      className="absolute inset-0 rounded-lg opacity-0 group-hover:opacity-100 transition-opacity duration-150"
                      style={{ background: `${accent}06` }}
                    />
                  )}
                </>
              )}
            </NavLink>
          ))}
        </nav>

        {/* Divider */}
        <div className="mx-3 mt-3 mb-3 h-px" style={{ background: `linear-gradient(90deg, transparent, ${accent}20, transparent)` }} />

        {/* User section */}
        <div className="px-2 pb-2 space-y-1">
          {!collapsed && user && (
            <div className="px-3 py-2 rounded-lg" style={{ background: `${accent}08`, border: `1px solid ${accent}15` }}>
              <div className="flex items-center gap-2">
                <div
                  className="w-7 h-7 rounded-full flex items-center justify-center text-[11px] font-mono font-bold flex-shrink-0"
                  style={{ background: `${accent}20`, color: accent, border: `1px solid ${accent}40` }}
                >
                  {initials}
                </div>
                <div className="min-w-0">
                  <p className="text-xs font-medium text-vault-100 truncate">{user.full_name}</p>
                  <p className="text-[10px] text-vault-400 truncate">{user.email}</p>
                </div>
              </div>
            </div>
          )}

          {collapsed && user && (
            <div className="flex justify-center">
              <div
                className="w-8 h-8 rounded-full flex items-center justify-center text-[11px] font-mono font-bold"
                style={{ background: `${accent}20`, color: accent, border: `1px solid ${accent}40` }}
              >
                {initials}
              </div>
            </div>
          )}

          <button
            onClick={handleLogout}
            title={collapsed ? 'Sign out' : undefined}
            className={clsx(
              'group flex items-center gap-3 w-full px-3 py-2 rounded-lg text-[13px] transition-all duration-150',
              collapsed && 'justify-center',
              'text-vault-400 hover:text-red-400',
            )}
            style={{ border: '1px solid transparent' }}
            onMouseEnter={e => {
              e.currentTarget.style.background = 'rgba(239,68,68,0.08)'
              e.currentTarget.style.borderColor = 'rgba(239,68,68,0.2)'
            }}
            onMouseLeave={e => {
              e.currentTarget.style.background = 'transparent'
              e.currentTarget.style.borderColor = 'transparent'
            }}
          >
            <LogOut size={15} className="flex-shrink-0" />
            {!collapsed && <span>Sign out</span>}
          </button>
        </div>

        {/* Collapse toggle */}
        <div className="px-2 pb-3">
          <button
            onClick={() => setCollapsed(c => !c)}
            className="flex items-center justify-center w-full py-1.5 rounded-lg transition-all duration-150 text-vault-500 hover:text-vault-200"
            style={{ border: `1px solid ${accent}15` }}
            onMouseEnter={e => e.currentTarget.style.borderColor = `${accent}35`}
            onMouseLeave={e => e.currentTarget.style.borderColor = `${accent}15`}
          >
            {collapsed
              ? <ChevronRight size={13} />
              : <ChevronLeft size={13} />
            }
          </button>
        </div>

      </div>
    </aside>
  )
}
