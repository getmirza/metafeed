import Box from '@mui/material/Box'
import useMediaQuery from '@mui/material/useMediaQuery'
import { type ReactNode, useEffect, useState } from 'react'
import { matchPath, useLocation } from 'react-router'
import { api } from '../api'
import BottomBar from './BottomBar'
import FeedTabs from './FeedTabs'
import Sidebar from './Sidebar'
import TopBar from './TopBar'

export type ShellProject = {
  id: string
  title: string
  topic: string
  visibility: 'public' | 'private'
  source_count: number
  unread?: number
}
export type ShellSource = { id: string; kind: 'rss' | 'item'; url: string; title: string | null }

// Project colours come from the theme, picked by position (not stored).
const COLORS = ['primary.main', 'success.main', 'warning.main', 'error.main', 'info.main', 'secondary.main']
export const projectColor = (index: number) => COLORS[index % COLORS.length]

export const WIDE = '(min-width:1100px)'

/** The frame around every signed-in screen: sidebar on wide screens, top bar, tabs and bottom bar on narrow ones. */
export default function Shell({ userName, children }: { userName: string; children: ReactNode }) {
  const wide = useMediaQuery(WIDE)
  const { pathname } = useLocation()
  const [projects, setProjects] = useState<ShellProject[]>([])
  const [detail, setDetail] = useState<{ id: string; sources: ShellSource[] } | null>(null)

  const activeId = matchPath('/p/:id/*', pathname)?.params.id ?? null
  const onFeed = pathname === '/' || matchPath('/p/:id', pathname) !== null

  // Reloaded on every navigation so the unread numbers follow what was just read.
  useEffect(() => {
    let live = true
    api<ShellProject[]>('/projects')
      .then((list) => live && setProjects(list))
      .catch(() => {})
    return () => {
      live = false
    }
  }, [pathname])

  useEffect(() => {
    if (!wide || !activeId) return
    let live = true
    api<{ sources: ShellSource[] }>(`/projects/${activeId}`)
      .then((d) => live && setDetail({ id: activeId, sources: d.sources }))
      .catch(() => {})
    return () => {
      live = false
    }
  }, [wide, activeId])

  const sources = detail && detail.id === activeId ? detail.sources.filter((s) => s.kind === 'rss') : []

  // The project page has two columns on wide screens, so it gets more room than the feed.
  const roomy = pathname === '/new' || matchPath('/p/:id/settings', pathname) !== null
  const page = (
    <Box component="main" sx={{ maxWidth: roomy ? 1000 : wide && onFeed ? 1240 : 720, mx: 'auto', px: 2, py: 3, width: '100%', pb: wide ? 3 : 10 }}>
      {children}
    </Box>
  )

  if (wide) {
    return (
      <Box sx={{ display: 'flex', minHeight: '100vh' }}>
        <Sidebar projects={projects} activeId={activeId} sources={sources} userName={userName} />
        <Box sx={{ flexGrow: 1, minWidth: 0 }}>{page}</Box>
      </Box>
    )
  }
  return (
    <Box sx={{ minHeight: '100vh', overflowX: 'hidden' }}>
      <TopBar userName={userName} />
      {onFeed && <FeedTabs projects={projects} activeId={activeId} onAll={pathname === '/'} />}
      {page}
      <BottomBar />
    </Box>
  )
}
