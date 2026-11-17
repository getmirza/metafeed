import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import { fa } from '../fa'
import { mockApi } from '../testing'
import Project from './Project'

afterEach(() => vi.unstubAllGlobals())

const t = fa.projectPage
const TOPIC = 'مدل‌های زبانی و کاربردشان'
const topicQuery = `/catalog?topic=${encodeURIComponent(TOPIC)}`

const base = {
  id: 'p1',
  title: 'هوش مصنوعی',
  topic: TOPIC,
  visibility: 'public',
  source_count: 2,
  settings: { outside_enabled: true, feed_cap: 9, in_all_feed: true },
  week: { items: 28, picked: 9, saved: 12 },
  sources: [
    { id: 's1', kind: 'rss', url: 'https://a.example/rss', title: 'آرکایو', week_items: 12, week_picked: 6 },
    { id: 's2', kind: 'rss', url: 'https://b.example/rss', title: null, week_items: 3, week_picked: 0 },
    { id: 's3', kind: 'item', url: 'https://c.example/post', title: 'یک مطلب' },
  ],
}

const catalog = [
  { id: 'c1', title: 'آرکایو', url: 'https://a.example/rss', lang: 'en', match: 3 },
  { id: 'c2', title: 'زومیت', url: 'https://z.example/rss', lang: 'fa', match: 2 },
  { id: 'c3', title: 'بی‌ربط', url: 'https://x.example/rss', lang: 'fa', match: 0 },
]

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/p/:id/settings" element={<Project />} />
        <Route path="/new" element={<Project />} />
        <Route path="/p/:id" element={<div>فید</div>} />
        <Route path="/" element={<div>خانه</div>} />
      </Routes>
    </MemoryRouter>,
  )
}

function ownerApi(extra: Parameters<typeof mockApi>[0] = {}) {
  let detail = structuredClone(base)
  return mockApi({
    'GET /projects/p1': () => ({ body: detail }),
    'GET /projects': { body: [{ id: 'p1' }] },
    [`GET ${topicQuery}`]: { body: catalog },
    'PATCH /projects/p1': (body) => {
      const b = body as { settings?: object }
      detail = { ...detail, ...(body as object), settings: { ...detail.settings, ...b.settings } }
      return { body: detail }
    },
    ...extra,
  })
}

test('every setting patches once', async () => {
  const api = ownerApi()
  const user = userEvent.setup()
  renderAt('/p/p1/settings')
  await user.click(await screen.findByRole('switch', { name: t.outside }))
  await waitFor(() => expect(api.calls.filter((c) => c.key === 'PATCH /projects/p1')).toHaveLength(1))
  expect(api.calls.at(-1)?.body).toEqual({ settings: { outside_enabled: false } })
  await user.click(screen.getByRole('button', { name: t.feedCapMore }))
  await waitFor(() => expect(api.calls.filter((c) => c.key === 'PATCH /projects/p1')).toHaveLength(2))
  expect(api.calls.at(-1)?.body).toEqual({ settings: { feed_cap: 10 } })
  await user.click(screen.getByRole('switch', { name: t.inAll }))
  await waitFor(() => expect(api.calls.filter((c) => c.key === 'PATCH /projects/p1')).toHaveLength(3))
  expect(api.calls.at(-1)?.body).toEqual({ settings: { in_all_feed: false } })
  await user.click(screen.getByRole('button', { name: 'خصوصی' }))
  await waitFor(() => expect(api.calls.at(-1)?.body).toEqual({ visibility: 'private' }))
})

test('shows week numbers, one row per rss source and each source share', async () => {
  ownerApi()
  renderAt('/p/p1/settings')
  expect(await screen.findByText(t.sourceWeek(12, 6))).toBeInTheDocument()
  expect(screen.getByText(t.sourceWeek(3, 0))).toBeInTheDocument()
  expect(screen.queryByText('یک مطلب')).toBeNull() // single items are not feeds
  expect(screen.getByText('b.example')).toBeInTheDocument() // no title: the site name
})

test('edits the title on blur and the topic with the edit button', async () => {
  const api = ownerApi()
  const user = userEvent.setup()
  renderAt('/p/p1/settings')
  const title = await screen.findByLabelText(t.titleLabel)
  await user.clear(title)
  await user.type(title, 'اخبار هوش')
  await user.tab()
  await waitFor(() => expect(api.calls.at(-1)?.body).toEqual({ title: 'اخبار هوش' }))
  await user.click(screen.getByRole('button', { name: t.topicEdit }))
  const topic = screen.getByLabelText(t.topicLabel)
  await user.clear(topic)
  await user.type(topic, 'یک موضوع تازه برای آزمون')
  await user.click(screen.getByRole('button', { name: t.topicSave }))
  await waitFor(() => expect(api.calls.filter((c) => c.key === 'PATCH /projects/p1').at(-1)?.body).toEqual({ topic: 'یک موضوع تازه برای آزمون' }))
})

