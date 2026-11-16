import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import CircularProgress from '@mui/material/CircularProgress'
import Stack from '@mui/material/Stack'
import TextField from '@mui/material/TextField'
import Typography from '@mui/material/Typography'
import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router'
import { api } from '../api'
import RunStatus from '../components/RunStatus'
import StoryCard, { type Entry } from '../components/StoryCard'
import { fa } from '../fa'
import { errorMessage } from '../useAction'

type FeedData = { day: string; status: 'ready' | 'empty' | 'not_run'; entries: Entry[] }

const dayFormat = new Intl.DateTimeFormat('fa-IR', { dateStyle: 'full' })

function dayLabel(day: string): string {
  const d = new Date(`${day}T12:00:00Z`)
  return Number.isNaN(d.getTime()) ? day : dayFormat.format(d)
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
    setFeed(null)
    setAfterRun(false)
    setRequestedDay(day)
  }

  function replace(entry: Entry) {
    setFeed((f) => f && { ...f, entries: f.entries.map((e) => (e.story_id === entry.story_id ? entry : e)) })
  }

  const options = feed ? [...new Set([...days, feed.day])].sort().reverse() : days
  const showEmpty = feed && (feed.status === 'empty' || (feed.status === 'not_run' && afterRun))

  return (
    <Stack spacing={2}>
      <Stack direction="row" spacing={1} sx={{ alignItems: 'center', justifyContent: 'space-between' }}>
        <Typography variant="h5" component="h1" sx={{ minWidth: 0, overflowWrap: 'anywhere' }}>
          {title}
        </Typography>
        <Button component={Link} to={`/p/${id}/sources`} size="small" sx={{ flexShrink: 0 }}>
          {fa.project.sources}
        </Button>
      </Stack>
      {options.length > 0 && feed && (
        <TextField
          select
          size="small"
          label={fa.project.dayLabel}
          value={feed.day}
          onChange={(e) => pickDay(e.target.value)}
          slotProps={{ select: { native: true } }}
        >
          {options.map((d, i) => (
            <option key={d} value={d}>
              {dayLabel(d)}
              {i === 0 && !requestedDay ? ` (${fa.feed.today})` : ''}
            </option>
          ))}
        </TextField>
      )}

      {error && <Alert severity="error">{error}</Alert>}
      {!feed && !error && (
        <Box sx={{ display: 'flex', justifyContent: 'center', py: 6 }}>
          <CircularProgress aria-label={fa.loading} />
        </Box>
      )}

      {feed?.status === 'ready' && (
        <>
          {feed.entries.map((e) => (
            <StoryCard key={e.story_id} projectId={id} entry={e} onChange={replace} />
          ))}
          <Typography color="text.secondary" sx={{ textAlign: 'center', py: 3 }}>
            {fa.feed.end}
          </Typography>
        </>
      )}
      {feed?.status === 'not_run' && !afterRun && requestedDay === null && (
        <RunStatus projectId={id} onDone={onRunDone} />
      )}
      {feed?.status === 'not_run' && !afterRun && requestedDay !== null && (
        <Typography color="text.secondary" sx={{ textAlign: 'center', py: 3 }}>
          {fa.run.none}
        </Typography>
      )}
      {showEmpty && (
        <Stack spacing={2} sx={{ alignItems: 'center', textAlign: 'center', py: 3 }}>
          <Typography color="text.secondary">{fa.feed.empty}</Typography>
          <Button component={Link} to={`/p/${id}/sources`}>
            {fa.feed.toSources}
          </Button>
        </Stack>
      )}
    </Stack>
  )
}
