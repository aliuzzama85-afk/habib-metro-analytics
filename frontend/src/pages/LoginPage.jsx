import { useState, useEffect } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import { Eye, EyeOff, ArrowRight, Shield } from 'lucide-react'
import useAuthStore from '../store/authStore'
import useThemeStore from '../store/themeStore'

const DEMO_ROLES = [
  {
    label: 'Branch Manager',
    code: 'BM',
    email: 'bm.khi@habibmetro.com',
    password: 'Manager2025!',
    desc: 'KHI-001 · Karachi',
    color: '#3b82f6',
    glow: 'rgba(59,130,246,0.15)',
  },
  {
    label: 'Regional Manager',
    code: 'RM',
    email: 'rm.south@habibmetro.com',
    password: 'Regional2025!',
    desc: 'South Region',
    color: '#a855f7',
    glow: 'rgba(168,85,247,0.15)',
  },
  {
    label: 'Executive',
    code: 'EX',
    email: 'exec@habibmetro.com',
    password: 'Exec2025!',
    desc: 'Company-wide access',
    color: '#f59e0b',
    glow: 'rgba(245,158,11,0.15)',
  },
  {
    label: 'Administrator',
    code: 'AD',
    email: 'admin@habibmetro.com',
    password: 'Admin2025!',
    desc: 'Full system control',
    color: '#00e87a',
    glow: 'rgba(0,232,122,0.15)',
  },
]

const STATS = [
  { value: '25',  label: 'Branches' },
  { value: '5',   label: 'Regions' },
  { value: '2T+', label: 'PKR AUM' },
]

