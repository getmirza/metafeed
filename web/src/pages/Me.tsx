import Alert from '@mui/material/Alert'
import Avatar from '@mui/material/Avatar'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Chip from '@mui/material/Chip'
import CircularProgress from '@mui/material/CircularProgress'
import LinearProgress from '@mui/material/LinearProgress'
import Link from '@mui/material/Link'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { useCallback, useEffect, useState } from 'react'
import { Link as RouterLink } from 'react-router'
import { api } from '../api'
import { fa } from '../fa'
import { errorMessage, useAction } from '../useAction'

type Saved = {
  story_id: string
  title: string
  links: { title: string; url: string; source: string | null }[]
  published_at: string | null
  image: string | null
  project: { id: string; title: string }
  saved_at: string
}
type Project = { id: string; title: string }

const PAGE = 30
const dateFormat = new Intl.DateTimeFormat('fa-IR', { day: 'numeric', month: 'long' })
const relative = new Intl.RelativeTimeFormat('fa', { numeric: 'auto' })

function when(value: string | null): string | null {
  if (!value) return null
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return null
  const hours = Math.floor((Date.now() - d.getTime()) / 3_600_000)
  if (hours >= 0 && hours < 24) return hours < 1 ? relative.format(0, 'day') : relative.format(-hours, 'hour')
  return dateFormat.format(d)
}

function SavedRow({ item }: { item: Saved }) {
  const [imageOk, setImageOk] = useState(Boolean(item.image))
  const source = item.links.find((l) => l.source)?.source ?? item.links[0]?.title ?? ''
  const date = when(item.published_at ?? item.saved_at)
  return (
    <Box
      component={RouterLink}
      to={`/p/${item.project.id}/s/${item.story_id}`}
      sx={{
        display: 'flex',
        gap: 1.5,
        py: 1.5,
        borderBottom: 1,
        borderColor: 'divider',
        color: 'inherit',
        textDecoration: 'none',
      }}
    >
      <Box sx={{ flexGrow: 1, minWidth: 0 }}>
        <Stack direction="row" sx={{ alignItems: 'center', gap: 1, minWidth: 0 }}>
          {source && (
            <Avatar sx={{ width: 22, height: 22, fontSize: '0.7rem', fontWeight: 700, bgcolor: 'primary.lighter', color: 'primary.dark' }}>
              {source.replace(/^arXiv:\s*/, '').charAt(0)}
            </Avatar>
          )}
          <Typography variant="caption" noWrap sx={{ fontWeight: 700, minWidth: 0 }}>
            {source}
          </Typography>
          {date && (
            <Typography variant="caption" color="text.secondary" sx={{ flexShrink: 0 }}>
              · {date}
            </Typography>
          )}
        </Stack>
        <Typography variant="subtitle1" component="h3" sx={{ fontWeight: 700, my: 0.5, overflowWrap: 'anywhere' }}>
          {item.title}
        </Typography>
        <Chip size="small" label={item.project.title} sx={{ height: 20 }} />
      </Box>
      {item.image && imageOk && (
        <Box
          component="img"
          src={item.image}
          alt=""
          loading="lazy"
          referrerPolicy="no-referrer"
          onError={() => setImageOk(false)}
          sx={{ width: 92, height: 68, borderRadius: 2, objectFit: 'cover', flexShrink: 0, alignSelf: 'center' }}
        />
      )}
    </Box>
  )
}

