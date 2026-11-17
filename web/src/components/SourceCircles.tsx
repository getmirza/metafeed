import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Skeleton from '@mui/material/Skeleton'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { api } from '../api'
import { fa } from '../fa'
import { errorMessage } from '../useAction'
import Icon from './Icon'
import { when } from './FeedRow'

export type CircleSource = { id: string; kind: string; url: string; title: string | null }
type SourceItem = { title: string; url: string; published_at: string | null; story_id: string | null; picked: boolean }

const name = (s: CircleSource) => {
  if (s.title) return s.title
  try {
    return new URL(s.url).hostname
  } catch {
    return s.url
  }
}

/** The project's rss sources as circles. A tap lists that source's newest items under them. */
export default function SourceCircles({ projectId, sources }: { projectId: string; sources: CircleSource[] }) {
  const rss = sources.filter((s) => s.kind === 'rss')
  const [open, setOpen] = useState<string | null>(null)
  const [items, setItems] = useState<{ ref: string; list: SourceItem[] } | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!open) return
    let live = true
    api<SourceItem[]>(`/projects/${projectId}/sources/${open}/items`)
      .then((list) => live && (setItems({ ref: open, list }), setError(null)))
      .catch((e) => live && setError(errorMessage(e)))
    return () => {
      live = false
    }
  }, [projectId, open])

  if (rss.length === 0) return null
  const loading = open !== null && items?.ref !== open && !error

  return (
    <Box>
      <Stack
        direction="row"
        aria-label={fa.project.sources}
        role="group"
        sx={{ gap: 2, overflowX: 'auto', pb: 1, scrollbarWidth: 'none', '&::-webkit-scrollbar': { display: 'none' } }}
      >
        {rss.map((s) => {
          const on = open === s.id
          return (
            <Box
              key={s.id}
              component="button"
              type="button"
              aria-pressed={on}
              onClick={() => {
                setError(null)
                setOpen(on ? null : s.id)
              }}
              sx={{ all: 'unset', cursor: 'pointer', flexShrink: 0, width: 64, textAlign: 'center' }}
            >
              <Box
                sx={{
                  mx: 'auto',
                  width: 52,
                  height: 52,
                  borderRadius: '50%',
                  border: 2,
                  borderColor: on ? 'primary.main' : 'primary.light',
                  display: 'grid',
                  placeItems: 'center',
                  fontWeight: 700,
                  color: 'primary.dark',
                  bgcolor: 'primary.lighter',
                }}
              >
                {name(s).replace(/^arXiv:\s*/, '').charAt(0)}
              </Box>
              <Typography variant="caption" noWrap sx={{ display: 'block', mt: 0.5 }}>
                {name(s)}
              </Typography>
            </Box>
          )
        })}
      </Stack>
      {open && (
        <Box sx={{ mt: 1 }} aria-label={fa.feed.sourceItems} role="region">
          {error && <Alert severity="error">{error}</Alert>}
          {loading && <Skeleton variant="rounded" height={48} />}
          {items?.ref === open && items.list.length === 0 && (
            <Typography color="text.secondary">{fa.feed.sourceItemsEmpty}</Typography>
          )}
          {items?.ref === open &&
            items.list.map((i) => {
              const date = when(i.published_at)
              const link = i.picked && i.story_id ? `/p/${projectId}/s/${i.story_id}` : null
              return (
                <Stack key={i.url} direction="row" sx={{ alignItems: 'center', gap: 1, py: 1, borderBottom: 1, borderColor: 'divider' }}>
                  {i.picked && <Icon name="spark" titleAccess={fa.feed.picked} sx={{ fontSize: 16, color: 'primary.main' }} />}
                  <Typography sx={{ flexGrow: 1, minWidth: 0, overflowWrap: 'anywhere' }}>
                    {link ? (
                      <Box component={Link} to={link} sx={{ color: 'inherit', textDecoration: 'none', fontWeight: 700 }}>
                        {i.title}
                      </Box>
                    ) : (
                      i.title
                    )}
                  </Typography>
                  {date && (
                    <Typography variant="caption" color="text.secondary" sx={{ flexShrink: 0 }}>
                      {date}
                    </Typography>
                  )}
                </Stack>
              )
            })}
        </Box>
      )}
    </Box>
  )
}
