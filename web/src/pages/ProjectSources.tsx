import Alert from '@mui/material/Alert'
import Avatar from '@mui/material/Avatar'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import CircularProgress from '@mui/material/CircularProgress'
import Dialog from '@mui/material/Dialog'
import DialogActions from '@mui/material/DialogActions'
import DialogContent from '@mui/material/DialogContent'
import DialogContentText from '@mui/material/DialogContentText'
import DialogTitle from '@mui/material/DialogTitle'
import IconButton from '@mui/material/IconButton'
import MenuItem from '@mui/material/MenuItem'
import Stack from '@mui/material/Stack'
import TextField from '@mui/material/TextField'
import Typography from '@mui/material/Typography'
import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { api } from '../api'
import Icon from '../components/Icon'
import { fa } from '../fa'
import { errorMessage, useAction } from '../useAction'
import type { ProjectSummary } from './Projects'

type Source = { id: string; kind: 'rss' | 'item'; url: string; title: string | null }
type Detail = ProjectSummary & { sources: Source[] }

const JSON_HEADERS = { 'Content-Type': 'application/json' }

function hostOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}

function SourceRow({
  projectId,
  source,
  name,
  onRemoved,
}: {
  projectId: string
  source: Source
  name: string | undefined
  onRemoved: () => void
}) {
  const remove = useAction()
  const host = hostOf(source.url)
  // RSS: the catalog name (or the site) first, the feed address below. Single item: its title, then the site.
  const label = source.title || name || host
  const detail = source.kind === 'rss' ? source.url : host
  return (
    <Box sx={{ py: 1.25 }}>
      <Stack direction="row" spacing={1.5} sx={{ alignItems: 'center' }}>
        <Avatar variant="rounded" sx={{ width: 36, height: 36, borderRadius: '10px', bgcolor: 'action.hover', color: 'primary.main' }}>
          <Icon name={source.kind === 'rss' ? 'globe' : 'external'} sx={{ fontSize: 18 }} />
        </Avatar>
        <Box sx={{ flexGrow: 1, minWidth: 0 }}>
          <Typography variant="body2" sx={{ fontWeight: 700, display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden' }}>
            {label}
          </Typography>
          <Typography variant="caption" color="text.secondary" component="div" noWrap dir="ltr" sx={{ textAlign: 'right' }}>
            {detail}
          </Typography>
        </Box>
        <IconButton
          aria-label={fa.sources.remove}
          title={fa.sources.remove}
          size="small"
          disabled={remove.busy}
          onClick={() =>
            remove
              .run(async () => {
                await api(`/projects/${projectId}/sources/${source.id}`, { method: 'DELETE' })
              })
              .then((ok) => ok && onRemoved())
          }
          sx={{ color: 'text.secondary', '&:hover': { color: 'error.main' } }}
        >
          {remove.busy ? <CircularProgress size={16} color="inherit" /> : <Icon name="close" sx={{ fontSize: 18 }} />}
        </IconButton>
      </Stack>
      {remove.error && <Alert severity="error" sx={{ mt: 1 }}>{remove.error}</Alert>}
    </Box>
  )
}

export default function ProjectSources() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const [project, setProject] = useState<Detail | null>(null)
  const [names, setNames] = useState<Record<string, string>>({})
  useEffect(() => {
    let live = true
    // Catalog names make RSS sources readable; without them the site name is shown.
    api<{ url: string; title: string }[]>('/catalog')
      .then((list) => live && setNames(Object.fromEntries(list.map((c) => [c.url, c.title]))))
      .catch(() => {})
    return () => {
      live = false
    }
  }, [])
  const [loadError, setLoadError] = useState<string | null>(null)
  const [title, setTitle] = useState('')
  const [topic, setTopic] = useState('')
  const [visibility, setVisibility] = useState<'public' | 'private'>('public')
  const [saved, setSaved] = useState(false)
  const [kind, setKind] = useState<'rss' | 'item'>('rss')
  const [url, setUrl] = useState('')
  const [confirming, setConfirming] = useState(false)
  const save = useAction()
  const add = useAction()
  const del = useAction()

  function adopt(p: Detail) {
    setProject(p)
    setTitle(p.title)
    setTopic(p.topic)
    setVisibility(p.visibility)
  }

  useEffect(() => {
    let live = true
    api<Detail>(`/projects/${id}`)
      .then((p) => live && adopt(p))
      .catch((e) => live && setLoadError(errorMessage(e)))
    return () => {
      live = false
    }
  }, [id])

  if (loadError) return <Alert severity="error">{loadError}</Alert>
  if (!project) {
    return (
      <Box sx={{ display: 'flex', justifyContent: 'center', py: 6 }}>
        <CircularProgress aria-label={fa.loading} />
      </Box>
    )
  }

  const titleOk = title.trim().length >= 3 && title.trim().length <= 80
  const topicOk = topic.trim().length >= 10 && topic.trim().length <= 500
  const changed = title.trim() !== project.title || topic.trim() !== project.topic || visibility !== project.visibility

  async function saveChanges() {
    if (!titleOk || !topicOk) return
    setSaved(false)
    const ok = await save.run(async () => {
      const body: Record<string, string> = {}
      if (title.trim() !== project!.title) body.title = title.trim()
      if (topic.trim() !== project!.topic) body.topic = topic.trim()
      if (visibility !== project!.visibility) body.visibility = visibility
      adopt(await api<Detail>(`/projects/${id}`, { method: 'PATCH', headers: JSON_HEADERS, body: JSON.stringify(body) }))
    })
    setSaved(ok)
  }

  async function addSource() {
    const value = url.trim()
    if (!value) return
    const ok = await add.run(async () => {
      const s = await api<Source>(`/projects/${id}/sources`, {
        method: 'POST',
        headers: JSON_HEADERS,
        body: JSON.stringify({ kind, url: value }),
      })
      setProject((p) => p && { ...p, sources: [...p.sources.filter((x) => x.id !== s.id), s] })
    })
    if (ok) setUrl('')
  }

  async function deleteProject() {
    const ok = await del.run(async () => {
      await api(`/projects/${id}`, { method: 'DELETE' })
    })
    if (ok) navigate('/')
    else setConfirming(false)
  }

  return (
    <Stack spacing={3}>
      <Box>
        <Button component={Link} to={`/p/${id}`} size="small" startIcon={<Icon name="back" />} sx={{ px: 0.5, mb: 0.5, color: 'text.secondary' }}>
          {fa.sources.back}
        </Button>
        <Typography variant="h1">{fa.sources.title}</Typography>
        <Typography variant="body2" color="text.secondary">
          {project.title}
        </Typography>
      </Box>

      <Stack spacing={1.5} sx={{ p: { xs: 2, sm: 2.5 }, border: 1, borderColor: 'divider', borderRadius: '12px', bgcolor: 'background.paper' }}>
        <Typography variant="h2">
          {fa.sources.list}
        </Typography>
        {project.sources.length === 0 && <Typography color="text.secondary">{fa.sources.empty}</Typography>}
        {project.sources.map((s) => (
          <SourceRow
            key={s.id}
            projectId={id}
            source={s}
            name={names[s.url]}
            onRemoved={() => setProject((p) => p && { ...p, sources: p.sources.filter((x) => x.id !== s.id) })}
          />
        ))}
        <Stack spacing={1}>
          <TextField select label={fa.sources.kindLabel} value={kind} onChange={(e) => setKind(e.target.value as 'rss' | 'item')} disabled={add.busy}>
            <MenuItem value="rss">{fa.sources.kindRss}</MenuItem>
            <MenuItem value="item">{fa.sources.kindItem}</MenuItem>
          </TextField>
          <TextField
            label={fa.sources.urlLabel}
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            slotProps={{ htmlInput: { dir: 'ltr', inputMode: 'url' } }}
            disabled={add.busy}
            error={!!add.error}
            helperText={add.error ?? ' '}
            fullWidth
          />
          <Box>
            <Button
              variant="outlined"
              onClick={addSource}
              disabled={add.busy || !url.trim()}
              startIcon={add.busy ? <CircularProgress size={16} color="inherit" /> : undefined}
            >
              {fa.sources.add}
            </Button>
          </Box>
        </Stack>
      </Stack>


      <Stack spacing={1.5} sx={{ p: { xs: 2, sm: 2.5 }, border: 1, borderColor: 'divider', borderRadius: '12px', bgcolor: 'background.paper' }}>
        <Typography variant="h2">
          {fa.sources.settings}
        </Typography>
        <TextField
          label={fa.newProject.titleLabel}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          error={!titleOk}
          helperText={!titleOk ? fa.newProject.titleInvalid : ' '}
          disabled={save.busy}
          fullWidth
        />
        <TextField
          label={fa.newProject.topicLabel}
          value={topic}
          onChange={(e) => setTopic(e.target.value)}
          error={!topicOk}
          helperText={!topicOk ? fa.newProject.topicInvalid : ' '}
          disabled={save.busy}
          multiline
          minRows={3}
          fullWidth
        />
        <TextField
          select
          label={fa.sources.visibilityLabel}
          value={visibility}
          onChange={(e) => setVisibility(e.target.value as 'public' | 'private')}
          disabled={save.busy}
        >
          <MenuItem value="public">{fa.visibility.public}</MenuItem>
          <MenuItem value="private">{fa.visibility.private}</MenuItem>
        </TextField>
        {save.error && <Alert severity="error">{save.error}</Alert>}
        {saved && !changed && <Alert severity="success">{fa.sources.saved}</Alert>}
        <Box>
          <Button
            variant="contained"
            onClick={saveChanges}
            disabled={save.busy || !changed || !titleOk || !topicOk}
            startIcon={save.busy ? <CircularProgress size={16} color="inherit" /> : undefined}
          >
            {fa.sources.save}
          </Button>
        </Box>
      </Stack>


      <Stack spacing={1} sx={{ alignItems: 'flex-start' }}>
        <Button color="error" variant="outlined" onClick={() => setConfirming(true)}>
          {fa.sources.delete}
        </Button>
        {del.error && <Alert severity="error">{del.error}</Alert>}
      </Stack>

      <Dialog open={confirming} onClose={() => !del.busy && setConfirming(false)}>
        <DialogTitle>{fa.sources.deleteTitle(project.title)}</DialogTitle>
        <DialogContent>
          <DialogContentText>{fa.sources.deleteText}</DialogContentText>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setConfirming(false)} disabled={del.busy}>
            {fa.sources.cancel}
          </Button>
          <Button
            color="error"
            variant="contained"
            onClick={deleteProject}
            disabled={del.busy}
            startIcon={del.busy ? <CircularProgress size={16} color="inherit" /> : undefined}
          >
            {fa.sources.deleteConfirm}
          </Button>
        </DialogActions>
      </Dialog>
    </Stack>
  )
}
