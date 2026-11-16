import Alert from '@mui/material/Alert'
import Avatar from '@mui/material/Avatar'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Card from '@mui/material/Card'
import Chip from '@mui/material/Chip'
import CircularProgress from '@mui/material/CircularProgress'
import Collapse from '@mui/material/Collapse'
import Divider from '@mui/material/Divider'
import Link from '@mui/material/Link'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { useState } from 'react'
import { api } from '../api'
import { fa } from '../fa'
import { brand } from '../theme'
import { useAction } from '../useAction'
import AskBox from './AskBox'
import Icon from './Icon'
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

const dateFormat = new Intl.DateTimeFormat('fa-IR', { day: 'numeric', month: 'long' })
const relative = new Intl.RelativeTimeFormat('fa', { numeric: 'auto' })
const AVATAR_COLORS = [brand.blue, brand.sky, '#0EA5C6', '#0BA89A', '#6D5BD0', '#D9467A']
const LONG_SUMMARY = 330

function when(value: string | null): string | null {
  if (!value) return null
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return null
  const hours = Math.round((Date.now() - d.getTime()) / 3_600_000)
  if (hours >= 0 && hours < 1) return relative.format(-Math.max(1, Math.round((Date.now() - d.getTime()) / 60_000)), 'minute')
  if (hours >= 0 && hours < 24) return relative.format(-hours, 'hour')
  return dateFormat.format(d)
}

