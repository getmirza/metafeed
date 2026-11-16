import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Chip from '@mui/material/Chip'
import Skeleton from '@mui/material/Skeleton'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router'
import { api } from '../api'
import Icon from '../components/Icon'
import RunStatus from '../components/RunStatus'
import StoryCard, { type Entry } from '../components/StoryCard'
import { fa } from '../fa'
import { errorMessage } from '../useAction'

type FeedData = { day: string; status: 'ready' | 'empty' | 'not_run'; entries: Entry[] }

const longDay = new Intl.DateTimeFormat('fa-IR', { weekday: 'long', day: 'numeric', month: 'long' })
const shortDay = new Intl.DateTimeFormat('fa-IR', { day: 'numeric', month: 'long' })

function parseDay(day: string): Date | null {
  const d = new Date(`${day}T12:00:00Z`)
  return Number.isNaN(d.getTime()) ? null : d
}

/** «امروز», «دیروز», or a short date, counted from the newest day the feed has. */
function chipLabel(day: string, newest: string): string {
  const d = parseDay(day)
  const n = parseDay(newest)
  if (!d || !n) return day
  const diff = Math.round((n.getTime() - d.getTime()) / 86_400_000)
  if (diff === 0) return fa.feed.today
  if (diff === 1) return fa.feed.yesterday
  return shortDay.format(d)
}

export default function Feed() {
  const { id = '' } = useParams()
  const [title, setTitle] = useState('')
  const [days, setDays] = useState<string[]>([])
  const [requestedDay, setRequestedDay] = useState<string | null>(null) // null = today
  const [feed, setFeed] = useState<FeedData | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [reloads, setReloads] = useState(0)
  const [afterRun, setAfterRun] = useState(false)

  useEffect(() => {
    let live = true
    api<{ title: string }>(`/projects/${id}`)
      .then((p) => live && setTitle(p.title))
      .catch((e) => live && setError(errorMessage(e)))
    api<{ days: string[] }>(`/projects/${id}/feed/days`)
      .then((r) => live && setDays(r.days))
      .catch(() => {}) // the picker is optional; the feed itself reports real errors
    return () => {
      live = false
    }
  }, [id])

  useEffect(() => {
    let live = true
    const query = requestedDay ? `?day=${requestedDay}` : ''
    api<FeedData>(`/projects/${id}/feed${query}`)
      .then((f) => live && (setFeed(f), setError(null)))
      .catch((e) => live && setError(errorMessage(e)))
    return () => {
      live = false
    }
  }, [id, requestedDay, reloads])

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
    setFeed((f) => f && { ...f, entries: f.entries.map((e) => (e.story_id === entry.story_id ? entry : e)) })
  }

  const options = [...new Set([...days, ...(feed ? [feed.day] : [])])].sort().reverse()
  const newest = options[0] ?? ''
  const showEmpty = feed && (feed.status === 'empty' || (feed.status === 'not_run' && afterRun))
  const shownDay = feed ? parseDay(feed.day) : null

  return (
    <Stack spacing={2}>
      <Box>
        <Button component={Link} to="/" size="small" startIcon={<Icon name="back" />} sx={{ px: 0.5, mb: 0.5, color: 'text.secondary' }}>
          {fa.project.back}
        </Button>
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
        </Stack>
      </Box>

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
                label={chipLabel(d, newest)}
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
          {feed.entries.map((e) => (
            <StoryCard key={e.story_id} projectId={id} entry={e} onChange={replace} />
          ))}
          <Stack direction="row" sx={{ alignItems: 'center', gap: 2, py: 3, color: 'text.secondary' }}>
            <Box sx={{ flexGrow: 1, height: 1, bgcolor: 'divider' }} />
            <Typography variant="body2">{fa.feed.end}</Typography>
            <Box sx={{ flexGrow: 1, height: 1, bgcolor: 'divider' }} />
          </Stack>
        </>
      )}
      {feed?.status === 'not_run' && !afterRun && requestedDay === null && <RunStatus projectId={id} onDone={onRunDone} />}
      {feed?.status === 'not_run' && !afterRun && requestedDay !== null && (
        <Typography color="text.secondary" sx={{ textAlign: 'center', py: 3 }}>
          {fa.run.none}
        </Typography>
      )}
      {showEmpty && (
        <Stack spacing={2} sx={{ alignItems: 'center', textAlign: 'center', py: 5 }}>
          <Typography color="text.secondary">{fa.feed.empty}</Typography>
          <Button component={Link} to={`/p/${id}/sources`} variant="outlined">
            {fa.feed.toSources}
          </Button>
        </Stack>
      )}
    </Stack>
  )
}
