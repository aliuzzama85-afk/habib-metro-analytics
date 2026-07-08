import { useState } from 'react'
import { Bell, ChevronDown, LogOut, Terminal, Eye } from 'lucide-react'
import { useLocation, useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import useAuth from '../../hooks/useAuth'
import useDashboardStore from '../../store/dashboardStore'
import useThemeStore, { getRoleAccent } from '../../store/themeStore'
import { branchApi } from '../../api/branchApi'
import { dashboardApi } from '../../api/dashboardApi'

const PAGE_TITLES = {
  '/dashboard': 'Dashboard',
  '/forecasts': 'Footfall Forecasting',
  '/analytics': 'Branch Analytics',
  '/regional':  'Regional Dashboard',
  '/executive': 'Executive Overview',
  '/branches':  'Branch Management',
  '/admin':     'Administration',
  '/audit':     'Audit Logs',
}

const PAGE_CODES = {
  '/dashboard': 'SYS::DASH',
  '/forecasts': 'SYS::FCST',
  '/analytics': 'SYS::ANLT',
  '/regional':  'SYS::RGNL',
  '/executive': 'SYS::EXEC',
  '/branches':  'SYS::BRNCH',
  '/admin':     'SYS::ADMN',
  '/audit':     'SYS::AUDT',
}

const ROLE_LABELS = {
  ADMIN:               'ADMIN',
  EXECUTIVE:           'EXECUTIVE',
  REGIONAL_SUPERVISOR: 'REG. SUPERVISOR',
  BRANCH_MANAGER:      'BRANCH MANAGER',
  ANALYST:             'ANALYST',
}

export default function Topbar() {
  const { user, logout } = useAuth()
  const navigate  = useNavigate()
  const location  = useLocation()
  const [menuOpen, setMenuOpen] = useState(false)
  const { selectedBranch, setSelectedBranch } = useDashboardStore()
  const { colorblind, toggleColorblind } = useThemeStore()

  const pageTitle = PAGE_TITLES[location.pathname] || 'Dashboard'
  const pageCode  = PAGE_CODES[location.pathname]  || 'SYS::VIEW'

  const role      = user?.role || 'ANALYST'
  const accentColor = getRoleAccent(role, colorblind)
  const roleInfo  = { color: accentColor, label: ROLE_LABELS[role] || role }

  const { data: branches = [] } = useQuery({
    queryKey: ['branches'],
    queryFn: branchApi.listBranches,
    staleTime: 300_000,
  })

  const { data: liveAlerts = [] } = useQuery({
    queryKey: ['alerts'],
    queryFn: dashboardApi.getAlerts,
    refetchInterval: 60_000,
  })

  const alertCount = liveAlerts.length

  const initials = user?.full_name
    ? user.full_name.split(' ').map(w => w[0]).join('').slice(0, 2).toUpperCase()
    : '??'

  const handleLogout = async () => {
    setMenuOpen(false)
    await logout()
    navigate('/login')
  }

  return (
    <header className="relative h-14 flex-shrink-0 flex items-center justify-between px-5 z-30">
      {/* Glass background */}
      <div className="absolute inset-0 bg-vault-900/80 backdrop-blur-xl border-b border-neon-dim" />
      {/* Scan line */}
      <div
        className="absolute bottom-0 left-0 right-0 h-px"
        style={{ background: `linear-gradient(90deg, transparent 0%, ${roleInfo.color}50 50%, transparent 100%)` }}
      />

      <div className="relative flex items-center gap-4 z-10 min-w-0">
        {/* Page identifier */}
        <div className="flex items-center gap-2">
          <Terminal size={13} style={{ color: roleInfo.color }} className="flex-shrink-0" />
          <span
            className="font-mono text-[10px] tracking-[0.2em] uppercase hidden sm:inline"
            style={{ color: `${roleInfo.color}80` }}
          >
            {pageCode}
          </span>
        </div>

        <div className="w-px h-4 bg-vault-600" />

        <h1 className="font-display font-semibold text-sm tracking-wide text-vault-100 truncate">
          {pageTitle}
        </h1>

        {/* Role pill */}
        {user?.role && (
          <div
            className="hidden md:flex items-center gap-1.5 px-2 py-0.5 rounded-md"
            style={{
              background: `${roleInfo.color}12`,
              border: `1px solid ${roleInfo.color}30`,
            }}
          >
            <span
              className="w-1 h-1 rounded-full"
              style={{ background: roleInfo.color, boxShadow: `0 0 4px ${roleInfo.color}` }}
            />
            <span
              className="font-mono text-[9px] tracking-widest uppercase"
              style={{ color: roleInfo.color }}
            >
              {roleInfo.label}
              {user.region && ` · ${user.region}`}
            </span>
          </div>
        )}
      </div>

      {/* Right controls */}
      <div className="relative flex items-center gap-2 z-10">

        {/* Branch selector — analytics page only */}
        {location.pathname === '/analytics' && branches.length > 0 && (
          <select
            value={selectedBranch?.id || ''}
            onChange={e => {
              const b = branches.find(br => br.id === e.target.value) || null
              setSelectedBranch(b)
            }}
            className="input text-xs py-1.5 min-w-36 max-w-48"
          >
            <option value="">All Branches</option>
            {branches.map(b => (
              <option key={b.id} value={b.id}>{b.code} — {b.name}</option>
            ))}
          </select>
        )}

        {/* Colorblind mode toggle — HCI accessibility control */}
        <button
          onClick={toggleColorblind}
          title={colorblind ? 'Disable colorblind mode' : 'Enable colorblind mode (deuteranopia/protanopia safe)'}
          className="flex items-center gap-1.5 px-2 py-1 rounded-md transition-all duration-150"
          style={colorblind ? {
            background: 'rgba(75,159,255,0.15)',
            border: '1px solid rgba(75,159,255,0.4)',
          } : {
            background: 'rgba(35,125,82,0.08)',
            border: '1px solid rgba(35,125,82,0.2)',
          }}
        >
          <Eye size={12} style={{ color: colorblind ? '#4B9FFF' : 'rgba(160,200,176,0.6)' }} />
          <span
            className="font-mono text-[9px] tracking-widest uppercase hidden sm:inline"
            style={{ color: colorblind ? '#4B9FFF' : 'rgba(160,200,176,0.5)' }}
          >
            {colorblind ? 'CB ON' : 'A11Y'}
          </span>
        </button>

        {/* Live pulse */}
        <div
          className="flex items-center gap-1.5 px-2 py-1 rounded-md"
          style={{
            background: colorblind ? 'rgba(75,159,255,0.06)' : 'rgba(0,232,122,0.06)',
            border: colorblind ? '1px solid rgba(75,159,255,0.12)' : '1px solid rgba(0,232,122,0.12)',
          }}
        >
          <span className="relative flex h-1.5 w-1.5">
            <span
              className="animate-ping absolute inline-flex h-full w-full rounded-full opacity-60"
              style={{ background: colorblind ? '#4B9FFF' : '#00e87a' }}
            />
            <span
              className="relative inline-flex rounded-full h-1.5 w-1.5"
              style={{ background: colorblind ? '#4B9FFF' : '#00e87a' }}
            />
          </span>
          <span
            className="font-mono text-[9px] tracking-widest uppercase hidden sm:inline"
            style={{ color: colorblind ? '#4B9FFF' : '#00e87a' }}
          >Live</span>
        </div>

        {/* Alert bell */}
        <button className="relative p-2 rounded-lg text-vault-400 hover:text-vault-100 transition-colors" style={{ border: '1px solid rgba(35,125,82,0.15)' }}>
          <Bell size={15} />
          {alertCount > 0 && (
            <span className="absolute top-0.5 right-0.5 w-3.5 h-3.5 bg-red-500 text-white text-[8px] rounded-full flex items-center justify-center font-mono font-bold">
              {alertCount > 9 ? '9+' : alertCount}
            </span>
          )}
        </button>

        {/* User menu */}
        <div className="relative">
          <button
            onClick={() => setMenuOpen(o => !o)}
            className="flex items-center gap-2 px-2.5 py-1.5 rounded-lg transition-all duration-150 text-vault-300 hover:text-vault-100"
            style={{ border: `1px solid ${roleInfo.color}20` }}
            onMouseEnter={e => e.currentTarget.style.borderColor = `${roleInfo.color}40`}
            onMouseLeave={e => e.currentTarget.style.borderColor = `${roleInfo.color}20`}
          >
            <div
              className="w-6 h-6 rounded-full flex items-center justify-center text-[10px] font-mono font-bold flex-shrink-0"
              style={{ background: `${roleInfo.color}20`, color: roleInfo.color, border: `1px solid ${roleInfo.color}40` }}
            >
              {initials}
            </div>
            <span className="text-xs font-medium hidden sm:inline max-w-24 truncate">
              {user?.full_name?.split(' ')[0]}
            </span>
            <ChevronDown size={12} className="text-vault-500 flex-shrink-0" />
          </button>

          {menuOpen && (
            <>
              {/* Backdrop */}
              <div className="fixed inset-0 z-40" onClick={() => setMenuOpen(false)} />
              <div
                className="absolute right-0 top-full mt-2 w-56 rounded-lg py-1 z-50"
                style={{
                  background: 'rgba(4,18,10,0.97)',
                  backdropFilter: 'blur(20px)',
                  border: '1px solid rgba(35,125,82,0.25)',
                  boxShadow: '0 16px 48px rgba(0,0,0,0.6)',
                }}
              >
                <div className="px-4 py-3 border-b border-vault-600">
                  <div className="flex items-center gap-2 mb-1">
                    <div
                      className="w-7 h-7 rounded-full flex items-center justify-center text-[11px] font-mono font-bold"
                      style={{ background: `${roleInfo.color}20`, color: roleInfo.color, border: `1px solid ${roleInfo.color}40` }}
                    >
                      {initials}
                    </div>
                    <div className="min-w-0">
                      <p className="text-xs font-medium text-vault-100 truncate">{user?.full_name}</p>
                      <p className="text-[10px] text-vault-400 truncate">{user?.email}</p>
                    </div>
                  </div>
                  <div
                    className="mt-2 px-2 py-0.5 rounded-md inline-flex items-center gap-1"
                    style={{ background: `${roleInfo.color}12`, border: `1px solid ${roleInfo.color}25` }}
                  >
                    <span className="w-1 h-1 rounded-full" style={{ background: roleInfo.color }} />
                    <span className="font-mono text-[9px] tracking-widest uppercase" style={{ color: roleInfo.color }}>
                      {roleInfo.label}
                    </span>
                  </div>
                </div>

                <button
                  onClick={handleLogout}
                  className="flex items-center gap-2 w-full px-4 py-2 text-xs text-vault-400 hover:text-red-400 hover:bg-red-500/08 transition-colors"
                >
                  <LogOut size={13} />
                  Sign out
                </button>
              </div>
            </>
          )}
        </div>

      </div>
    </header>
  )
}
