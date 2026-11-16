import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Card from '@mui/material/Card'
import CardContent from '@mui/material/CardContent'
import Chip from '@mui/material/Chip'
import CircularProgress from '@mui/material/CircularProgress'
import Link from '@mui/material/Link'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { api } from '../api'
import { fa } from '../fa'
import { useAction } from '../useAction'
import AskBox from './AskBox'
import RewriteBox from './RewriteBox'

export type Entry = {
  story_id: string
  title: string
  summary: string
  why: string
  links: { title: string; url: string; source: string | null }[]
  outside: boolean
  origin: string
  reaction: 'add' | 'reject' | null
  published_at: string | null
}

const dateFormat = new Intl.DateTimeFormat('fa-IR', { dateStyle: 'medium' })

function formatDate(value: string | null): string | null {
  if (!value) return null
  const d = new Date(value)
  return Number.isNaN(d.getTime()) ? null : dateFormat.format(d)
}

export default function StoryCard({
  projectId,
  entry,
  onChange,
}: {
  projectId: string
  entry: Entry
  onChange: (entry: Entry) => void
}) {
  const action = useAction()
  const date = formatDate(entry.published_at)
  const reacted = entry.reaction !== null

  function react(kind: 'add' | 'reject') {
    return action.run(async () => {
      const updated = await api<Entry>(`/projects/${projectId}/stories/${entry.story_id}/reaction`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ kind }),
      })
      onChange(updated)
    })
  }

  return (
    <Card variant="outlined" component="article">
      <CardContent>
        <Stack spacing={1.5}>
          <Stack direction="row" spacing={1} sx={{ alignItems: 'center', flexWrap: 'wrap', rowGap: 0.5 }}>
            {date && (
              <Typography variant="caption" color="text.secondary">
                {date}
              </Typography>
            )}
            {entry.outside && <Chip size="small" color="secondary" variant="outlined" label={fa.feed.outside} />}
          </Stack>
          <Typography variant="h6" component="h2" sx={{ lineHeight: 1.7 }}>
            {entry.title}
          </Typography>
          <Typography sx={{ lineHeight: 2, overflowWrap: 'anywhere' }}>{entry.summary}</Typography>
          <Box
            sx={{
              bgcolor: 'action.hover',
              borderInlineStart: 3,
              borderColor: 'primary.main',
              borderRadius: 1,
              px: 1.5,
              py: 1,
            }}
          >
            <Typography variant="body2">
              <Box component="span" sx={{ fontWeight: 700, color: 'primary.main' }}>
                {fa.feed.why}:
              </Box>{' '}
              {entry.why}
            </Typography>
          </Box>
          {entry.links.length > 0 && (
            <Stack spacing={0.5}>
              {entry.links.map((l) => (
                <Link key={l.url} href={l.url} target="_blank" rel="noopener noreferrer" variant="body2" sx={{ overflowWrap: 'anywhere' }}>
                  {l.title}
                  {l.source ? ` — ${l.source}` : ''}
                </Link>
              ))}
            </Stack>
          )}
          <AskBox projectId={projectId} storyId={entry.story_id} />
          {entry.reaction === 'add' && <RewriteBox projectId={projectId} storyId={entry.story_id} />}
          <Stack direction="row" spacing={1} sx={{ alignItems: 'center', flexWrap: 'wrap', rowGap: 1 }}>
            <Button
              variant="contained"
              size="small"
              onClick={() => react('add')}
              disabled={action.busy || reacted}
              startIcon={action.busy ? <CircularProgress size={14} color="inherit" /> : undefined}
            >
              {fa.feed.add}
            </Button>
            <Button variant="outlined" size="small" onClick={() => react('reject')} disabled={action.busy || reacted}>
              {fa.feed.reject}
            </Button>
            {entry.reaction && (
              <Chip size="small" label={entry.reaction === 'add' ? fa.feed.added : fa.feed.rejected} />
            )}
          </Stack>
          {action.error && <Alert severity="error">{action.error}</Alert>}
        </Stack>
      </CardContent>
    </Card>
  )
}
