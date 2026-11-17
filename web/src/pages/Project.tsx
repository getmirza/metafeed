import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Checkbox from '@mui/material/Checkbox'
import Chip from '@mui/material/Chip'
import CircularProgress from '@mui/material/CircularProgress'
import Dialog from '@mui/material/Dialog'
import DialogActions from '@mui/material/DialogActions'
import DialogContent from '@mui/material/DialogContent'
import DialogContentText from '@mui/material/DialogContentText'
import DialogTitle from '@mui/material/DialogTitle'
import IconButton from '@mui/material/IconButton'
import Stack from '@mui/material/Stack'
import Switch from '@mui/material/Switch'
import TextField from '@mui/material/TextField'
import ToggleButton from '@mui/material/ToggleButton'
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup'
import Typography from '@mui/material/Typography'
import { type ReactNode, useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { api } from '../api'
import Icon from '../components/Icon'
import SourceRow from '../components/SourceRow'
import { fa } from '../fa'
import { errorMessage, useAction } from '../useAction'

const t = fa.projectPage
const JSON_HEADERS = { 'Content-Type': 'application/json' }
const MAX_SOURCES = 30
const WIDE = '@media (min-width:1100px)'

type Visibility = 'public' | 'private'
type Source = { id: string; kind: 'rss' | 'item'; url: string; title: string | null; week_items?: number; week_picked?: number }
type Settings = { outside_enabled: boolean; feed_cap: number; in_all_feed: boolean }
type Detail = {
  id: string
  title: string
  topic: string
  visibility: Visibility
  settings: Settings
  sources: Source[]
  week: { items: number; picked: number; saved: number }
}
type CatalogRow = { id: string; title: string | null; url: string; lang: string | null; match?: number }

const fmt = (n: number) => n.toLocaleString('fa-IR')
const titleOk = (v: string) => v.trim().length >= 3 && v.trim().length <= 80
const topicOk = (v: string) => v.trim().length >= 10 && v.trim().length <= 500
const sameUrl = (a: string, b: string) => a.replace(/\/+$/, '') === b.replace(/\/+$/, '')

function hostOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}

function validUrl(value: string): boolean {
  try {
    const u = new URL(value.trim())
    return u.protocol === 'http:' || u.protocol === 'https:'
  } catch {
    return false
  }
}

function Heading({ children, hint }: { children: ReactNode; hint?: string }) {
  return (
    <Stack direction="row" sx={{ alignItems: 'baseline', gap: 1, pt: 1 }}>
      <Typography variant="h2">{children}</Typography>
      {hint && (
        <Typography variant="caption" color="text.secondary">
          {hint}
        </Typography>
      )}
    </Stack>
  )
}

function Panel({ children }: { children: ReactNode }) {
  return <Stack spacing={1} sx={{ p: 2, border: 1, borderColor: 'divider', borderRadius: '12px', bgcolor: 'background.paper' }}>{children}</Stack>
}

function BackLink({ to, children }: { to: string; children: ReactNode }) {
  return (
    <Button component={Link} to={to} size="small" startIcon={<Icon name="back" />} sx={{ px: 0.5, color: 'text.secondary', alignSelf: 'flex-start' }}>
      {children}
    </Button>
  )
}

function VisibilitySwitch({ value, onChange, disabled }: { value: Visibility; onChange: (v: Visibility) => void; disabled?: boolean }) {
  return (
    <ToggleButtonGroup exclusive size="small" value={value} disabled={disabled} aria-label={t.visibilityLabel} onChange={(_, v: Visibility | null) => v && onChange(v)}>
      <ToggleButton value="private">{t.private}</ToggleButton>
      <ToggleButton value="public">{t.public}</ToggleButton>
    </ToggleButtonGroup>
  )
}

