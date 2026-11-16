import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Checkbox from '@mui/material/Checkbox'
import CircularProgress from '@mui/material/CircularProgress'
import FormControlLabel from '@mui/material/FormControlLabel'
import IconButton from '@mui/material/IconButton'
import Stack from '@mui/material/Stack'
import TextField from '@mui/material/TextField'
import Typography from '@mui/material/Typography'
import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { api } from '../api'
import { fa } from '../fa'
import { errorMessage, useAction } from '../useAction'

type CatalogFeed = { id: string; title: string | null; url: string; lang: string | null }

const MAX_SOURCES = 30

function validUrl(value: string): boolean {
  try {
    const u = new URL(value.trim())
    return u.protocol === 'http:' || u.protocol === 'https:'
  } catch {
    return false
  }
}

export default function NewProject() {
  const navigate = useNavigate()
  const [step, setStep] = useState<1 | 2>(1)
  const [title, setTitle] = useState('')
  const [topic, setTopic] = useState('')
  const [shown, setShown] = useState(false)
  const [catalog, setCatalog] = useState<CatalogFeed[] | null>(null)
  const [catalogError, setCatalogError] = useState<string | null>(null)
  const [picked, setPicked] = useState<string[]>([])
  const [pasted, setPasted] = useState<string[]>([])
  const [paste, setPaste] = useState('')
  const [pasteError, setPasteError] = useState<string | null>(null)
  const [stepError, setStepError] = useState<string | null>(null)
  const finish = useAction()
  // Progress survives a failed attempt, so a retry never creates a second project or source.
  const created = useRef<string | null>(null)
  const [createdId, setCreatedId] = useState<string | null>(null)
  const added = useRef(new Set<string>())

  const titleOk = title.trim().length >= 3 && title.trim().length <= 80
  const topicOk = topic.trim().length >= 10 && topic.trim().length <= 500

  useEffect(() => {
    let live = true
    api<CatalogFeed[]>('/catalog')
      .then((list) => live && setCatalog(list))
      .catch((e) => live && setCatalogError(errorMessage(e)))
    return () => {
      live = false
    }
  }, [])

  const urls = [...picked, ...pasted.filter((u) => !picked.includes(u))]

  function next() {
    setShown(true)
    if (titleOk && topicOk) setStep(2)
  }

  function addPasted() {
    const url = paste.trim()
    if (!validUrl(url)) return setPasteError(fa.newProject.pasteInvalid)
    if (urls.length >= MAX_SOURCES && !urls.includes(url)) return setPasteError(fa.newProject.tooMany)
    setPasteError(null)
    if (!urls.includes(url)) setPasted([...pasted, url])
    setPaste('')
  }

  function toggle(url: string) {
    setStepError(null)
    setPicked(picked.includes(url) ? picked.filter((u) => u !== url) : [...picked, url])
  }

  async function submit() {
    if (urls.length === 0) return setStepError(fa.newProject.noSources)
    if (urls.length > MAX_SOURCES) return setStepError(fa.newProject.tooMany)
    setStepError(null)
    const ok = await finish.run(async () => {
      if (!created.current) {
        const p = await api<{ id: string }>('/projects', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ title: title.trim(), topic: topic.trim() }),
        })
        created.current = p.id
        setCreatedId(p.id)
      }
      for (const url of urls) {
        if (added.current.has(url)) continue
        await api(`/projects/${created.current}/sources`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ kind: 'rss', url }),
        })
        added.current.add(url)
      }
      await api(`/projects/${created.current}/run`, { method: 'POST' })
    })
    if (ok && created.current) navigate(`/p/${created.current}`)
  }

  if (step === 1) {
    return (
      <Stack spacing={3}>
        <Typography variant="h1">
          {fa.newProject.title}
        </Typography>
        <Typography color="text.secondary">{fa.newProject.step1}</Typography>
        <TextField
          label={fa.newProject.titleLabel}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          error={shown && !titleOk}
          helperText={shown && !titleOk ? fa.newProject.titleInvalid : fa.newProject.titleHelp}
          slotProps={{ htmlInput: { maxLength: 80 } }}
          fullWidth
        />
        <TextField
          label={fa.newProject.topicLabel}
          placeholder={fa.newProject.topicPlaceholder}
          value={topic}
          onChange={(e) => setTopic(e.target.value)}
          error={shown && !topicOk}
          helperText={shown && !topicOk ? fa.newProject.topicInvalid : fa.newProject.topicHelp}
          slotProps={{ htmlInput: { maxLength: 500 } }}
          multiline
          minRows={3}
          fullWidth
        />
        <Stack direction="row" spacing={1}>
          <Button variant="contained" onClick={next}>
            {fa.newProject.next}
          </Button>
          <Button component={Link} to="/">
            {fa.sources.cancel}
          </Button>
        </Stack>
      </Stack>
    )
  }

  return (
    <Stack spacing={3}>
      <Typography variant="h1">
        {title.trim()}
      </Typography>
      <Typography color="text.secondary">{fa.newProject.step2}</Typography>

      <Box>
        <Typography variant="h2">
          {fa.newProject.catalogTitle}
        </Typography>
        {catalogError && <Alert severity="error">{catalogError}</Alert>}
        {!catalog && !catalogError && <CircularProgress size={24} aria-label={fa.loading} />}
        {catalog?.length === 0 && <Typography color="text.secondary">{fa.newProject.catalogEmpty}</Typography>}
        <Stack direction="row" sx={{ flexWrap: 'wrap', gap: 1, mt: 1.5 }}>
          {catalog?.map((feed) => {
            const on = picked.includes(feed.url)
            return (
              <FormControlLabel
                key={feed.id}
                control={<Checkbox size="small" checked={on} onChange={() => toggle(feed.url)} sx={{ p: 0.5 }} />}
                label={feed.title || feed.url}
                disabled={finish.busy}
                sx={{
                  m: 0,
                  pl: 1.5,
                  pr: 0.5,
                  py: 0.25,
                  border: 1,
                  borderRadius: 999,
                  borderColor: on ? 'primary.main' : 'divider',
                  bgcolor: on ? 'rgba(7, 93, 240, 0.08)' : 'background.paper',
                  '& .MuiFormControlLabel-label': { fontSize: '0.875rem', fontWeight: on ? 700 : 500 },
                }}
              />
            )
          })}
        </Stack>
      </Box>

      <Stack spacing={1}>
        <Stack direction="row" spacing={1} sx={{ alignItems: 'flex-start' }}>
          <TextField
            label={fa.newProject.pasteLabel}
            value={paste}
            onChange={(e) => setPaste(e.target.value)}
            error={!!pasteError}
            helperText={pasteError ?? fa.newProject.pasteHelp}
            slotProps={{ htmlInput: { dir: 'ltr', inputMode: 'url' } }}
            disabled={finish.busy}
            fullWidth
          />
          <Button variant="outlined" onClick={addPasted} disabled={finish.busy} sx={{ whiteSpace: 'nowrap', mt: 1 }}>
            {fa.newProject.pasteAdd}
          </Button>
        </Stack>
        {pasted.map((url) => (
          <Stack key={url} direction="row" sx={{ alignItems: 'center' }}>
            <Typography dir="ltr" variant="body2" sx={{ flexGrow: 1, overflowWrap: 'anywhere', textAlign: 'left' }}>
              {url}
            </Typography>
            <IconButton
              size="small"
              aria-label={`${fa.newProject.pasteRemove} ${url}`}
              disabled={finish.busy}
              onClick={() => setPasted(pasted.filter((u) => u !== url))}
            >
              ×
            </IconButton>
          </Stack>
        ))}
      </Stack>

      {(stepError || finish.error) && <Alert severity="error">{stepError ?? finish.error}</Alert>}
      <Stack direction="row" spacing={1} sx={{ flexWrap: 'wrap', rowGap: 1 }}>
        <Button variant="outlined" onClick={() => setStep(1)} disabled={finish.busy || !!createdId}>
          {fa.newProject.back}
        </Button>
        <Button
          variant="contained"
          onClick={submit}
          disabled={finish.busy}
          startIcon={finish.busy ? <CircularProgress size={16} color="inherit" /> : undefined}
        >
          {finish.error && createdId ? fa.newProject.retry : fa.newProject.finish}
        </Button>
        {finish.error && createdId && (
          <Button component={Link} to={`/p/${createdId}`}>
            {fa.newProject.skipRun}
          </Button>
        )}
      </Stack>
    </Stack>
  )
}
