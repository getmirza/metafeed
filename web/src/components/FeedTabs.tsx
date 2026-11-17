import Box from '@mui/material/Box'
import Tab from '@mui/material/Tab'
import Tabs from '@mui/material/Tabs'
import { Link } from 'react-router'
import { fa } from '../fa'
import type { ShellProject } from './Shell'

/** «همه», one tab per project, then «پروژهٔ تازه». `activeId` null with `onAll` selects «همه». */
export default function FeedTabs({ projects, activeId, onAll }: { projects: ShellProject[]; activeId: string | null; onAll: boolean }) {
  const value = activeId && projects.some((p) => p.id === activeId) ? activeId : onAll ? 'all' : false
  return (
    <Box sx={{ borderBottom: 1, borderColor: 'divider', bgcolor: 'background.paper' }}>
      <Tabs value={value} variant="scrollable" scrollButtons={false} aria-label={fa.shell.tabs}>
        <Tab component={Link} to="/" value="all" label={fa.shell.all} />
        {projects.map((p) => (
          <Tab key={p.id} component={Link} to={`/p/${p.id}`} value={p.id} label={p.title} />
        ))}
        <Tab component={Link} to="/new" value="new" label={`+ ${fa.shell.newProject}`} />
      </Tabs>
    </Box>
  )
}