function colorFor(name: string): string {
  let h = 0
  for (const ch of name) h = (h * 31 + ch.charCodeAt(0)) >>> 0
  return AVATAR_COLORS[h % AVATAR_COLORS.length]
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
  const [panel, setPanel] = useState<'ask' | 'share' | null>(null)
  const [expanded, setExpanded] = useState(false)
  const reacted = entry.reaction !== null
  const source = entry.links.find((l) => l.source)?.source ?? entry.links[0]?.title ?? ''
  const date = when(entry.published_at)
  const long = entry.summary.length > LONG_SUMMARY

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

  const toggle = (name: 'ask' | 'share') => setPanel((p) => (p === name ? null : name))
  const quiet = { color: 'text.secondary', px: 1.25, minWidth: 0 }

  return (
    <Card
      component="article"
      sx={{
        transition: 'opacity .2s',
        opacity: entry.reaction === 'reject' ? 0.6 : 1,
        borderColor: entry.reaction === 'add' ? 'success.main' : undefined,
      }}
    >
      <Box sx={{ p: { xs: 2, sm: 2.5 }, pb: 1.5 }}>
        <Stack direction="row" sx={{ alignItems: 'center', gap: 1, mb: 1.25, minWidth: 0 }}>
          {source && (
            <Avatar sx={{ width: 26, height: 26, fontSize: '0.8rem', fontWeight: 700, bgcolor: colorFor(source) }}>
              {source.replace(/^arXiv:\s*/, '').charAt(0)}
            </Avatar>
          )}
          <Typography variant="caption" noWrap sx={{ fontWeight: 700, color: 'text.primary', minWidth: 0 }}>
            {source}
          </Typography>
          {date && (
            <Typography variant="caption" color="text.secondary" sx={{ flexShrink: 0 }}>
              {date}
            </Typography>
          )}
          <Box sx={{ flexGrow: 1 }} />
          {entry.outside && (
            <Chip
              size="small"
              icon={<Icon name="spark" sx={{ fontSize: 14 }} />}
              label={fa.feed.outside}
              sx={{ bgcolor: 'rgba(19, 216, 184, 0.14)', color: 'secondary.main', height: 24, flexShrink: 0 }}
            />
          )}
        </Stack>

        <Typography variant="h2" component="h2" sx={{ mb: 0.75 }}>
          {entry.title}
        </Typography>

        <Typography
          color="text.secondary"
          sx={{
            overflowWrap: 'anywhere',
            ...(long && !expanded
              ? { display: '-webkit-box', WebkitLineClamp: 5, WebkitBoxOrient: 'vertical', overflow: 'hidden' }
              : {}),
          }}
        >
          {entry.summary}
        </Typography>
        {long && (
          <Button size="small" onClick={() => setExpanded((v) => !v)} sx={{ px: 0, minWidth: 0, mt: 0.25 }}>
            {expanded ? fa.feed.less : fa.feed.more}
          </Button>
        )}

        <Stack
          direction="row"
          sx={{ gap: 1, mt: 1.5, p: 1.25, borderRadius: '12px', bgcolor: 'rgba(7, 93, 240, 0.06)', alignItems: 'flex-start' }}
        >
          <Icon name="spark" sx={{ fontSize: 18, color: 'primary.main', mt: 0.4 }} />
          <Typography variant="body2">
            <Box component="span" sx={{ fontWeight: 700, color: 'primary.main' }}>
              {fa.feed.why}:
            </Box>{' '}
            {entry.why}
          </Typography>
        </Stack>

        {entry.links.length > 0 && (
          <Stack direction="row" sx={{ flexWrap: 'wrap', gap: 1, mt: 1.5 }}>
            {entry.links.map((l) => (
              <Chip
                key={l.url}
                component={Link}
                href={l.url}
                target="_blank"
                rel="noopener noreferrer"
                clickable
                size="small"
                variant="outlined"
                icon={<Icon name="external" sx={{ fontSize: 14 }} />}
                label={l.source ?? l.title}
                aria-label={`${l.title}${l.source ? ` — ${l.source}` : ''}`}
                sx={{ maxWidth: '100%' }}
              />
            ))}
          </Stack>
        )}
      </Box>

      <Divider />
      <Stack direction="row" sx={{ alignItems: 'center', px: { xs: 1, sm: 1.5 }, py: 0.75, gap: 0.25, flexWrap: 'wrap' }}>
        {reacted ? (
          // After a reaction the choice is final: show it instead of the two buttons.
          <Stack
            direction="row"
            sx={{ alignItems: 'center', gap: 0.5, px: 1.25, color: entry.reaction === 'add' ? 'success.main' : 'text.secondary' }}
          >
            <Icon name={entry.reaction === 'add' ? 'check' : 'close'} sx={{ fontSize: 18 }} />
            <Typography variant="body2" sx={{ fontWeight: 700 }}>
              {entry.reaction === 'add' ? fa.feed.added : fa.feed.rejected}
            </Typography>
          </Stack>
        ) : (
          <>
            <Button
              size="small"
              onClick={() => react('add')}
              disabled={action.busy}
              startIcon={action.busy ? <CircularProgress size={14} color="inherit" /> : <Icon name="check" />}
              sx={{ px: 1.25 }}
            >
              {fa.feed.add}
            </Button>
            <Button size="small" onClick={() => react('reject')} disabled={action.busy} startIcon={<Icon name="close" />} sx={quiet}>
              {fa.feed.reject}
            </Button>
          </>
        )}
        <Box sx={{ flexGrow: 1 }} />
        <Button size="small" onClick={() => toggle('ask')} startIcon={<Icon name="ask" />} sx={quiet} aria-expanded={panel === 'ask'}>
          {fa.ask.open}
        </Button>
        {entry.reaction === 'add' && (
          <Button size="small" onClick={() => toggle('share')} startIcon={<Icon name="share" />} sx={quiet} aria-expanded={panel === 'share'}>
            {fa.rewrite.open}
          </Button>
        )}
      </Stack>
      {action.error && (
        <Alert severity="error" sx={{ mx: 2, mb: 1.5 }}>
          {action.error}
        </Alert>
      )}
      <Collapse in={panel !== null} unmountOnExit>
        <Box sx={{ px: { xs: 2, sm: 2.5 }, pb: 2.5, pt: 0.5 }}>
          {panel === 'ask' && <AskBox projectId={projectId} storyId={entry.story_id} open />}
          {panel === 'share' && <RewriteBox projectId={projectId} storyId={entry.story_id} open />}
        </Box>
      </Collapse>
    </Card>
  )
}
