import Avatar from '@mui/material/Avatar'
import Box from '@mui/material/Box'
import Typography from '@mui/material/Typography'
import { Link } from 'react-router'
import { fa } from '../fa'
import { brand } from '../theme'

export default function TopBar({ userName }: { userName?: string }) {
  return (
    <Box
      component="header"
      sx={{
        position: 'sticky',
        top: 0,
        zIndex: 10,
        backdropFilter: 'saturate(180%) blur(12px)',
        bgcolor: 'rgba(var(--mui-palette-background-defaultChannel) / 0.82)',
        borderBottom: 1,
        borderColor: 'divider',
      }}
    >
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.25, mx: 'auto', maxWidth: 720, px: 2, height: 60 }}>
        <Box
          component={Link}
          to="/"
          sx={{ display: 'flex', alignItems: 'center', gap: 1.25, color: 'text.primary', textDecoration: 'none', flexGrow: 1 }}
        >
          <img src={`${import.meta.env.BASE_URL}logo-mark.svg`} alt="" width={34} height={34} />
          <Typography component="span" sx={{ fontWeight: 800, fontSize: '1.15rem', letterSpacing: 0 }}>
            {fa.appName}
          </Typography>
          <Typography
            component="span"
            sx={{ fontSize: '0.7rem', fontWeight: 700, color: 'primary.main', border: 1, borderColor: 'primary.main', borderRadius: 999, px: 0.9, lineHeight: 1.7 }}
          >
            {fa.beta}
          </Typography>
        </Box>
        {userName && (
          <Avatar
            title={userName}
            sx={{ width: 34, height: 34, fontSize: '0.95rem', fontWeight: 700, background: brand.gradient, color: '#fff' }}
          >
            {userName.trim().charAt(0).toUpperCase()}
          </Avatar>
        )}
      </Box>
      <Box sx={{ height: 2, background: brand.gradient, opacity: 0.85 }} />
    </Box>
  )
}