/** The box where a URL is pasted. An API error thrown by `onAdd` shows under the box. */
function PasteBox({ onAdd }: { onAdd: (url: string) => Promise<void> }) {
  const [value, setValue] = useState('')
  const [invalid, setInvalid] = useState(false)
  const add = useAction()

  async function submit() {
    const url = value.trim()
    if (!url) return
    if (!validUrl(url)) return setInvalid(true)
    setInvalid(false)
    if (await add.run(() => onAdd(url))) setValue('')
  }

  return (
    <Stack direction="row" spacing={1} sx={{ alignItems: 'flex-start', pt: 1 }}>
      <TextField
        label={t.pasteLabel}
        value={value}
        onChange={(e) => setValue(e.target.value)}
        onKeyDown={(e) => e.key === 'Enter' && submit()}
        error={invalid || !!add.error}
        helperText={invalid ? t.pasteInvalid : (add.error ?? ' ')}
        slotProps={{ htmlInput: { dir: 'ltr', inputMode: 'url' } }}
        disabled={add.busy}
        fullWidth
      />
      <Button variant="outlined" onClick={submit} disabled={add.busy || !value.trim()} startIcon={<Icon name="add" />} sx={{ whiteSpace: 'nowrap', mt: 1 }}>
        {t.pasteAdd}
      </Button>
    </Stack>
  )
}

function DeleteDialog({ title, open, onClose, onConfirm, busy, error }: { title: string; open: boolean; onClose: () => void; onConfirm: () => void; busy: boolean; error: string | null }) {
  const [typed, setTyped] = useState('')
  return (
    <Dialog open={open} onClose={() => !busy && onClose()}>
      <DialogTitle>{t.deleteTitle(title)}</DialogTitle>
      <DialogContent>
        <DialogContentText sx={{ mb: 2 }}>{t.deleteText}</DialogContentText>
        <TextField label={t.titleLabel} value={typed} onChange={(e) => setTyped(e.target.value)} fullWidth autoFocus />
        {error && <Alert severity="error" sx={{ mt: 1 }}>{error}</Alert>}
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} disabled={busy}>
          {t.cancel}
        </Button>
        <Button color="error" variant="contained" onClick={onConfirm} disabled={busy || typed.trim() !== title} startIcon={busy ? <CircularProgress size={16} color="inherit" /> : undefined}>
          {t.deleteConfirm}
        </Button>
      </DialogActions>
    </Dialog>
  )
}

