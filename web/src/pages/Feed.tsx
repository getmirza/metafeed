import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Chip from '@mui/material/Chip'
import Skeleton from '@mui/material/Skeleton'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router'
import useMediaQuery from '@mui/material/useMediaQuery'
import { api } from '../api'
import Icon from '../components/Icon'
import RunStatus from '../components/RunStatus'
import { WIDE } from '../components/Shell'
import FeedRow, { type Entry } from '../components/FeedRow'
import SourceCircles, { type CircleSource } from '../components/SourceCircles'
import { fa } from '../fa'
import { react, toggleLike } from '../storyActions'
import { errorMessage } from '../useAction'
import { Post } from './Post'

type FeedData = { day: string; status: 'ready' | 'empty' | 'not_run'; entries: Entry[] }

const longDay = new Intl.DateTimeFormat('fa-IR', { weekday: 'long', day: 'numeric', month: 'long' })
const shortDay = new Intl.DateTimeFormat('fa-IR', { day: 'numeric', month: 'long' })

function parseDay(day: string): Date | null {
  const d = new Date(`${day}T12:00:00Z`)
  return Number.isNaN(d.getTime()) ? null : d
}

/** «امروز», «دیروز», or a short date, counted from today (UTC, as the server's day key). */
function chipLabel(day: string, today: string): string {
  const d = parseDay(day)
  const n = parseDay(today)
  if (!d || !n) return day
  const diff = Math.round((n.getTime() - d.getTime()) / 86_400_000)
  if (diff === 0) return fa.feed.today
  if (diff === 1) return fa.feed.yesterday
  return shortDay.format(d)
}

/** One page per feed: switching tabs starts clean instead of showing the last feed's rows. */
export default function Feed() {
  const { id = '' } = useParams()
  return <FeedPage key={id} id={id} />
}

