import Alert from '@mui/material/Alert'
import Avatar from '@mui/material/Avatar'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Chip from '@mui/material/Chip'
import IconButton from '@mui/material/IconButton'
import Link from '@mui/material/Link'
import Skeleton from '@mui/material/Skeleton'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { useEffect, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { api } from '../api'
import AskBox from '../components/AskBox'
import AssistantMenu, { type MenuChoice } from '../components/AssistantMenu'
import AssistantResult, { type AssistAction } from '../components/AssistantResult'
import { type Entry, when } from '../components/FeedRow'
import Icon from '../components/Icon'
import RewriteBox from '../components/RewriteBox'
import StoryActions, { gradient } from '../components/StoryActions'
import { fa } from '../fa'
import { readingText } from '../theme'
import { errorMessage, useAction } from '../useAction'

type View = { kind: 'ask' } | { kind: 'rewrite' } | { kind: 'assist'; action: AssistAction } | null

/** The route page: one post on its own. */
export default function PostRoute() {
  const { id = '', storyId = '' } = useParams()
  return <Post key={`${id}/${storyId}`} projectId={id} storyId={storyId} />
}

/**
 * One post: source, title, picture, the summary, the button to the source, actions, the other links and the assistant.
 * The article's full text is never shown. In the wide feed `live` carries the list's copy of the entry so likes made
 * with the keyboard show here, and `onChange` keeps the list in step.
 */
export function Post({
  projectId,
  storyId,
  live,
  onChange,
}: {
  projectId: string
  storyId: string
  live?: Entry
  onChange?: (entry: Entry) => void
}) {
  const navigate = useNavigate()
  const [fetched, setFetched] = useState<Entry | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [pictureFailed, setPictureFailed] = useState(false)
  const [menu, setMenu] = useState<HTMLElement | null>(null)
  const [view, setView] = useState<View>(null)
  const [answer, setAnswer] = useState<string | null>(null)
  const assist = useAction()
  const seenFor = useRef<string | null>(null)
  const base = `/projects/${projectId}/stories/${storyId}`

  useEffect(() => {
    let alive = true
    api<Entry>(base)
      .then((e) => {
        if (!alive) return
        setFetched(e)
        if (seenFor.current === base) return
        seenFor.current = base
        api(`${base}/seen`, { method: 'POST' })
          .then(() => alive && onChange?.({ ...e, seen: true }))
          .catch(() => {}) // reading is not blocked by a failed read-mark
      })
      .catch((e) => alive && setError(errorMessage(e)))
    return () => {
      alive = false
    }
    // onChange comes from the parent and changes every render; the post is loaded once per story.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [base])

  if (error) return <Alert severity="error">{error}</Alert>
  if (!fetched) return <Skeleton variant="rounded" height={320} sx={{ borderRadius: '12px' }} />

  const entry: Entry = live ? { ...fetched, liked: live.liked, reaction: live.reaction, seen: live.seen } : fetched
  const update = (e: Entry) => {
    setFetched(e)
    onChange?.(e)
  }
  const first = entry.links[0]
  const source = entry.links.find((l) => l.source)?.source ?? first?.title ?? ''
  const date = when(entry.published_at)
  const picture = entry.image?.startsWith('https://') && !pictureFailed ? entry.image : null
  const others = entry.links.slice(1)

  function run(action: AssistAction) {
    setView({ kind: 'assist', action })
    setAnswer(null)
    assist.run(async () => {
      const r = await api<{ text: string }>(`${base}/assist`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action }),
      })
      setAnswer(r.text)
    })
  }

  function pick(choice: MenuChoice) {
    if (choice === 'ask' || choice === 'rewrite') setView({ kind: choice })
    else run(choice)
  }

  return (
    <Stack component="article" spacing={2}>
      {!live && (
        <Box>
          <Button startIcon={<Icon name="forward" />} onClick={() => navigate(-1)} sx={{ color: 'text.secondary' }}>
            {fa.post.back}
          </Button>
        </Box>
      )}

      <Stack direction="row" sx={{ alignItems: 'center', gap: 1, minWidth: 0 }}>
        {source && (
          <Avatar sx={{ width: 32, height: 32, fontSize: '0.85rem', fontWeight: 700, bgcolor: 'primary.lighter', color: 'primary.dark' }}>
            {source.replace(/^arXiv:\s*/, '').charAt(0)}
          </Avatar>
        )}
        <Typography variant="body2" noWrap sx={{ fontWeight: 700, minWidth: 0 }}>
          {source}
        </Typography>
        {date && (
          <Typography variant="caption" color="text.secondary" sx={{ flexShrink: 0 }}>
            {date}
          </Typography>
        )}
        {entry.outside && (
          <Chip size="small" icon={<Icon name="spark" sx={{ fontSize: 14 }} />} label={fa.feed.outside} color="info" variant="outlined" />
        )}
      </Stack>

      <Typography variant="h1" component="h1" sx={{ overflowWrap: 'anywhere' }}>
        {entry.title}
      </Typography>

      {picture && (
        <Box sx={{ aspectRatio: '16 / 9', borderRadius: '12px', overflow: 'hidden', bgcolor: 'action.hover' }}>
          <Box
            component="img"
            src={picture}
            alt=""
            referrerPolicy="no-referrer"
            onError={() => setPictureFailed(true)}
            sx={{ width: '100%', height: '100%', objectFit: 'cover', display: 'block' }}
          />
        </Box>
      )}

      <Typography sx={{ ...readingText, overflowWrap: 'anywhere' }}>{entry.summary}</Typography>

      {first && (
        <Button
          component="a"
          href={first.url}
          target="_blank"
          rel="noopener noreferrer"
          variant="outlined"
          startIcon={<Icon name="external" />}
          sx={{ alignSelf: 'flex-start' }}
        >
          {fa.post.readFull(source)}
        </Button>
      )}

      <Box>
        <StoryActions
          projectId={projectId}
          entry={entry}
          onChange={update}
          assistant={
            <IconButton
              aria-label={fa.feed.assistant}
              aria-haspopup="menu"
              onClick={(e) => setMenu(e.currentTarget)}
              sx={{ width: 36, height: 36, color: '#fff', backgroundImage: gradient, '&:hover': { backgroundImage: gradient, opacity: 0.9 } }}
            >
              <Icon name="spark" sx={{ fontSize: 20 }} />
            </IconButton>
          }
        />
      </Box>

      {others.length > 0 && (
        <Box>
          <Typography variant="h3" component="h2" sx={{ mb: 1 }}>
            {fa.post.othersTitle(others.length)}
          </Typography>
          {others.map((l) => (
            <Stack
              key={l.url}
              direction="row"
              component={Link}
              href={l.url}
              target="_blank"
              rel="noopener noreferrer"
              underline="none"
              sx={{ alignItems: 'center', gap: 1.5, py: 1.25, borderTop: 1, borderColor: 'divider', color: 'text.primary' }}
            >
              <Typography variant="body2" sx={{ fontWeight: 700, flexShrink: 0 }}>
                {l.source ?? ''}
              </Typography>
              <Typography variant="body2" color="text.secondary" noWrap sx={{ flexGrow: 1, minWidth: 0 }}>
                {l.title}
              </Typography>
              <Icon name="external" sx={{ fontSize: 18, color: 'text.secondary' }} />
            </Stack>
          ))}
        </Box>
      )}

      <Stack direction="row" role="group" aria-label={fa.assistant.chips} sx={{ gap: 1, flexWrap: 'wrap' }}>
        {(['summary', 'notes', 'why'] as const).map((action) => (
          <Chip
            key={action}
            icon={<Icon name="spark" sx={{ fontSize: 16 }} />}
            label={action === 'why' ? fa.assistant.why.chip : fa.assistant[action].label}
            onClick={() => run(action)}
            disabled={assist.busy}
            variant="outlined"
          />
        ))}
      </Stack>

      {view?.kind === 'assist' && (
        <AssistantResult action={view.action} text={answer} busy={assist.busy} error={assist.error} />
      )}
      {(view?.kind === 'ask' || view?.kind === 'rewrite') && (
        <Stack spacing={1} sx={{ p: 2, borderRadius: '12px', bgcolor: 'action.hover' }}>
          <Stack direction="row" sx={{ alignItems: 'center', justifyContent: 'space-between' }}>
            <Typography sx={{ fontWeight: 700 }}>{fa.assistant[view.kind].label}</Typography>
            <Button size="small" onClick={() => setView(null)}>
              {fa.post.closePanel}
            </Button>
          </Stack>
          {view.kind === 'ask' ? (
            <AskBox projectId={projectId} storyId={storyId} />
          ) : (
            <RewriteBox projectId={projectId} storyId={storyId} />
          )}
        </Stack>
      )}

      <AssistantMenu anchor={menu} kept={entry.reaction === 'add'} onClose={() => setMenu(null)} onPick={pick} />
    </Stack>
  )
}
