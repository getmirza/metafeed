import Avatar from '@mui/material/Avatar'
import Box from '@mui/material/Box'
import Typography from '@mui/material/Typography'
import { Link, useLocation } from 'react-router'
import { fa } from '../fa'
import Icon from './Icon'
import { type ShellProject, type ShellSource, projectColor } from './Shell'

const digits = (n: number) => n.toLocaleString('fa-IR')

function Count({ n }: { n?: number }) {
  // The API may not send `unread` yet (and zero is not worth a number).
  if (!n) return null
  return (
    <Typography component="span" sx={{ fontSize: '0.75rem', fontWeight: 700, color: 'text.secondary' }}>
      {digits(n)}
    </Typography>
  )
}

function Row({ to, on, sub, children }: { to?: string; on?: boolean; sub?: boolean; children: React.ReactNode }) {
  return (
    <Box
      component={to ? Link : 'div'}
      {...(to ? { to, 'aria-current': on ? 'page' : undefined } : {})}
      sx={{
        display: 'flex',
        alignItems: 'center',
        gap: 1.25,
        minHeight: sub ? 36 : 40,
        px: 1.5,
        borderRadius: '10px',
        textDecoration: 'none',
        fontSize: sub ? '0.84rem' : '0.875rem',
        fontWeight: on ? 800 : 600,
        color: on ? 'primary.dark' : 'text.secondary',
        bgcolor: on ? 'primary.lighter' : 'transparent',
      }}
    >
      {children}
    </Box>
  )
}

export default function Sidebar({
  projects,
  activeId,
  sources,
  userName,
}: {
  projects: ShellProject[]
  activeId: string | null
  sources: ShellSource[]
  userName: string
}) {
  const { pathname } = useLocation()
  const total = projects.reduce((sum, p) => sum + (p.unread ?? 0), 0)
  return (
    <Box
      component="nav"
      aria-label={fa.shell.sidebar}
      sx={{
        width: 224,
        flexShrink: 0,
        position: 'sticky',
        top: 0,
        height: '100vh',
        overflowY: 'auto',
        display: 'flex',
        flexDirection: 'column',
        gap: '2px',
        p: '14px 10px',
        bgcolor: 'background.paper',
        borderInlineEnd: 1,
        borderColor: 'divider',
      }}
    >
      <Box component={Link} to="/" sx={{ display: 'flex', alignItems: 'center', gap: 1.25, px: 1.5, pb: 1.5, color: 'text.primary', textDecoration: 'none' }}>
        <img src={`${import.meta.env.BASE_URL}logo-mark.svg`} alt="" width={30} height={30} />
        <Typography component="span" sx={{ fontWeight: 800 }}>
          {fa.appName}
        </Typography>
      </Box>

      <Row to="/" on={pathname === '/'} sub>
        <Box component="span" sx={{ width: 10, height: 10, borderRadius: '3px', bgcolor: 'text.primary', flexShrink: 0 }} />
        <Box component="span" sx={{ flexGrow: 1 }}>
          {fa.shell.all}
        </Box>
        <Count n={total} />
      </Row>
      <Row to="/me">
        <Icon name="save" sx={{ fontSize: 20 }} />
        <Box component="span" sx={{ flexGrow: 1 }}>
          {fa.shell.saved}
        </Box>
      </Row>

      <Typography variant="caption" sx={{ px: 1.5, pt: 1.5, pb: 0.5, fontWeight: 700, color: 'text.disabled' }}>
        {fa.shell.projects}
      </Typography>
      {projects.map((p, i) => (
        <Box key={p.id} sx={{ display: 'contents' }}>
          <Row to={`/p/${p.id}`} on={p.id === activeId} sub>
            <Box component="span" sx={{ width: 10, height: 10, borderRadius: '3px', bgcolor: projectColor(i), flexShrink: 0 }} />
            <Box component="span" sx={{ flexGrow: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
              {p.title}
            </Box>
            <Count n={p.unread} />
          </Row>
          {p.id === activeId &&
            sources.map((s) => (
              <Box
                key={s.id}
                sx={{ minHeight: 30, display: 'flex', alignItems: 'center', fontSize: '0.78rem', color: 'text.secondary', paddingInlineStart: '30px' }}
              >
                <Box component="span" sx={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {s.title || s.url}
                </Box>
              </Box>
            ))}
        </Box>
      ))}
      <Row to="/new" sub>
        <Icon name="add" sx={{ fontSize: 18 }} />
        {fa.shell.newProject}
      </Row>

      <Box sx={{ flexGrow: 1 }} />
      <Row to="/me">
        <Avatar sx={{ width: 26, height: 26, fontSize: '0.8rem', fontWeight: 700, bgcolor: 'primary.lighter', color: 'primary.dark' }}>
          {userName.trim().charAt(0).toUpperCase()}
        </Avatar>
        {userName}
      </Row>
    </Box>
  )
}