function ExistingProject({ id }: { id: string }) {
  const navigate = useNavigate()
  const [state, setState] = useState<{ detail: Detail; owner: boolean } | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [suggestions, setSuggestions] = useState<CatalogRow[]>([])
  const [draftTitle, setDraftTitle] = useState<string | null>(null)
  const [draftTopic, setDraftTopic] = useState<string | null>(null)
  const [confirming, setConfirming] = useState(false)
  const save = useAction()
  const follow = useAction()
  const del = useAction()

  useEffect(() => {
    let live = true
    Promise.all([api<Detail>(`/projects/${id}`), api<{ id: string }[]>('/projects')])
      .then(([detail, mine]) => live && setState({ detail, owner: mine.some((p) => p.id === id) }))
      .catch((e) => live && setLoadError(errorMessage(e)))
    return () => {
      live = false
    }
  }, [id])

  const topic = state?.detail.topic
  const owner = state?.owner ?? false
  useEffect(() => {
    if (!topic || !owner) return
    let live = true
    api<CatalogRow[]>(`/catalog?topic=${encodeURIComponent(topic)}`)
      .then((rows) => live && setSuggestions(rows))
      .catch(() => {}) // suggestions are optional
    return () => {
      live = false
    }
  }, [topic, owner])

  if (loadError) return <Alert severity="error">{loadError}</Alert>
  if (!state) {
    return (
      <Box sx={{ display: 'flex', justifyContent: 'center', py: 6 }}>
        <CircularProgress aria-label={fa.loading} />
      </Box>
    )
  }
  const { detail } = state
  const editable = state.owner
  const feeds = detail.sources.filter((s) => s.kind === 'rss')
  const offered = suggestions
    .filter((r) => (r.match ?? 0) > 0 && !detail.sources.some((s) => sameUrl(s.url, r.url)))
    .slice(0, 5)

  const patch = (body: object) =>
    save.run(async () => {
      const d = await api<Detail>(`/projects/${id}`, { method: 'PATCH', headers: JSON_HEADERS, body: JSON.stringify(body) })
      setState((s) => s && { ...s, detail: d })
    })
  const patchSetting = (key: keyof Settings, value: boolean | number) => patch({ settings: { [key]: value } })
  const refresh = async () => {
    const d = await api<Detail>(`/projects/${id}`)
    setState((s) => s && { ...s, detail: d })
  }
  const addSource = async (url: string) => {
    await api(`/projects/${id}/sources`, { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify({ kind: 'rss', url }) })
    await refresh()
  }
  const removeSource = async (sourceId: string) => {
    await api(`/projects/${id}/sources/${sourceId}`, { method: 'DELETE' })
    await refresh()
  }

  async function commitTitle() {
    if (draftTitle === null) return
    const value = draftTitle.trim()
    if (!titleOk(value)) return
    setDraftTitle(null)
    if (value !== detail.title) await patch({ title: value })
  }

  async function commitTopic() {
    if (draftTopic === null || !topicOk(draftTopic)) return
    const value = draftTopic.trim()
    if (value === detail.topic || (await patch({ topic: value }))) setDraftTopic(null)
  }

  async function deleteProject() {
    if (await del.run(async () => api(`/projects/${id}`, { method: 'DELETE' }))) navigate('/')
    else setConfirming(false)
  }

  const shownTitle = draftTitle ?? detail.title
  const cap = detail.settings.feed_cap
  const totalPicked = feeds.reduce((n, s) => n + (s.week_picked ?? 0), 0)

  const head = (
    <Stack spacing={1.5}>
      <Stack direction="row" spacing={1.5} sx={{ alignItems: 'flex-start' }}>
        {editable ? (
          <TextField
            label={t.titleLabel}
            value={shownTitle}
            onChange={(e) => setDraftTitle(e.target.value)}
            onBlur={commitTitle}
            error={!titleOk(shownTitle)}
            helperText={titleOk(shownTitle) ? ' ' : t.titleInvalid}
            slotProps={{ htmlInput: { maxLength: 80 } }}
            fullWidth
          />
        ) : (
          <Typography variant="h1" sx={{ flexGrow: 1 }}>
            {detail.title}
          </Typography>
        )}
        {editable ? (
          <Box sx={{ pt: 1 }}>
            <VisibilitySwitch value={detail.visibility} onChange={(v) => patch({ visibility: v })} disabled={save.busy} />
          </Box>
        ) : (
          <Chip label={detail.visibility === 'public' ? t.public : t.private} size="small" />
        )}
      </Stack>
      {save.error && <Alert severity="error">{save.error}</Alert>}
      <Box>
        <Stack direction="row" sx={{ alignItems: 'center', gap: 1 }}>
          <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 700 }}>
            {t.topicLabel}
          </Typography>
          {editable && draftTopic === null && (
            <Button size="small" onClick={() => setDraftTopic(detail.topic)}>
              {t.topicEdit}
            </Button>
          )}
        </Stack>
        {draftTopic === null ? (
          <Typography>{detail.topic}</Typography>
        ) : (
          <Stack spacing={1}>
            <TextField
              label={t.topicLabel}
              value={draftTopic}
              onChange={(e) => setDraftTopic(e.target.value)}
              error={!topicOk(draftTopic)}
              helperText={topicOk(draftTopic) ? ' ' : t.topicInvalid}
              slotProps={{ htmlInput: { maxLength: 500 } }}
              multiline
              minRows={3}
              fullWidth
              autoFocus
            />
            <Stack direction="row" spacing={1}>
              <Button variant="contained" size="small" onClick={commitTopic} disabled={save.busy || !topicOk(draftTopic)}>
                {t.topicSave}
              </Button>
              <Button size="small" onClick={() => setDraftTopic(null)} disabled={save.busy}>
                {t.topicCancel}
              </Button>
            </Stack>
          </Stack>
        )}
      </Box>
      <Stack direction="row" spacing={1}>
        {[
          [detail.week.items, t.weekItems],
          [detail.week.picked, t.weekPicked],
          [detail.week.saved, t.weekSaved],
        ].map(([n, label]) => (
          <Box key={label} sx={{ flex: 1, p: 1.25, borderRadius: '10px', bgcolor: 'action.hover', textAlign: 'center' }}>
            <Typography sx={{ fontWeight: 700, fontSize: '1.1rem' }}>{fmt(n as number)}</Typography>
            <Typography variant="caption" color="text.secondary">
              {label}
            </Typography>
          </Box>
        ))}
      </Stack>
    </Stack>
  )

  const following = (
    <Stack>
      <Heading hint={t.followingCount(feeds.length)}>{t.following}</Heading>
      {feeds.length === 0 && <Typography color="text.secondary">{t.followingEmpty}</Typography>}
      {feeds.map((s) => (
        <SourceRow
          key={s.id}
          title={s.title || hostOf(s.url)}
          detail={t.sourceWeek(s.week_items ?? 0, s.week_picked ?? 0)}
          share={totalPicked > 0 ? Math.round(((s.week_picked ?? 0) / totalPicked) * 100) : 0}
          onRemove={editable ? () => removeSource(s.id) : undefined}
        />
      ))}
      {editable && <PasteBox onAdd={addSource} />}
    </Stack>
  )

  const suggested =
    editable && offered.length > 0 ? (
      <Stack>
        <Heading>{t.suggestTitle}</Heading>
        {follow.error && <Alert severity="error">{follow.error}</Alert>}
        {offered.map((r) => (
          <SourceRow
            key={r.id}
            title={r.title || hostOf(r.url)}
            detail={hostOf(r.url)}
            action={
              <Button size="small" variant="outlined" disabled={follow.busy} onClick={() => follow.run(() => addSource(r.url))}>
                {t.follow}
              </Button>
            }
          />
        ))}
      </Stack>
    ) : null

  const setting = (label: string, help: string, control: ReactNode) => (
    <Stack direction="row" spacing={1} sx={{ alignItems: 'center', py: 0.5 }}>
      <Box sx={{ flexGrow: 1 }}>
        <Typography sx={{ fontWeight: 700 }}>{label}</Typography>
        <Typography variant="caption" color="text.secondary">
          {help}
        </Typography>
      </Box>
      {control}
    </Stack>
  )
  const lock = !editable || save.busy
  const settings = (
    <Stack>
      <Heading>{t.settingsTitle}</Heading>
      {setting(
        t.outside,
        t.outsideHelp,
        <Switch checked={detail.settings.outside_enabled} disabled={lock} onChange={(_, v) => patchSetting('outside_enabled', v)} slotProps={{ input: { 'aria-label': t.outside } }} />,
      )}
      {setting(
        t.feedCap,
        t.feedCapHelp,
        <Stack direction="row" sx={{ alignItems: 'center' }}>
          <IconButton aria-label={t.feedCapMore} disabled={lock || cap >= 15} onClick={() => patchSetting('feed_cap', cap + 1)}>
            <Icon name="add" sx={{ fontSize: 18 }} />
          </IconButton>
          <Typography component="output" aria-label={t.feedCap} sx={{ minWidth: 24, textAlign: 'center', fontWeight: 700 }}>
            {fmt(cap)}
          </Typography>
          <IconButton aria-label={t.feedCapLess} disabled={lock || cap <= 3} onClick={() => patchSetting('feed_cap', cap - 1)}>
            <Box component="span" aria-hidden sx={{ width: 14, height: 2, bgcolor: 'currentColor', borderRadius: 1 }} />
          </IconButton>
        </Stack>,
      )}
      {setting(
        t.inAll,
        t.inAllHelp,
        <Switch checked={detail.settings.in_all_feed} disabled={lock} onChange={(_, v) => patchSetting('in_all_feed', v)} slotProps={{ input: { 'aria-label': t.inAll } }} />,
      )}
    </Stack>
  )

  const remove = editable ? (
    <Box>
      <Button color="error" variant="outlined" onClick={() => setConfirming(true)}>
        {t.deleteProject}
      </Button>
      <DeleteDialog title={detail.title} open={confirming} onClose={() => setConfirming(false)} onConfirm={deleteProject} busy={del.busy} error={del.error} />
    </Box>
  ) : null

  return (
    <Stack spacing={2}>
      <BackLink to={`/p/${id}`}>{t.backToProject}</BackLink>
      {!editable && <Alert severity="info">{t.readOnly}</Alert>}
      <Box sx={{ display: 'grid', gap: 2, gridTemplateColumns: '1fr', [WIDE]: { gridTemplateColumns: 'minmax(0,1fr) 340px', alignItems: 'start' } }}>
        <Stack spacing={2}>
          {head}
          {following}
          {suggested}
        </Stack>
        <Stack spacing={2}>
          <Panel>{settings}</Panel>
          {remove}
        </Stack>
      </Box>
    </Stack>
  )
}

