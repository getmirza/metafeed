import Box from '@mui/material/Box'
import { Link, useLocation } from 'react-router'
import { fa } from '../fa'
import Icon, { type IconName } from './Icon'

const items: { to: string; icon: IconName; label: string }[] = [
  { to: '/', icon: 'home', label: fa.shell.home },
  { to: '/me', icon: 'user', label: fa.shell.me },
]

export default function BottomBar() {
  const { pathname } = useLocation()
  const onMe = pathname === '/me'
  return (
    <Box
      component="nav"
      aria-label={fa.shell.bottomBar}
      sx={{
        position: 'fixed',
        insetInline: 0,
        bottom: 0,
        zIndex: 10,
        display: 'flex',
        height: 56,
        bgcolor: 'background.paper',
        borderTop: 1,
        borderColor: 'divider',
      }}
    >
      {items.map((it) => {
        const on = (it.to === '/me') === onMe
        return (
          <Box
            key={it.to}
            component={Link}
            to={it.to}
            aria-current={on ? 'page' : undefined}
            sx={{
              flex: 1,
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              justifyContent: 'center',
              gap: 0.25,
              fontSize: '0.75rem',
              fontWeight: on ? 800 : 600,
              textDecoration: 'none',
              color: on ? 'primary.main' : 'text.secondary',
            }}
          >
            <Icon name={it.icon} />
            {it.label}
          </Box>
        )
      })}
    </Box>
  )
}
