/** @type {import('tailwindcss').Config} */
export default {
  content: [
    './index.html',
    './src/**/*.{js,jsx,ts,tsx}',
  ],
  theme: {
    extend: {
      fontFamily: {
        sans:    ['Plus Jakarta Sans', 'system-ui', 'sans-serif'],
        display: ['Syne', 'sans-serif'],
        mono:    ['Space Mono', 'monospace'],
      },
      colors: {
        primary: {
          50:  '#f0faf4',
          100: '#dcf4e5',
          200: '#bbe8cd',
          300: '#8dd4ae',
          400: '#57b886',
          500: '#349d68',
          600: '#237d52',
          700: '#1d6443',
          800: '#1a5038',
          900: '#2D6A4F',
          950: '#0d3322',
        },
        accent: {
          50:  '#fdfaee',
          100: '#f9f0cc',
          200: '#f3de95',
          300: '#ecc757',
          400: '#e5b030',
          500: '#B8860B',
          600: '#9e6f09',
          700: '#7f540b',
          800: '#6a4310',
          900: '#5a3812',
          950: '#341e06',
        },
        neutral: {
          50:  '#f8fafc',
          100: '#f1f5f9',
          200: '#e2e8f0',
          300: '#cbd5e1',
          400: '#94a3b8',
          500: '#64748b',
          600: '#475569',
          700: '#334155',
          800: '#1e293b',
          900: '#0f172a',
          950: '#020617',
        },
        vault: {
          950: '#071509',
          900: '#0e2318',
          800: '#142e1f',
          700: '#1a3d28',
          600: '#214d32',
          500: '#2a6040',
          400: '#347a50',
          300: '#3f9462',
        },
        neon: '#00e87a',
      },
      backgroundImage: {
        'grid-vault': `
          linear-gradient(rgba(0,232,122,0.04) 1px, transparent 1px),
          linear-gradient(90deg, rgba(0,232,122,0.04) 1px, transparent 1px)
        `,
      },
      backgroundSize: {
        'grid-48': '48px 48px',
      },
      animation: {
        'glow-pulse':   'glowPulse 3s ease-in-out infinite',
        'scan':         'scan 2s linear infinite',
        'slide-up':     'slideUp 0.6s cubic-bezier(0.22,1,0.36,1) both',
        'fade-in':      'fadeIn 0.5s ease both',
        'orbit':        'orbit 8s linear infinite',
        'data-flicker': 'dataFlicker 4s ease-in-out infinite',
        'ping-slow':    'ping 2.5s cubic-bezier(0,0,0.2,1) infinite',
      },
      keyframes: {
        glowPulse: {
          '0%,100%': { boxShadow: '0 0 12px rgba(0,232,122,0.15), 0 0 32px rgba(0,232,122,0.05)' },
          '50%':     { boxShadow: '0 0 24px rgba(0,232,122,0.35), 0 0 64px rgba(0,232,122,0.12)' },
        },
        scan: {
          '0%':   { transform: 'translateX(-100%)' },
          '100%': { transform: 'translateX(400%)' },
        },
        slideUp: {
          from: { opacity: '0', transform: 'translateY(24px)' },
          to:   { opacity: '1', transform: 'translateY(0)' },
        },
        fadeIn: {
          from: { opacity: '0' },
          to:   { opacity: '1' },
        },
        orbit: {
          from: { transform: 'rotate(0deg)' },
          to:   { transform: 'rotate(360deg)' },
        },
        dataFlicker: {
          '0%,100%': { opacity: '1' },
          '45%':     { opacity: '1' },
          '50%':     { opacity: '0.7' },
          '55%':     { opacity: '1' },
        },
      },
      boxShadow: {
        'neon-sm': '0 0 8px rgba(0,232,122,0.3)',
        'neon':    '0 0 20px rgba(0,232,122,0.2), 0 0 60px rgba(0,232,122,0.08)',
        'neon-lg': '0 0 40px rgba(0,232,122,0.25), 0 0 100px rgba(0,232,122,0.1)',
        'vault':   '0 8px 48px rgba(0,0,0,0.6), inset 0 1px 0 rgba(0,232,122,0.06)',
        'vault-lg':'0 24px 80px rgba(0,0,0,0.7), inset 0 1px 0 rgba(0,232,122,0.08)',
      },
    },
  },
  plugins: [],
}