function NewProject() {
  const navigate = useNavigate()
  const [title, setTitle] = useState('')
  const [topic, setTopic] = useState('')
  const [visibility, setVisibility] = useState<Visibility>('private')
  const [rows, setRows] = useState<CatalogRow[]>([])
  const [rowsError, setRowsError] = useState<string | null>(null)
  const [checked, setChecked] = useState<string[]>([])
  const [pasted, setPasted] = useState<string[]>([])
  const [showErrors, setShowErrors] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const touched = useRef(false)
  const finish = useAction()
  // Progress survives a failed attempt, so a retry never makes a second project or source.
  const created = useRef<string | null>(null)
  const [createdId, setCreatedId] = useState<string | null>(null)
  const added = useRef(new Set<string>())

  const wanted = topic.trim()
  const searchable = wanted.length >= 10 && wanted.length <= 500
  useEffect(() => {
    if (!searchable) return
    let live = true
    const timer = setTimeout(() => {
      api<CatalogRow[]>(`/catalog?topic=${encodeURIComponent(wanted)}`)
        .then((list) => {
          if (!live) return
          setRows(list)
          setRowsError(null)
          if (!touched.current) setChecked(list.filter((r) => (r.match ?? 0) > 0).slice(0, 3).map((r) => r.url))
        })
        .catch((e) => live && setRowsError(errorMessage(e)))
    }, 600)
    return () => {
      live = false
      clearTimeout(timer)
    }
  }, [wanted, searchable])

  const listed: { url: string; title: string }[] = [
    ...(searchable ? rows.slice(0, 10).map((r) => ({ url: r.url, title: r.title || hostOf(r.url) })) : []),
    ...pasted.filter((u) => !rows.some((r) => sameUrl(r.url, u))).map((u) => ({ url: u, title: hostOf(u) })),
  ]
  const urls = listed.filter((r) => checked.includes(r.url)).map((r) => r.url)

  function toggle(url: string) {
    touched.current = true
    setFormError(null)
    setChecked((c) => (c.includes(url) ? c.filter((u) => u !== url) : [...c, url]))
  }

  async function paste(url: string) {
    if (listed.length >= MAX_SOURCES && !listed.some((r) => sameUrl(r.url, url))) return setFormError(t.tooMany)
    touched.current = true
    if (!listed.some((r) => sameUrl(r.url, url))) setPasted((p) => [...p, url])
    setChecked((c) => (c.includes(url) ? c : [...c, url]))
  }

  async function submit() {
    setShowErrors(true)
    if (!titleOk(title) || !topicOk(topic)) return
    if (urls.length === 0) return setFormError(t.noSources)
    if (urls.length > MAX_SOURCES) return setFormError(t.tooMany)
    setFormError(null)
    const ok = await finish.run(async () => {
      if (!created.current) {
        const p = await api<{ id: string }>('/projects', {
          method: 'POST',
          headers: JSON_HEADERS,
          body: JSON.stringify({ title: title.trim(), topic: topic.trim(), visibility }),
        })
        created.current = p.id
        setCreatedId(p.id)
      }
      for (const url of urls) {
        if (added.current.has(url)) continue
        await api(`/projects/${created.current}/sources`, { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify({ kind: 'rss', url }) })
        added.current.add(url)
      }
      await api(`/projects/${created.current}/run`, { method: 'POST' })
    })
    if (ok && created.current) navigate(`/p/${created.current}`)
  }

  return (
    <Stack spacing={2}>
      <BackLink to="/">{t.newTitle}</BackLink>
      <Stack direction="row" spacing={1.5} sx={{ alignItems: 'flex-start' }}>
        <TextField
          label={t.titleLabel}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          error={showErrors && !titleOk(title)}
          helperText={showErrors && !titleOk(title) ? t.titleInvalid : ' '}
          slotProps={{ htmlInput: { maxLength: 80 } }}
          disabled={finish.busy}
          fullWidth
        />
        <Box sx={{ pt: 1 }}>
          <VisibilitySwitch value={visibility} onChange={setVisibility} disabled={finish.busy} />
        </Box>
      </Stack>
      <TextField
        label={t.newTopicLabel}
        value={topic}
        onChange={(e) => setTopic(e.target.value)}
        error={showErrors && !topicOk(topic)}
        helperText={showErrors && !topicOk(topic) ? t.topicInvalid : t.newTopicHelp}
        slotProps={{ htmlInput: { maxLength: 500 } }}
        disabled={finish.busy}
        multiline
        minRows={3}
        fullWidth
        autoFocus
      />

      <Stack>
        <Heading>{t.catalogTitle}</Heading>
        {!searchable && pasted.length === 0 && <Typography color="text.secondary">{t.catalogHint}</Typography>}
        {rowsError && <Alert severity="error">{rowsError}</Alert>}
        {searchable && !rowsError && rows.length === 0 && pasted.length === 0 && <Typography color="text.secondary">{t.catalogEmpty}</Typography>}
        {listed.map((r) => (
          <SourceRow
            key={r.url}
            title={r.title}
            detail={hostOf(r.url)}
            action={<Checkbox checked={checked.includes(r.url)} onChange={() => toggle(r.url)} disabled={finish.busy} slotProps={{ input: { 'aria-label': r.title } }} />}
          />
        ))}
        <PasteBox onAdd={paste} />
      </Stack>

      {(formError || finish.error) && <Alert severity="error">{formError ?? finish.error}</Alert>}
      <Stack direction="row" spacing={1} sx={{ flexWrap: 'wrap', rowGap: 1 }}>
        <Button variant="contained" onClick={submit} disabled={finish.busy} startIcon={finish.busy ? <CircularProgress size={16} color="inherit" /> : <Icon name="spark" />}>
          {finish.error && createdId ? t.retry : t.build}
        </Button>
        {finish.error && createdId && (
          <Button component={Link} to={`/p/${createdId}`}>
            {t.skipRun}
          </Button>
        )}
      </Stack>
    </Stack>
  )
}

/** One page for a project; with no id in the address it is the same page, empty, and makes a project. */
export default function Project() {
  const { id } = useParams()
  return id ? <ExistingProject key={id} id={id} /> : <NewProject />
}
