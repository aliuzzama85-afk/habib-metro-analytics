import { create } from 'zustand'
import { persist } from 'zustand/middleware'

const applyTheme = (colorblind) => {
  if (colorblind) {
    document.documentElement.setAttribute('data-cb', '1')
  } else {
    document.documentElement.removeAttribute('data-cb')
  }
}

const useThemeStore = create(
  persist(
    (set, get) => ({
      colorblind: false,
      toggleColorblind: () => {
        const next = !get().colorblind
        set({ colorblind: next })
        applyTheme(next)
      },
    }),
    {
      name: 'hma-theme',
      onRehydrateStorage: () => (state) => {
        if (state?.colorblind) applyTheme(true)
      },
    },
  ),
)

export default useThemeStore

// Normal palette (electric green)
export const ROLE_ACCENT_NORMAL = {
  ADMIN:               '#00e87a',
  EXECUTIVE:           '#f59e0b',
  REGIONAL_SUPERVISOR: '#a855f7',
  BRANCH_MANAGER:      '#3b82f6',
  ANALYST:             '#06b6d4',
}

// Colorblind-safe palette (blue-centric; safe for deuteranopia + protanopia)
export const ROLE_ACCENT_CB = {
  ADMIN:               '#4B9FFF',  // cornflower blue (replaces green — the main offender)
  EXECUTIVE:           '#FFD166',  // amber-yellow (universally safe)
  REGIONAL_SUPERVISOR: '#C084FC',  // violet (blue-dominant, fine for D/P)
  BRANCH_MANAGER:      '#60A5FA',  // sky blue (distinct from admin)
  ANALYST:             '#67E8F9',  // cyan (safe)
}

export const getRoleAccent = (role, colorblind) =>
  (colorblind ? ROLE_ACCENT_CB : ROLE_ACCENT_NORMAL)[role] || (colorblind ? '#4B9FFF' : '#00e87a')