test('adds a source from the paste box and shows the API message on failure', async () => {
  let added = false
  const api = ownerApi({
    'POST /projects/p1/sources': (body) => {
      const url = (body as { url: string }).url
      if (url.includes('bad')) return { status: 409, body: { error: 'too_many_sources', message: 'سقف منبع پر است' } }
      added = true
      return { status: 201, body: { id: 's9', kind: 'rss', url, title: null } }
    },
    'GET /projects/p1': () => ({
      body: added ? { ...base, sources: [...base.sources, { id: 's9', kind: 'rss', url: 'https://new.example/rss', title: null, week_items: 0, week_picked: 0 }] } : base,
    }),
  })
  const user = userEvent.setup()
  renderAt('/p/p1/settings')
  const box = await screen.findByLabelText(t.pasteLabel)
  await user.type(box, 'nonsense')
  await user.click(screen.getByRole('button', { name: t.pasteAdd }))
  expect(await screen.findByText(t.pasteInvalid)).toBeInTheDocument()
  await user.clear(box)
  await user.type(box, 'https://bad.example/rss')
  await user.click(screen.getByRole('button', { name: t.pasteAdd }))
  expect(await screen.findByText('سقف منبع پر است')).toBeInTheDocument()
  await user.clear(box)
  await user.type(box, 'https://new.example/rss')
  await user.click(screen.getByRole('button', { name: t.pasteAdd }))
  expect(await screen.findByText('new.example')).toBeInTheDocument()
  expect(api.calls.find((c) => c.key === 'POST /projects/p1/sources' && (c.body as { url: string }).url.includes('new'))?.body).toEqual({
    kind: 'rss',
    url: 'https://new.example/rss',
  })
})

test('removes a source only after confirming', async () => {
  let removed = false
  const api = ownerApi({
    'DELETE /projects/p1/sources/s2': () => {
      removed = true
      return { status: 204 }
    },
    'GET /projects/p1': () => ({ body: removed ? { ...base, sources: base.sources.filter((s) => s.id !== 's2') } : base }),
  })
  const user = userEvent.setup()
  renderAt('/p/p1/settings')
  await user.click(await screen.findByRole('button', { name: `${t.sourceMenu}: b.example` }))
  await user.click(await screen.findByRole('menuitem', { name: t.sourceRemove }))
  const dialog = await screen.findByRole('dialog')
  expect(api.keys()).not.toContain('DELETE /projects/p1/sources/s2')
  await user.click(within(dialog).getByRole('button', { name: t.cancel }))
  expect(api.keys()).not.toContain('DELETE /projects/p1/sources/s2')
  await user.click(await screen.findByRole('button', { name: `${t.sourceMenu}: b.example` }))
  await user.click(await screen.findByRole('menuitem', { name: t.sourceRemove }))
  await user.click(within(await screen.findByRole('dialog')).getByRole('button', { name: t.sourceRemoveConfirm }))
  await waitFor(() => expect(screen.queryByText('b.example')).toBeNull())
  expect(api.keys()).toContain('DELETE /projects/p1/sources/s2')
})

test('suggestions hide followed feeds and rows with no match, and follow adds the feed', async () => {
  const api = ownerApi({ 'POST /projects/p1/sources': { status: 201, body: { id: 's9', kind: 'rss', url: 'https://z.example/rss', title: 'زومیت' } } })
  const user = userEvent.setup()
  renderAt('/p/p1/settings')
  const heading = await screen.findByText(t.suggestTitle)
  const list = heading.parentElement!.parentElement!
  expect(within(list).getByText('زومیت')).toBeInTheDocument()
  expect(within(list).queryByText('بی‌ربط')).toBeNull() // match 0
  expect(within(list).getAllByRole('button', { name: t.follow })).toHaveLength(1) // arxiv is followed
  await user.click(within(list).getByRole('button', { name: t.follow }))
  await waitFor(() => expect(api.keys()).toContain('POST /projects/p1/sources'))
  expect(api.calls.find((c) => c.key === 'POST /projects/p1/sources')?.body).toEqual({ kind: 'rss', url: 'https://z.example/rss' })
})

test('suggestions are hidden when nothing is left', async () => {
  ownerApi({ [`GET ${topicQuery}`]: { body: [catalog[0], catalog[2]] } })
  renderAt('/p/p1/settings')
  await screen.findByText(t.following)
  await waitFor(() => expect(screen.queryByText(t.suggestTitle)).toBeNull())
})

