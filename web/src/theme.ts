import createCache from '@emotion/cache'
import { alpha, createTheme } from '@mui/material/styles'
import rtlPlugin from 'stylis-plugin-rtl'

export const rtlCache = createCache({ key: 'muirtl', stylisPlugins: [rtlPlugin] })

// The five Mirza family colours (same as the app icons).
export const brand = {
  blue: '#075DF0',
  sky: '#049AFD',
  cyan: '#14C5E4',
  teal: '#09D0CB',
  mint: '#13D8B8',
  ink: '#0C1322',
  gradient: 'linear-gradient(90deg, #075DF0 0%, #049AFD 30%, #14C5E4 60%, #13D8B8 100%)',
}

export const theme = createTheme({
  direction: 'rtl',
  cssVariables: { colorSchemeSelector: 'media' },
  colorSchemes: {
    light: {
      palette: {
        primary: { main: brand.blue },
        secondary: { main: '#0BA89A' },
        success: { main: '#0E9F6E' },
        background: { default: '#F3F5F9', paper: '#FFFFFF' },
        text: { primary: '#121A2B', secondary: '#5A6478' },
        divider: '#E3E7EF',
      },
    },
    dark: {
      palette: {
        primary: { main: '#4C8DFF' },
        secondary: { main: brand.mint },
        success: { main: '#34D399' },
        background: { default: brand.ink, paper: '#131C2E' },
        text: { primary: '#E7ECF5', secondary: '#9AA5B8' },
        divider: '#223047',
      },
    },
  },
  shape: { borderRadius: 14 },
  typography: {
    fontFamily: 'Vazirmatn, system-ui, sans-serif',
    h1: { fontSize: '1.5rem', fontWeight: 800, lineHeight: 1.6 },
    h2: { fontSize: '1.0625rem', fontWeight: 700, lineHeight: 1.8 },
    body1: { fontSize: '0.9375rem', lineHeight: 1.95 },
    body2: { fontSize: '0.875rem', lineHeight: 1.85 },
    caption: { fontSize: '0.78rem', lineHeight: 1.6 },
    button: { textTransform: 'none', fontWeight: 600 },
  },
  components: {
    MuiButton: {
      defaultProps: { disableElevation: true },
      styleOverrides: { root: { borderRadius: 999, paddingInline: 18 } },
    },
    MuiCard: {
      defaultProps: { elevation: 0 },
      styleOverrides: {
        root: ({ theme: t }) => ({
          borderRadius: 18,
          border: `1px solid ${t.vars ? t.vars.palette.divider : t.palette.divider}`,
          boxShadow: `0 1px 2px ${alpha('#0C1322', 0.04)}, 0 4px 16px ${alpha('#0C1322', 0.04)}`,
        }),
      },
    },
    MuiChip: { styleOverrides: { root: { fontWeight: 600 } } },
    MuiTextField: { defaultProps: { variant: 'outlined' } },
    MuiOutlinedInput: { styleOverrides: { root: { borderRadius: 12 } } },
    MuiAlert: { styleOverrides: { root: { borderRadius: 12 } } },
  },
})
