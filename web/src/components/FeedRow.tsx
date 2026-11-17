import Avatar from '@mui/material/Avatar'
import Box from '@mui/material/Box'
import Chip from '@mui/material/Chip'
import IconButton from '@mui/material/IconButton'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { fa } from '../fa'
import Icon from './Icon'
import StoryActions, { gradient } from './StoryActions'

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
  image: string | null
  kind: string
  liked: boolean
  seen: boolean
  projects?: { id: string; title: string }[] // combined feed only
}

const dateFormat = new Intl.DateTimeFormat('fa-IR', { day: 'numeric', month: 'long' })
const relative = new Intl.RelativeTimeFormat('fa', { numeric: 'auto' })

export function when(value: string | null): string | null {
  if (!value) return null
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return null
  const ms = Date.now() - d.getTime()
  const hours = Math.round(ms / 3_600_000)
  if (hours >= 0 && hours < 1) return relative.format(-Math.max(1, Math.round(ms / 60_000)), 'minute')
  if (hours >= 0 && hours < 24) return relative.format(-hours, 'hour')
  return dateFormat.format(d)
}

const WIDE = '@media (min-width:1100px)'

/** One story as a row: picture, source line, title, and four actions. The row opens the post page. */
export default function FeedRow({
  projectId,
  entry,
  showProject,
  onChange,
  selected,
  onOpen,
}: {
  projectId: string
  entry: Entry
  showProject: boolean
  onChange: (entry: Entry) => void
  /** Wide feed: the row that fills the third column, and how a click selects a row instead of leaving the page. */
  selected?: boolean
  onOpen?: () => void
}) {
  const navigate = useNavigate()
  const [pictureFailed, setPictureFailed] = useState(false)
  const post = `/p/${projectId}/s/${entry.story_id}`
  const source = entry.links.find((l) => l.source)?.source ?? entry.links[0]?.title ?? ''
  const date = when(entry.published_at)
  const picture = entry.image?.startsWith('https://') && !pictureFailed ? entry.image : null
  const others = entry.links.length - 1
  const tag = showProject ? entry.projects?.map((p) => p.title).join('، ') : ''
  const open = (e: React.MouseEvent) => {
    e.stopPropagation()
    if (onOpen) {
      e.preventDefault()
      onOpen()
    }
  }

  return (
    <Box
      component="article"
      onClick={() => (onOpen ? onOpen() : navigate(post))}
      sx={{
        py: 2,
        borderBottom: 1,
        borderColor: 'divider',
        cursor: 'pointer',
        transition: 'opacity 150ms ease-out',
        opacity: entry.reaction === 'reject' ? 0.55 : 1,
        bgcolor: selected ? 'action.hover' : undefined,
      }}
    >
      <Stack direction="row" sx={{ alignItems: 'center', gap: 1, mb: 1, minWidth: 0 }}>
        {source && (
          <Avatar sx={{ width: 28, height: 28, fontSize: '0.8rem', fontWeight: 700, bgcolor: 'primary.lighter', color: 'primary.dark' }}>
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
        {tag && (
          <Chip size="small" label={tag} sx={{ height: 22, flexShrink: 1, minWidth: 0, bgcolor: 'action.hover' }} />
        )}
        {entry.outside && (
          <Chip
            size="small"
            icon={<Icon name="spark" sx={{ fontSize: 14 }} />}
            label={fa.feed.outside}
            color="info"
            variant="outlined"
            sx={{ height: 22, flexShrink: 0 }}
          />
        )}
      </Stack>

      <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1.25, [WIDE]: { flexDirection: 'row', alignItems: 'flex-start', gap: 2 } }}>
        <Box sx={{ minWidth: 0, flexGrow: 1 }}>
          <Typography
            variant="h2"
            component="h2"
            sx={{ fontWeight: entry.seen ? 400 : 700, color: entry.seen ? 'text.secondary' : 'text.primary', overflowWrap: 'anywhere' }}
          >
            <Box
              component={Link}
              to={post}
              onClick={open}
              sx={{ color: 'inherit', textDecoration: 'none', '&:hover': { textDecoration: 'underline' } }}
            >
              {entry.title}
            </Box>
          </Typography>
          {others > 0 && (
            <Typography variant="caption" color="text.secondary">
              {fa.feed.othersSaid(others)}
            </Typography>
          )}
        </Box>
        {picture && (
          <Box
            sx={{
              position: 'relative',
              flexShrink: 0,
              aspectRatio: '16 / 9',
              borderRadius: '12px',
              overflow: 'hidden',
              bgcolor: 'action.hover',
              [WIDE]: { width: 120 },
            }}
          >
            <Box
              component="img"
              src={picture}
              alt=""
              referrerPolicy="no-referrer"
              loading="lazy"
              onError={() => setPictureFailed(true)}
              sx={{ width: '100%', height: '100%', objectFit: 'cover', display: 'block' }}
            />
            {entry.kind === 'video' && (
              <Box
                role="img"
                aria-label={fa.feed.video}
                sx={{
                  position: 'absolute',
                  inset: 0,
                  m: 'auto',
                  width: 44,
                  height: 44,
                  borderRadius: '50%',
                  bgcolor: 'rgba(15,23,42,0.65)',
                  color: '#fff',
                  display: 'grid',
                  placeItems: 'center',
                }}
              >
                <Icon name="play" filled sx={{ fontSize: 22 }} />
              </Box>
            )}
          </Box>
        )}
      </Box>

      <StoryActions
        projectId={projectId}
        entry={entry}
        onChange={onChange}
        assistant={
          <IconButton
            component={Link}
            to={post}
            onClick={open}
            aria-label={fa.feed.assistant}
            sx={{ width: 36, height: 36, color: '#fff', backgroundImage: gradient, '&:hover': { backgroundImage: gradient, opacity: 0.9 } }}
          >
            <Icon name="spark" sx={{ fontSize: 20 }} />
          </IconButton>
        }
      />
    </Box>
  )
}