export default function LoginPage() {
  const navigate  = useNavigate()
  const location  = useLocation()
  const { login, isLoading } = useAuthStore()
  const { colorblind, toggleColorblind } = useThemeStore()

  const [email, setEmail]               = useState('')
  const [password, setPassword]         = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError]               = useState('')
  const [activeRole, setActiveRole]     = useState(null)
  const [mounted, setMounted]           = useState(false)

  const accent = colorblind ? '#4B9FFF' : '#00e87a'

  const from = location.state?.from?.pathname || '/dashboard'

  useEffect(() => {
    const t = setTimeout(() => setMounted(true), 80)
    return () => clearTimeout(t)
  }, [])

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    const result = await login(email, password)
    if (result.success) navigate(from, { replace: true })
    else setError(result.error || 'Authentication failed')
  }

  const quickLogin = async (role) => {
    setError('')
    setActiveRole(role.code)
    const result = await login(role.email, role.password)
    if (result.success) navigate(from, { replace: true })
    else { setError(result.error || 'Login failed'); setActiveRole(null) }
  }

  return (
    <div style={{
      minHeight: '100vh',
      background: colorblind ? '#05101a' : '#0e2318',
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      overflow: 'hidden',
      position: 'relative',
      padding: '1.5rem',
    }}>
      {/* Colorblind toggle — fixed top-right, accessible before login */}
      <button
        onClick={toggleColorblind}
        title={colorblind ? 'Disable colorblind mode' : 'Enable colorblind mode (deuteranopia / protanopia safe)'}
        style={{
          position: 'fixed',
          top: '1rem',
          right: '1rem',
          zIndex: 100,
          display: 'flex',
          alignItems: 'center',
          gap: '0.4rem',
          padding: '0.4rem 0.75rem',
          borderRadius: '999px',
          border: `1px solid ${colorblind ? 'rgba(75,159,255,0.4)' : 'rgba(35,125,82,0.3)'}`,
          background: colorblind ? 'rgba(75,159,255,0.12)' : 'rgba(0,232,122,0.07)',
          cursor: 'pointer',
          transition: 'all 0.2s',
        }}
      >
        <Eye size={12} color={colorblind ? '#4B9FFF' : 'rgba(160,200,176,0.7)'} />
        <span style={{
          fontFamily: 'Space Mono, monospace',
          fontSize: '0.6rem',
          letterSpacing: '0.12em',
          color: colorblind ? '#4B9FFF' : 'rgba(160,200,176,0.65)',
        }}>
          {colorblind ? 'CB MODE ON' : 'COLORBLIND MODE'}
        </span>
      </button>
      {/* Animated grid background */}
      <div style={{
        position: 'absolute', inset: 0,
        backgroundImage: `
          linear-gradient(${accent}22 1px, transparent 1px),
          linear-gradient(90deg, ${accent}22 1px, transparent 1px)
        `,
        backgroundSize: '52px 52px',
        animation: 'gridDrift 20s linear infinite',
      }} />

      {/* Radial glow — bottom left */}
      <div style={{
        position: 'absolute',
        bottom: '-15%', left: '-10%',
        width: '55vw', height: '55vw',
        borderRadius: '50%',
        background: `radial-gradient(circle, ${accent}22 0%, transparent 70%)`,
        pointerEvents: 'none',
      }} />
      {/* Radial glow — top right */}
      <div style={{
        position: 'absolute',
        top: '-20%', right: '-10%',
        width: '45vw', height: '45vw',
        borderRadius: '50%',
        background: `radial-gradient(circle, ${accent}10 0%, transparent 70%)`,
        pointerEvents: 'none',
      }} />

      {/* Main card */}
      <div style={{
        width: '100%', maxWidth: '920px',
        display: 'grid',
        gridTemplateColumns: '1fr 1.15fr',
        background: 'rgba(18, 48, 30, 0.82)',
        backdropFilter: 'blur(40px)',
        WebkitBackdropFilter: 'blur(40px)',
        border: `1px solid ${accent}38`,
        borderRadius: '20px',
        overflow: 'hidden',
        boxShadow: `0 32px 100px rgba(0,0,0,0.5), inset 0 1px 0 ${accent}12`,
        opacity: mounted ? 1 : 0,
        transform: mounted ? 'translateY(0)' : 'translateY(28px)',
        transition: 'opacity 0.7s cubic-bezier(0.22,1,0.36,1), transform 0.7s cubic-bezier(0.22,1,0.36,1)',
      }}>

        {/* ── LEFT PANEL ─────────────────────────────────────────────── */}
        <div style={{
          background: 'linear-gradient(160deg, rgba(22,58,38,0.95) 0%, rgba(14,35,22,0.98) 100%)',
          borderRight: `1px solid ${accent}25`,
          padding: '3rem 2.5rem',
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'space-between',
          position: 'relative',
          overflow: 'hidden',
        }}>
          {/* Decorative corner circuit lines */}
          <svg style={{ position: 'absolute', top: 0, right: 0, opacity: 0.12 }} width="160" height="160" viewBox="0 0 160 160">
            <path d="M160,0 L160,60 L100,60 L100,100 L60,100 L60,160" stroke="#00e87a" strokeWidth="1" fill="none"/>
            <circle cx="100" cy="60" r="3" fill="#00e87a"/>
            <circle cx="60" cy="100" r="3" fill="#00e87a"/>
          </svg>
          <svg style={{ position: 'absolute', bottom: 0, left: 0, opacity: 0.12 }} width="120" height="120" viewBox="0 0 120 120">
            <path d="M0,120 L0,60 L60,60 L60,20 L120,20" stroke="#00e87a" strokeWidth="1" fill="none"/>
            <circle cx="60" cy="60" r="3" fill="#00e87a"/>
          </svg>

          {/* Logo */}
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '1rem', marginBottom: '2rem' }}>
              <div style={{ position: 'relative', width: '52px', height: '52px' }}>
                <div style={{
                  position: 'absolute', inset: 0,
                  border: '2px solid rgba(0,232,122,0.3)',
                  borderRadius: '12px',
                  animation: 'borderGlow 3s ease-in-out infinite',
                }} />
                <div style={{
                  width: '100%', height: '100%',
                  background: 'linear-gradient(135deg, rgba(35,125,82,0.4) 0%, rgba(10,34,20,0.8) 100%)',
                  borderRadius: '12px',
                  display: 'flex', alignItems: 'center', justifyContent: 'center',
                }}>
                  <span style={{
                    fontFamily: 'Syne, sans-serif',
                    fontWeight: 800, fontSize: '1.1rem',
                    color: '#00e87a',
                    letterSpacing: '-0.02em',
                  }}>HM</span>
                </div>
              </div>
              <div>
                <div style={{
                  fontFamily: 'Syne, sans-serif',
                  fontWeight: 700, fontSize: '1rem',
                  color: '#e8faf2', letterSpacing: '0.04em',
                }}>HABIB METRO</div>
                <div style={{
                  fontFamily: 'Space Mono, monospace',
                  fontSize: '0.6rem', color: 'rgba(0,232,122,0.7)',
                  letterSpacing: '0.18em',
                }}>ANALYTICS PLATFORM</div>
              </div>
            </div>

            <div style={{ marginBottom: '2.5rem' }}>
              <h1 style={{
                fontFamily: 'Syne, sans-serif',
                fontWeight: 800,
                fontSize: '2.2rem',
                lineHeight: 1.1,
                color: '#e8faf2',
                margin: '0 0 0.75rem',
                letterSpacing: '-0.02em',
              }}>
                Branch Intelligence<br />
                <span style={{ color: '#00e87a' }}>Command Center</span>
              </h1>
              <p style={{
                fontFamily: 'Plus Jakarta Sans, sans-serif',
                fontSize: '0.85rem',
                color: 'rgba(160,200,176,0.7)',
                margin: 0,
                lineHeight: 1.6,
              }}>
                Real-time analytics, ML-powered forecasting,<br />
                and role-based intelligence across all branches.
              </p>
            </div>

            {/* Stats */}
            <div style={{ display: 'flex', gap: '0.75rem' }}>
              {STATS.map((s, i) => (
                <div key={i} style={{
                  flex: 1,
                  background: 'rgba(0,232,122,0.05)',
                  border: '1px solid rgba(0,232,122,0.12)',
                  borderRadius: '10px',
                  padding: '0.85rem 0.75rem',
                  textAlign: 'center',
                  animation: `slideUp 0.6s ${0.3 + i * 0.1}s cubic-bezier(0.22,1,0.36,1) both`,
                }}>
                  <div style={{
                    fontFamily: 'Space Mono, monospace',
                    fontWeight: 700, fontSize: '1.3rem',
                    color: '#00e87a',
                    animation: 'dataFlicker 5s ease-in-out infinite',
                    animationDelay: `${i * 1.2}s`,
                  }}>{s.value}</div>
                  <div style={{
                    fontFamily: 'Space Mono, monospace',
                    fontSize: '0.6rem',
                    color: 'rgba(160,200,176,0.5)',
                    letterSpacing: '0.1em',
                    marginTop: '0.2rem',
                  }}>{s.label.toUpperCase()}</div>
                </div>
              ))}
            </div>
          </div>

          {/* Footer */}
          <div style={{
            fontFamily: 'Space Mono, monospace',
            fontSize: '0.6rem',
            color: 'rgba(160,200,176,0.35)',
            letterSpacing: '0.06em',
          }}>
            IBA KARACHI · FYP 2025 · TEAM 26900 / 26941 / 27131
          </div>
        </div>

        {/* ── RIGHT PANEL ────────────────────────────────────────────── */}
        <div style={{ padding: '3rem 2.5rem', display: 'flex', flexDirection: 'column', gap: '1.75rem' }}>

          {/* Header */}
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', marginBottom: '0.4rem' }}>
              <Shield size={14} color="rgba(0,232,122,0.6)" />
              <span style={{
                fontFamily: 'Space Mono, monospace',
                fontSize: '0.6rem', color: 'rgba(0,232,122,0.6)',
                letterSpacing: '0.15em',
              }}>SECURE ACCESS PORTAL</span>
            </div>
            <h2 style={{
              fontFamily: 'Syne, sans-serif',
              fontWeight: 700, fontSize: '1.5rem',
              color: '#e8faf2', margin: 0,
            }}>Welcome back</h2>
          </div>

          {/* Neon divider */}
          <div style={{
            height: '1px',
            background: 'linear-gradient(90deg, rgba(0,232,122,0.3), rgba(0,232,122,0.05))',
          }} />

          {/* Quick role cards */}
          <div>
            <div style={{
              fontFamily: 'Space Mono, monospace',
              fontSize: '0.6rem', color: 'rgba(160,200,176,0.5)',
              letterSpacing: '0.12em', marginBottom: '0.75rem',
            }}>QUICK ACCESS — SELECT ROLE</div>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.6rem' }}>
              {DEMO_ROLES.map((role) => (
                <button
                  key={role.code}
                  onClick={() => quickLogin(role)}
                  disabled={isLoading}
                  style={{
                    background: activeRole === role.code
                      ? role.glow
                      : 'rgba(4,14,8,0.8)',
                    border: `1px solid ${activeRole === role.code ? role.color : 'rgba(35,125,82,0.2)'}`,
                    borderRadius: '10px',
                    padding: '0.75rem 0.9rem',
                    textAlign: 'left',
                    cursor: isLoading ? 'not-allowed' : 'pointer',
                    transition: 'all 0.2s',
                    opacity: isLoading && activeRole !== role.code ? 0.5 : 1,
                    position: 'relative',
                    overflow: 'hidden',
                  }}
                  onMouseEnter={e => {
                    if (!isLoading) {
                      e.currentTarget.style.background = role.glow
                      e.currentTarget.style.borderColor = role.color
                    }
                  }}
                  onMouseLeave={e => {
                    if (activeRole !== role.code) {
                      e.currentTarget.style.background = 'rgba(4,14,8,0.8)'
                      e.currentTarget.style.borderColor = 'rgba(35,125,82,0.2)'
                    }
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.3rem' }}>
                    <span style={{
                      fontFamily: 'Space Mono, monospace',
                      fontSize: '0.6rem', fontWeight: 700,
                      color: role.color,
                      background: `${role.color}18`,
                      padding: '0.1rem 0.45rem',
                      borderRadius: '4px',
                      letterSpacing: '0.06em',
                    }}>{role.code}</span>
                    <span style={{
                      fontFamily: 'Plus Jakarta Sans, sans-serif',
                      fontSize: '0.78rem', fontWeight: 600,
                      color: '#d4ede2',
                    }}>{role.label}</span>
                  </div>
                  <div style={{
                    fontFamily: 'Space Mono, monospace',
                    fontSize: '0.58rem', color: 'rgba(160,200,176,0.5)',
                    letterSpacing: '0.04em',
                  }}>{role.desc}</div>
                  {isLoading && activeRole === role.code && (
                    <div style={{
                      position: 'absolute', bottom: 0, left: 0, right: 0,
                      height: '2px',
                      background: `linear-gradient(90deg, transparent, ${role.color}, transparent)`,
                      animation: 'scan 1.2s linear infinite',
                    }} />
                  )}
                </button>
              ))}
            </div>
          </div>

          {/* Divider */}
          <div style={{ display: 'flex', alignItems: 'center', gap: '1rem' }}>
            <div style={{ flex: 1, height: '1px', background: 'rgba(35,125,82,0.15)' }} />
            <span style={{
              fontFamily: 'Space Mono, monospace',
              fontSize: '0.6rem', color: 'rgba(160,200,176,0.35)',
              letterSpacing: '0.1em',
            }}>OR SIGN IN MANUALLY</span>
            <div style={{ flex: 1, height: '1px', background: 'rgba(35,125,82,0.15)' }} />
          </div>

          {/* Error */}
          {error && (
            <div style={{
              background: 'rgba(239,68,68,0.08)',
              border: '1px solid rgba(239,68,68,0.25)',
              borderRadius: '8px',
              padding: '0.75rem 1rem',
              fontFamily: 'Space Mono, monospace',
              fontSize: '0.72rem',
              color: '#fca5a5',
            }}>{error}</div>
          )}

          {/* Form */}
          <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
            <div>
              <label className="label">Email address</label>
              <input
                type="email"
                value={email}
                onChange={e => setEmail(e.target.value)}
                className="input"
                placeholder="you@habibmetro.com"
                required
              />
            </div>

            <div>
              <label className="label">Password</label>
              <div style={{ position: 'relative' }}>
                <input
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={e => setPassword(e.target.value)}
                  className="input"
                  placeholder="••••••••"
                  style={{ paddingRight: '2.5rem' }}
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(s => !s)}
                  style={{
                    position: 'absolute', right: '0.75rem',
                    top: '50%', transform: 'translateY(-50%)',
                    background: 'none', border: 'none',
                    color: 'rgba(160,200,176,0.5)', cursor: 'pointer',
                    padding: 0,
                  }}
                >
                  {showPassword ? <EyeOff size={15} /> : <Eye size={15} />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={isLoading}
              className="btn-primary"
              style={{ width: '100%', padding: '0.75rem', fontSize: '0.85rem', marginTop: '0.25rem' }}
            >
              {isLoading ? (
                <span style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                  <span style={{
                    width: '14px', height: '14px',
                    border: '2px solid rgba(255,255,255,0.3)',
                    borderTopColor: '#fff',
                    borderRadius: '50%',
                    animation: 'orbit 0.7s linear infinite',
                    display: 'inline-block',
                  }} />
                  Authenticating…
                </span>
              ) : (
                <span style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                  Sign in <ArrowRight size={15} />
                </span>
              )}
            </button>
          </form>
        </div>
      </div>
    </div>
  )
}
