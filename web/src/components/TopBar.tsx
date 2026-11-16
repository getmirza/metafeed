import AppBar from '@mui/material/AppBar'
import Toolbar from '@mui/material/Toolbar'
import Typography from '@mui/material/Typography'
import { fa } from '../fa'

export default function TopBar({ userName }: { userName?: string }) {
  return (
    <AppBar position="static" color="default" elevation={0} sx={{ borderBottom: 1, borderColor: 'divider' }}>
      <Toolbar sx={{ gap: 1.5, mx: 'auto', width: '100%', maxWidth: 720 }}>
        <img src={`${import.meta.env.BASE_URL}logo-mark.svg`} alt="" width={32} height={32} />
        <Typography variant="h6" component="div" sx={{ flexGrow: 1, fontWeight: 700 }}>
          {fa.appName}
        </Typography>
        {userName && (
          <Typography variant="body2" noWrap sx={{ maxWidth: '40%' }}>
            {userName}
          </Typography>
        )}
      </Toolbar>
    </AppBar>
  )
}
