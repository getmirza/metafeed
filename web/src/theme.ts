import createCache from '@emotion/cache'
import { createTheme } from '@mui/material/styles'
import rtlPlugin from 'stylis-plugin-rtl'

export const rtlCache = createCache({ key: 'muirtl', stylisPlugins: [rtlPlugin] })

// Mirza design system: user-dashboard/DESIGN.md and src/theme/theme-config.js in the hub.
// Calm grey surfaces, one blue action accent, Estedad, 4px grid, 8px controls, 12px cards,
// divider borders instead of shadows, 150ms ease-out colour transitions only.
const ease = 'color 150ms ease-out, background-color 150ms ease-out, border-color 150ms ease-out, box-shadow 150ms ease-out'

export const theme = createTheme({
  direction: 'rtl',
  cssVariables: { colorSchemeSelector: 'media' },
  colorSchemes: {
    light: {
      palette: {
        primary: { lighter: '#D6E4FF', light: '#84A9FF', main: '#3366FF', dark: '#1939B7', contrastText: '#FFFFFF' },
        secondary: { light: '#94A3B8', main: '#475569', dark: '#334155', contrastText: '#FFFFFF' },
        info: { light: '#61F3F3', main: '#00B8D9', dark: '#006C9C' },
        success: { light: '#6EE7B7', main: '#059669', dark: '#047857' },
        warning: { light: '#FCD34D', main: '#D97706', dark: '#B45309' },
        error: { light: '#FCA5A5', main: '#DC2626', dark: '#B91C1C' },
        background: { default: '#F8FAFC', paper: '#FFFFFF' },
        text: { primary: '#1E293B', secondary: '#475569' },
        divider: 'rgba(100,116,139,0.2)',
      },
    },
    dark: {
      palette: {
        primary: { lighter: '#091A7A', light: '#84A9FF', main: '#84A9FF', dark: '#3366FF', contrastText: '#0F172A' },
        secondary: { light: '#CBD5E1', main: '#94A3B8', dark: '#64748B', contrastText: '#0F172A' },
        info: { light: '#61F3F3', main: '#61F3F3', dark: '#00B8D9' },
        success: { light: '#6EE7B7', main: '#6EE7B7', dark: '#059669' },
        warning: { light: '#FCD34D', main: '#FCD34D', dark: '#D97706' },
        error: { light: '#FCA5A5', main: '#FCA5A5', dark: '#DC2626' },
        background: { default: '#0F172A', paper: '#1E293B' },
        text: { primary: '#FFFFFF', secondary: '#94A3B8' },
        divider: 'rgba(100,116,139,0.2)',
      },
    },
  },
  shape: { borderRadius: 8 },
  typography: {
    fontFamily: "'Estedad Variable', Tahoma, sans-serif",
    h1: { fontSize: '1.125rem', lineHeight: '26px', fontWeight: 700 },
    h2: { fontSize: '1rem', lineHeight: '24px', fontWeight: 700 },
    body1: { fontSize: '0.875rem', lineHeight: '22px' },
    body2: { fontSize: '0.875rem', lineHeight: '22px' },
    caption: { fontSize: '0.75rem', lineHeight: '16px' },
    button: { fontSize: '0.875rem', lineHeight: '24px', fontWeight: 700, textTransform: 'none' },
  },
  components: {
    MuiCssBaseline: {
      styleOverrides: {
        '@media (prefers-reduced-motion: reduce)': { '*, *::before, *::after': { transition: 'none !important', animation: 'none !important' } },
      },
    },
    MuiButton: {
      defaultProps: { disableElevation: true },
      styleOverrides: { root: { borderRadius: 8, transition: ease } },
    },
    MuiIconButton: { styleOverrides: { root: { borderRadius: 8, transition: ease } } },
    MuiCard: {
      defaultProps: { elevation: 0, variant: 'outlined' },
      styleOverrides: { root: { borderRadius: 12 } },
    },
    MuiChip: { styleOverrides: { root: { borderRadius: 8, fontWeight: 600, transition: ease } } },
    MuiOutlinedInput: {
      styleOverrides: {
        root: { borderRadius: 8, transition: ease },
        input: { fontSize: 15, lineHeight: '24px', padding: '12px 16px', '@media (min-width:600px)': { fontSize: 16 } },
      },
    },
    MuiAlert: { styleOverrides: { root: { borderRadius: 8 } } },
  },
})

// The text of a story (summary, answer, rewrite) reads at 15/30, as in the Mirza app design.
export const readingText = { fontSize: 15, lineHeight: '30px' } as const

// The Mirza palette adds a `lighter` shade (soft tinted surfaces), as in the dashboard theme.
declare module '@mui/material/styles' {
  interface PaletteColor {
    lighter?: string
  }
  interface SimplePaletteColorOptions {
    lighter?: string
  }
}
