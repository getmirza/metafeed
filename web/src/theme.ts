import createCache from '@emotion/cache'
import { createTheme } from '@mui/material/styles'
import rtlPlugin from 'stylis-plugin-rtl'

export const rtlCache = createCache({ key: 'muirtl', stylisPlugins: [rtlPlugin] })

export const theme = createTheme({
  direction: 'rtl',
  colorSchemes: {
    light: { palette: { primary: { main: '#075DF0' }, secondary: { main: '#13D8B8' } } },
    dark: {
      palette: {
        primary: { main: '#075DF0' },
        secondary: { main: '#13D8B8' },
        background: { default: '#0C1322', paper: '#131C30' },
      },
    },
  },
  typography: { fontFamily: "Vazirmatn, system-ui, sans-serif" },
})