export default function Me({ name }: { name: string }) {
  const [projects, setProjects] = useState<Project[]>([])
  const [filter, setFilter] = useState<string | null>(null)
  const [items, setItems] = useState<Saved[] | null>(null)
  const [hasMore, setHasMore] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [usage, setUsage] = useState<{ used: number; cap: number } | null>(null)
  const more = useAction()

  useEffect(() => {
    api<Project[]>('/projects').then(setProjects).catch(() => {})
    api<{ used: number; cap: number }>('/me/usage').then(setUsage).catch(() => {})
  }, [])

  const query = useCallback((before?: string) => {
    const q = new URLSearchParams({ limit: String(PAGE) })
    if (filter) q.set('project_id', filter)
    if (before) q.set('before', before)
    return api<{ entries: Saved[] }>(`/saved?${q}`)
  }, [filter])

  useEffect(() => {
    let live = true
    query()
      .then((r) => {
        if (!live) return
        setItems(r.entries)
        setHasMore(r.entries.length >= PAGE)
      })
      .catch((e) => live && (setError(errorMessage(e)), setItems([])))
    return () => {
      live = false
    }
  }, [query])

  const loadMore = () =>
    more.run(async () => {
      const last = items?.[items.length - 1]
      if (!last) return
      const r = await query(last.saved_at)
      setItems((cur) => [...(cur ?? []), ...r.entries])
      setHasMore(r.entries.length >= PAGE)
    })

  const choose = (id: string | null) => {
    if (id === filter) return
    setItems(null)
    setError(null)
    setFilter(id)
  }

  const accountUrl = import.meta.env.VITE_ACCOUNT_URL || '/'
  const pct = usage && usage.cap > 0 ? Math.min(100, (usage.used / usage.cap) * 100) : 0

  return (
    <Box
      sx={{
        display: 'grid',
        gap: 3,
        alignItems: 'start',
        gridTemplateColumns: { xs: '1fr', '@media (min-width:1100px)': 'minmax(0, 1fr) 320px' },
      }}
    >
      <Box component="section" sx={{ minWidth: 0 }}>
        <Stack direction="row" sx={{ alignItems: 'center', gap: 1.5, mb: 2 }}>
          <Avatar title={name} sx={{ width: 56, height: 56, fontSize: '1.4rem', fontWeight: 700, bgcolor: 'primary.lighter', color: 'primary.dark' }}>
            {name.charAt(0)}
          </Avatar>
          <Typography variant="h1" component="h1" sx={{ fontSize: '1.25rem' }}>
            {name}
          </Typography>
        </Stack>

        <Typography variant="h2" component="h2" sx={{ fontSize: '1rem', mb: 1 }}>
          {fa.me.saved}
        </Typography>
        {projects.length > 0 && (
          <Stack direction="row" role="group" aria-label={fa.me.filter} sx={{ gap: 1, flexWrap: 'wrap', mb: 1 }}>
            <Chip
              label={fa.me.all}
              clickable
              aria-pressed={filter === null}
              color={filter === null ? 'primary' : 'default'}
              onClick={() => choose(null)}
            />
            {projects.map((p) => (
              <Chip
                key={p.id}
                label={p.title}
                clickable
                aria-pressed={filter === p.id}
                color={filter === p.id ? 'primary' : 'default'}
                onClick={() => choose(p.id)}
              />
            ))}
          </Stack>
        )}

        {error && <Alert severity="error">{error}</Alert>}
        {items === null && (
          <Box sx={{ display: 'flex', justifyContent: 'center', py: 4 }}>
            <CircularProgress aria-label={fa.loading} />
          </Box>
        )}
        {items && items.length === 0 && !error && (
          <Typography color="text.secondary" sx={{ py: 3 }}>
            {fa.me.empty}{' '}
            <Link component={RouterLink} to="/">
              {fa.me.emptyLink}
            </Link>
          </Typography>
        )}
        {items?.map((item) => <SavedRow key={`${item.project.id}/${item.story_id}`} item={item} />)}
        {more.error && <Alert severity="error">{more.error}</Alert>}
        {items && hasMore && (
          <Box sx={{ display: 'flex', justifyContent: 'center', py: 2 }}>
            <Button variant="outlined" disabled={more.busy} onClick={loadMore}>
              {fa.me.more}
            </Button>
          </Box>
        )}
      </Box>

      <Stack component="aside" sx={{ gap: 2, minWidth: 0 }}>
        {usage && (
          <Box sx={{ border: 1, borderColor: 'divider', borderRadius: 3, p: 2 }}>
            <Typography sx={{ fontWeight: 700 }}>{fa.me.usage(usage.used, usage.cap)}</Typography>
            <LinearProgress
              variant="determinate"
              value={pct}
              aria-label={fa.me.usageBar}
              sx={{ mt: 1, height: 6, borderRadius: 3 }}
            />
          </Box>
        )}
        <Box sx={{ border: 1, borderColor: 'divider', borderRadius: 3, p: 2 }}>
          <Typography variant="subtitle2" component="h2" color="text.secondary" sx={{ mb: 1 }}>
            {fa.me.account}
          </Typography>
          <Stack direction="row" sx={{ alignItems: 'center', gap: 1 }}>
            <Box sx={{ flexGrow: 1 }}>
              <Typography sx={{ fontWeight: 700 }}>{fa.me.mirzaAccount}</Typography>
              <Typography variant="caption" color="text.secondary">
                {fa.me.mirzaAccountHelp}
              </Typography>
            </Box>
            <Link href={accountUrl}>{fa.me.manage}</Link>
          </Stack>
        </Box>
      </Stack>
    </Box>
  )
}