test('a reader of a public project sees it read-only', async () => {
  const api = mockApi({ 'GET /projects/p1': { body: base }, 'GET /projects': { body: [{ id: 'other' }] } })
  renderAt('/p/p1/settings')
  expect(await screen.findByText(t.readOnly)).toBeInTheDocument()
  expect(screen.queryByLabelText(t.pasteLabel)).toBeNull()
  expect(screen.queryByRole('button', { name: t.deleteProject })).toBeNull()
  expect(screen.queryByRole('button', { name: t.topicEdit })).toBeNull()
  expect(screen.queryByLabelText(t.titleLabel)).toBeNull()
  expect(screen.queryByRole('button', { name: /گزینه‌های منبع/ })).toBeNull()
  expect(screen.getByRole('switch', { name: t.outside })).toBeDisabled()
  expect(api.keys().some((k) => k.startsWith('GET /catalog'))).toBe(false)
})

test('delete asks for the project title', async () => {
  const api = ownerApi({ 'DELETE /projects/p1': { status: 204 } })
  const user = userEvent.setup()
  renderAt('/p/p1/settings')
  await user.click(await screen.findByRole('button', { name: t.deleteProject }))
  const dialog = await screen.findByRole('dialog')
  const confirm = within(dialog).getByRole('button', { name: t.deleteConfirm })
  expect(confirm).toBeDisabled()
  await user.type(within(dialog).getByLabelText(t.titleLabel), 'هوش مصنوعی')
  await user.click(confirm)
  expect(await screen.findByText('خانه')).toBeInTheDocument()
  expect(api.keys()).toContain('DELETE /projects/p1')
})

const NEW_TOPIC = 'سیاست‌های انرژی و برق در ایران'
const newCatalog = [
  { id: 'c1', title: 'برق‌نیوز', url: 'https://b.example/rss', lang: 'fa', match: 3 },
  { id: 'c2', title: 'انرژی', url: 'https://e.example/rss', lang: 'fa', match: 2 },
  { id: 'c3', title: 'خورشید', url: 'https://s.example/rss', lang: 'fa', match: 1 },
  { id: 'c4', title: 'چهارم', url: 'https://f.example/rss', lang: 'fa', match: 1 },
  { id: 'c5', title: 'بی‌ربط', url: 'https://x.example/rss', lang: 'fa', match: 0 },
]

test('new project: catalog after the debounce, first three matches checked, creates in order', async () => {
  const api = mockApi({
    [`GET /catalog?topic=${encodeURIComponent(NEW_TOPIC)}`]: { body: newCatalog },
    'POST /projects': { status: 201, body: { id: 'n1' } },
    'POST /projects/n1/sources': { status: 201, body: {} },
    'POST /projects/n1/run': { status: 202, body: {} },
  })
  const user = userEvent.setup()
  renderAt('/new')
  const topic = screen.getByLabelText(t.newTopicLabel)
  expect(topic).toHaveFocus()
  await user.type(topic, NEW_TOPIC)
  expect(api.keys().some((k) => k.startsWith('GET /catalog'))).toBe(false) // not before 600 ms
  const first = await screen.findByRole('checkbox', { name: 'برق‌نیوز' }, { timeout: 3000 })
  expect(first).toBeChecked()
  expect(screen.getByRole('checkbox', { name: 'انرژی' })).toBeChecked()
  expect(screen.getByRole('checkbox', { name: 'خورشید' })).toBeChecked()
  expect(screen.getByRole('checkbox', { name: 'چهارم' })).not.toBeChecked()
  expect(screen.getByRole('checkbox', { name: 'بی‌ربط' })).not.toBeChecked()
  await user.click(screen.getByRole('checkbox', { name: 'خورشید' }))
  await user.type(screen.getByLabelText(t.titleLabel), 'انرژی ایران')
  await user.click(screen.getByRole('button', { name: t.build }))
  expect(await screen.findByText('فید')).toBeInTheDocument()
  const writes = api.calls.filter((c) => c.key.startsWith('POST'))
  expect(writes.map((c) => c.key)).toEqual(['POST /projects', 'POST /projects/n1/sources', 'POST /projects/n1/sources', 'POST /projects/n1/run'])
  expect(writes[0].body).toEqual({ title: 'انرژی ایران', topic: NEW_TOPIC, visibility: 'private' })
  expect(writes.slice(1, 3).map((c) => (c.body as { url: string }).url)).toEqual(['https://b.example/rss', 'https://e.example/rss'])
})

test('new project: validation messages and no calls until the form is valid', async () => {
  const api = mockApi({})
  const user = userEvent.setup()
  renderAt('/new')
  await user.click(screen.getByRole('button', { name: t.build }))
  expect(screen.getByText(t.titleInvalid)).toBeInTheDocument()
  expect(screen.getByText(t.topicInvalid)).toBeInTheDocument()
  await user.type(screen.getByLabelText(t.titleLabel), 'انرژی ایران')
  await user.type(screen.getByLabelText(t.newTopicLabel), NEW_TOPIC)
  await user.click(screen.getByRole('button', { name: t.build }))
  expect(await screen.findByText(t.noSources)).toBeInTheDocument()
  expect(api.keys().some((k) => k.startsWith('POST'))).toBe(false)
})