function FeedPage({ id }: { id: string }) {
  const combined = id === ''
  const [loaded, setLoaded] = useState<{ id: string; title: string; sources: CircleSource[] } | null>(null)
  const [days, setDays] = useState<string[]>([])
  const [requestedDay, setRequestedDay] = useState<string | null>(null) // null = today
  const [feed, setFeed] = useState<FeedData | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [reloads, setReloads] = useState(0)
  const [afterRun, setAfterRun] = useState(false)
  const wide = useMediaQuery(WIDE)
  const [selectedId, setSelectedId] = useState<string | null>(null)

  useEffect(() => {
    let live = true
    if (combined) {
      // No days route for the combined feed: offer the days any project has.
      api<{ id: string }[]>('/projects')
        .then((list) => Promise.all(list.map((p) => api<{ days: string[] }>(`/projects/${p.id}/feed/days`).then((r) => r.days))))
        .then((all) => live && setDays([...new Set(all.flat())]))
        .catch(() => {})
    } else {
      api<{ title: string; sources: CircleSource[] }>(`/projects/${id}`)
        .then((p) => live && setLoaded({ id, title: p.title, sources: p.sources ?? [] }))
        .catch((e) => live && setError(errorMessage(e)))
      api<{ days: string[] }>(`/projects/${id}/feed/days`)
        .then((r) => live && setDays(r.days))
        .catch(() => {}) // the picker is optional; the feed itself reports real errors
    }
    return () => {
      live = false
    }
  }, [id, combined])

  useEffect(() => {
    let live = true
    const query = requestedDay ? `?day=${requestedDay}` : ''
    api<FeedData>(`${combined ? '' : `/projects/${id}`}/feed${query}`)
      .then((f) => live && (setFeed(f), setError(null)))
      .catch((e) => live && setError(errorMessage(e)))
    return () => {
      live = false
    }
  }, [id, combined, requestedDay, reloads])

  const onRunDone = useCallback(() => {
    setAfterRun(true)
    setReloads((n) => n + 1)
  }, [])

  function pickDay(day: string) {
    if (day === feed?.day) return
    setFeed(null)
    setAfterRun(false)
    setRequestedDay(day)
  }

  function replace(entry: Entry) {
    setFeed((f) => f && { ...f, entries: f.entries.map((e) => (e.story_id === entry.story_id ? { ...e, ...entry } : e)) })
  }

  const entries = feed?.status === 'ready' ? feed.entries : []
  const selectedIndex = Math.max(0, entries.findIndex((e) => e.story_id === selectedId))
  const selected = wide ? entries[selectedIndex] : undefined
  const projectOf = (e: Entry) => (combined ? (e.projects?.[0]?.id ?? '') : id)

  // J next, K previous, L like, S keep: only on the wide layout, and never while typing in a field.
  useEffect(() => {
    if (!wide || entries.length === 0) return
    const onKey = (ev: KeyboardEvent) => {
      if (ev.ctrlKey || ev.metaKey || ev.altKey) return
      const t = ev.target as HTMLElement | null
      if (t && (t.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(t.tagName))) return
      const key = ev.key.toLowerCase()
      const current = entries[selectedIndex]
      if (key === 'j') setSelectedId(entries[Math.min(selectedIndex + 1, entries.length - 1)].story_id)
      else if (key === 'k') setSelectedId(entries[Math.max(selectedIndex - 1, 0)].story_id)
      else if (key === 'l') toggleLike(projectOf(current), current).then(replace, () => {})
      else if (key === 's' && current.reaction !== 'add') react(projectOf(current), current, 'add').then(replace, () => {})
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [wide, entries, selectedIndex])

  const mine = loaded?.id === id ? loaded : null
  const title = combined ? fa.feed.combinedTitle : (mine?.title ?? '')
  const sources = mine?.sources ?? []
  const today = new Date().toISOString().slice(0, 10)
  const options = [...new Set([today, ...days, ...(feed ? [feed.day] : [])])].sort().reverse()
  const newest = options[0] ?? ''
  const showEmpty = feed && (feed.status === 'empty' || (feed.status === 'not_run' && afterRun))
  const shownDay = feed ? parseDay(feed.day) : null

  return (
    <Box sx={wide && selected ? { display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) minmax(420px, 520px)', gap: 4, alignItems: 'start' } : undefined}>
    <Stack spacing={2} sx={{ minWidth: 0 }}>
      <Box>
        <Stack direction="row" sx={{ alignItems: 'flex-start', justifyContent: 'space-between', gap: 1.5 }}>
          <Box sx={{ minWidth: 0 }}>
            <Typography variant="h1" sx={{ overflowWrap: 'anywhere' }}>
              {title || <Skeleton width={220} />}
            </Typography>
            <Typography variant="body2" color="text.secondary">
              {shownDay ? longDay.format(shownDay) : ' '}
              {feed?.status === 'ready' ? `، ${fa.project.count(feed.entries.length)}` : ''}
            </Typography>
          </Box>
          {!combined && (
            <Button
              component={Link}
              to={`/p/${id}/sources`}
              variant="outlined"
              size="small"
              startIcon={<Icon name="tune" />}
              aria-label={fa.project.sources}
              sx={{ flexShrink: 0, mt: 0.75 }}
            >
              {fa.project.sourcesShort}
            </Button>
          )}
        </Stack>
      </Box>

      {!combined && <SourceCircles projectId={id} sources={sources} />}

      {options.length > 0 && (
        <Stack
          role="group"
          aria-label={fa.project.dayLabel}
          direction="row"
          sx={{ gap: 1, overflowX: 'auto', pb: 0.5, mx: -2, px: 2, scrollbarWidth: 'none', '&::-webkit-scrollbar': { display: 'none' } }}
        >
          {options.map((d) => {
            const selected = feed ? d === feed.day : d === (requestedDay ?? newest)
            return (
              <Chip
                key={d}
                label={chipLabel(d, today)}
                onClick={() => pickDay(d)}
                color={selected ? 'primary' : 'default'}
                variant={selected ? 'filled' : 'outlined'}
                aria-pressed={selected}
                sx={{ flexShrink: 0, px: 0.5 }}
              />
            )
          })}
        </Stack>
      )}

      {error && <Alert severity="error">{error}</Alert>}
      {!feed && !error && [0, 1, 2].map((i) => <Skeleton key={i} variant="rounded" height={220} sx={{ borderRadius: '12px' }} />)}

      {feed?.status === 'ready' && (
        <>
          <Box>
            {feed.entries.map((e) => (
              <FeedRow
                key={e.story_id}
                projectId={projectOf(e)}
                entry={e}
                showProject={combined}
                onChange={replace}
                selected={wide && e.story_id === selected?.story_id}
                onOpen={wide ? () => setSelectedId(e.story_id) : undefined}
              />
            ))}
          </Box>
          <Stack direction="row" sx={{ alignItems: 'center', gap: 2, py: 3, color: 'text.secondary' }}>
            <Box sx={{ flexGrow: 1, height: 1, bgcolor: 'divider' }} />
            <Typography variant="body2">
              {fa.feed.end} · {fa.project.count(feed.entries.length)}
            </Typography>
            <Box sx={{ flexGrow: 1, height: 1, bgcolor: 'divider' }} />
          </Stack>
        </>
      )}
      {feed?.status === 'not_run' && !afterRun && requestedDay === null && !combined && <RunStatus projectId={id} onDone={onRunDone} />}
      {feed?.status === 'not_run' && !afterRun && (requestedDay !== null || combined) && (
        <Typography color="text.secondary" sx={{ textAlign: 'center', py: 3 }}>
          {fa.run.none}
        </Typography>
      )}
      {showEmpty && (
        <Stack spacing={2} sx={{ alignItems: 'center', textAlign: 'center', py: 5 }}>
          <Typography color="text.secondary">{fa.feed.empty}</Typography>
          {!combined && (
            <Button component={Link} to={`/p/${id}/sources`} variant="outlined">
              {fa.feed.toSources}
            </Button>
          )}
        </Stack>
      )}
    </Stack>
    {selected && (
      <Box sx={{ position: 'sticky', top: 24, maxHeight: 'calc(100vh - 48px)', overflowY: 'auto', minWidth: 0 }}>
        <Stack direction="row" sx={{ alignItems: 'center', gap: 2, pb: 1.5, color: 'text.secondary' }}>
          <Typography variant="caption">{fa.post.position(selectedIndex + 1, entries.length)}</Typography>
          <Box sx={{ flexGrow: 1 }} />
          {(['next', 'previous', 'like', 'keep'] as const).map((k) => (
            <Typography key={k} variant="caption">
              <Box component="kbd" sx={{ px: 0.75, mx: 0.5, border: 1, borderColor: 'divider', borderRadius: '4px', fontFamily: 'inherit' }}>
                {{ next: 'J', previous: 'K', like: 'L', keep: 'S' }[k]}
              </Box>
              {fa.post.keys[k]}
            </Typography>
          ))}
        </Stack>
        <Post key={selected.story_id} projectId={projectOf(selected)} storyId={selected.story_id} live={selected} onChange={replace} />
      </Box>
    )}
    </Box>
  )
}
