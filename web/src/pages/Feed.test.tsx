import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import { fa } from '../fa'
import { mockApi } from '../testing'
import Feed from './Feed'

afterEach(() => vi.unstubAllGlobals())

const project = { id: 'p1', title: 'هوش مصنوعی', topic: 't', visibility: 'public', source_count: 1, sources: [] }
const entry = (id: string, extra = {}) => ({
  story_id: id,
  title: `خبر ${id}`,
  summary: 'خلاصه',
  why: 'دلیل',
  links: [],
  outside: false,
  origin: 'own',
  reaction: null,
  published_at: null,
  ...extra,
})

function renderPage() {
  return render(
    <MemoryRouter initialEntries={['/p/p1']}>
      <Routes>
        <Route path="/p/:id" element={<Feed />} />
      </Routes>
    </MemoryRouter>,
  )
}

test('renders entries, the end sentence, the sources link and the day picker', async () => {
  mockApi({
    'GET /projects/p1': { body: project },
    'GET /projects/p1/feed/days': { body: { days: ['2026-11-16', '2026-11-15'] } },
    'GET /projects/p1/feed': { body: { day: '2026-11-16', status: 'ready', entries: [entry('a'), entry('b')] } },
  })
  renderPage()
  expect(await screen.findByText('خبر a')).toBeInTheDocument()
  expect(screen.getByText('خبر b')).toBeInTheDocument()
  expect(screen.getByText(new RegExp(fa.feed.end))).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'هوش مصنوعی' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: fa.project.sources })).toHaveAttribute('href', '/p/p1/sources')
  expect(screen.getByLabelText(fa.project.dayLabel)).toBeInTheDocument()
})

test('day chips count from today, and today keeps its chip when another day is shown', async () => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-11-17T10:00:00Z'))
  mockApi({
    'GET /projects/p1': { body: project },
    'GET /projects/p1/feed/days': { body: { days: ['2026-11-16'] } },
    'GET /projects/p1/feed': { body: { day: '2026-11-16', status: 'ready', entries: [entry('a')] } },
  })
  renderPage()
  expect(await screen.findByText('خبر a')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: fa.feed.yesterday })).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByRole('button', { name: fa.feed.today })).toHaveAttribute('aria-pressed', 'false')
  vi.useRealTimers()
})

test('like and unlike call the API once each and update the row', async () => {
  const api = mockApi({
    'GET /projects/p1': { body: project },
    'GET /projects/p1/feed/days': { body: { days: ['2026-11-16'] } },
    'GET /projects/p1/feed': { body: { day: '2026-11-16', status: 'ready', entries: [entry('a'), entry('b')] } },
    'PUT /projects/p1/stories/a/like': { body: entry('a', { liked: true, seen: true }) },
    'DELETE /projects/p1/stories/a/like': { body: entry('a', { liked: false, seen: true }) },
  })
  const user = userEvent.setup()
  renderPage()
  await screen.findByText('خبر a')
  const heart = () => screen.getAllByRole('button', { name: fa.feed.like })[0]
  await user.click(heart())
  await waitFor(() => expect(heart()).toHaveAttribute('aria-pressed', 'true'))
  expect(screen.getAllByRole('button', { name: fa.feed.like })[1]).toHaveAttribute('aria-pressed', 'false')
  await user.click(heart())
  await waitFor(() => expect(heart()).toHaveAttribute('aria-pressed', 'false'))
  expect(api.keys().filter((k) => k.endsWith('/like'))).toEqual(['PUT /projects/p1/stories/a/like', 'DELETE /projects/p1/stories/a/like'])
})

test('keep and reject send a reaction and are exclusive', async () => {
  mockApi({
    'GET /projects/p1': { body: project },
    'GET /projects/p1/feed/days': { body: { days: [] } },
    'GET /projects/p1/feed': { body: { day: '2026-11-16', status: 'ready', entries: [entry('a')] } },
    'POST /projects/p1/stories/a/reaction': (body) => ({ body: entry('a', { reaction: (body as { kind: string }).kind }) }),
  })
  const user = userEvent.setup()
  renderPage()
  await screen.findByText('خبر a')
  const keep = screen.getByRole('button', { name: fa.feed.keep })
  await user.click(keep)
  await waitFor(() => expect(keep).toHaveAttribute('aria-pressed', 'true'))
  await user.click(screen.getByRole('button', { name: fa.feed.more }))
  await user.click(await screen.findByRole('menuitem', { name: fa.feed.reject }))
  await waitFor(() => expect(keep).toHaveAttribute('aria-pressed', 'false'))
  await user.click(screen.getByRole('button', { name: fa.feed.more }))
  expect(await screen.findByRole('menuitem', { name: fa.feed.reject })).toHaveAttribute('aria-disabled', 'true')
})

test('a picture shows with safe attributes and is removed on error; http pictures are never shown', async () => {
  mockApi({
    'GET /projects/p1': { body: project },
    'GET /projects/p1/feed/days': { body: { days: [] } },
    'GET /projects/p1/feed': {
      body: {
        day: '2026-11-16',
        status: 'ready',
        entries: [
          entry('a', { image: 'https://img.example/a.jpg' }),
          entry('b', { image: 'http://img.example/b.jpg' }),
          entry('c', { image: 'https://img.example/c.jpg', kind: 'video' }),
        ],
      },
    },
  })
  const { container } = renderPage()
  await screen.findByText('خبر a')
  const pics = () => [...container.querySelectorAll('img')]
  expect(pics().map((i) => i.getAttribute('src'))).toEqual(['https://img.example/a.jpg', 'https://img.example/c.jpg'])
  expect(pics()[0]).toHaveAttribute('referrerpolicy', 'no-referrer')
  expect(pics()[0]).toHaveAttribute('loading', 'lazy')
  expect(screen.getAllByRole('img', { name: fa.feed.video })).toHaveLength(1) // play mark on the video only
  fireEvent.error(pics()[0])
  expect(pics().map((i) => i.getAttribute('src'))).toEqual(['https://img.example/c.jpg'])
})

test('outside chip, extra-source label, seen and rejected styling', async () => {
  const link = (u: string) => ({ title: 't', url: `https://${u}.example/x`, source: u })
  mockApi({
    'GET /projects/p1': { body: project },
    'GET /projects/p1/feed/days': { body: { days: [] } },
    'GET /projects/p1/feed': {
      body: {
        day: '2026-11-16',
        status: 'ready',
        entries: [
          entry('a', { outside: true, links: [link('x'), link('y'), link('z')] }),
          entry('b', { seen: true }),
          entry('c', { reaction: 'reject' }),
        ],
      },
    },
  })
  renderPage()
  await screen.findByText('خبر a')
  expect(screen.getAllByText(fa.feed.outside)).toHaveLength(1)
  expect(screen.getByText(fa.feed.othersSaid(2))).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'خبر a' })).toHaveStyle({ fontWeight: '700' })
  expect(screen.getByRole('heading', { name: 'خبر b' })).toHaveStyle({ fontWeight: '400' })
  expect(screen.getByText('خبر c').closest('article')).toHaveStyle({ opacity: '0.55' })
})

test('the end marker shows the count; no button of a later phase is rendered', async () => {
  mockApi({
    'GET /projects/p1': { body: project },
    'GET /projects/p1/feed/days': { body: { days: [] } },
    'GET /projects/p1/feed': { body: { day: '2026-11-16', status: 'ready', entries: [entry('a'), entry('b')] } },
  })
  renderPage()
  await screen.findByText('خبر a')
  expect(screen.getByText(`${fa.feed.end} · ${fa.project.count(2)}`)).toBeInTheDocument()
  const names = screen.getAllByRole('button').map((b) => b.getAttribute('aria-label') ?? b.textContent)
  expect(names.filter((n) => /نظر|بازنشر|اشتراک|ترجمه|جزوه|کتابخانه/.test(n ?? ''))).toEqual([])
  expect(screen.getAllByRole('link', { name: fa.feed.assistant })[0]).toHaveAttribute('href', '/p/p1/s/a')
})

test('a source circle opens that source items; a picked row links to its post', async () => {
  mockApi({
    'GET /projects/p1': { body: { ...project, sources: [{ id: 'r1', kind: 'rss', url: 'https://h.example/feed', title: 'هکرنیوز' }, { id: 'i1', kind: 'item', url: 'https://h.example/x', title: 'تکی' }] } },
    'GET /projects/p1/feed/days': { body: { days: [] } },
    'GET /projects/p1/feed': { body: { day: '2026-11-16', status: 'ready', entries: [entry('a')] } },
    'GET /projects/p1/sources/r1/items': {
      body: [
        { title: 'مطلب برگزیده', url: 'https://h.example/1', published_at: null, image: null, kind: 'article', story_id: 's9', picked: true },
        { title: 'مطلب ساده', url: 'https://h.example/2', published_at: null, image: null, kind: 'article', story_id: null, picked: false },
      ],
    },
  })
  const user = userEvent.setup()
  renderPage()
  await user.click(await screen.findByRole('button', { name: /هکرنیوز/ }))
  expect(await screen.findByRole('link', { name: 'مطلب برگزیده' })).toHaveAttribute('href', '/p/p1/s/s9')
  expect(screen.getByText('مطلب ساده').closest('a')).toBeNull()
  expect(screen.queryByRole('button', { name: /تکی/ })).toBeNull() // only rss sources get a circle
})

test('the combined feed reads /feed, tags the project, and acts on the entry project', async () => {
  const api = mockApi({
    'GET /projects': { body: [{ id: 'p1' }, { id: 'p2' }] },
    'GET /projects/p1/feed/days': { body: { days: ['2026-11-16'] } },
    'GET /projects/p2/feed/days': { body: { days: ['2026-11-16', '2026-11-15'] } },
    'GET /feed': {
      body: {
        day: '2026-11-16',
        status: 'ready',
        entries: [entry('a', { projects: [{ id: 'p2', title: 'اقتصاد' }] })],
      },
    },
    'PUT /projects/p2/stories/a/like': { body: entry('a', { liked: true }) },
  })
  const user = userEvent.setup()
  render(
    <MemoryRouter initialEntries={['/']}>
      <Routes>
        <Route path="/" element={<Feed />} />
      </Routes>
    </MemoryRouter>,
  )
  expect(await screen.findByText('خبر a')).toBeInTheDocument()
  expect(screen.getByText('اقتصاد')).toBeInTheDocument()
  expect(await screen.findByRole('button', { name: fa.feed.today })).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: fa.feed.like }))
  await waitFor(() => expect(api.keys()).toContain('PUT /projects/p2/stories/a/like'))
  expect(screen.getByText(fa.feed.combinedTitle, { selector: 'h1' })).toBeInTheDocument()
})

test('empty status shows the sentence and a link to sources, no end sentence', async () => {
  mockApi({
    'GET /projects/p1': { body: project },
    'GET /projects/p1/feed/days': { body: { days: [] } },
    'GET /projects/p1/feed': { body: { day: '2026-11-16', status: 'empty', entries: [] } },
  })
  renderPage()
  expect(await screen.findByText(fa.feed.empty)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: fa.feed.toSources })).toHaveAttribute('href', '/p/p1/sources')
  expect(screen.queryByText(new RegExp(fa.feed.end))).toBeNull()
})

test('not_run shows the run status and reloads the feed when the run is done', async () => {
  let feedCalls = 0
  mockApi({
    'GET /projects/p1': { body: project },
    'GET /projects/p1/feed/days': { body: { days: [] } },
    'GET /projects/p1/feed': () => ({
      body: ++feedCalls === 1
        ? { day: '2026-11-16', status: 'not_run', entries: [] }
        : { day: '2026-11-16', status: 'ready', entries: [entry('a')] },
    }),
    'GET /projects/p1/run': { body: { request_id: 'r', status: 'done' } },
  })
  renderPage()
  expect(await screen.findByText('خبر a')).toBeInTheDocument()
  expect(feedCalls).toBe(2)
})

function stubWide() {
  vi.stubGlobal('matchMedia', (query: string) => {
    const min = Number(/min-width:\s*(\d+)px/.exec(query)?.[1] ?? 0)
    return {
      matches: 1300 >= min,
      media: query,
      addEventListener: () => {},
      removeEventListener: () => {},
      addListener: () => {},
      removeListener: () => {},
    }
  })
}

const wideRoutes = () => ({
  'GET /projects/p1': { body: project },
  'GET /projects/p1/feed/days': { body: { days: [] } },
  'GET /projects/p1/feed': { body: { day: '2026-11-16', status: 'ready', entries: [entry('a'), entry('b')] } },
  'GET /projects/p1/stories/a': { body: entry('a') },
  'GET /projects/p1/stories/b': { body: entry('b') },
  'POST /projects/p1/stories/a/seen': { status: 204 },
  'POST /projects/p1/stories/b/seen': { status: 204 },
  'PUT /projects/p1/stories/b/like': { body: entry('b', { liked: true }) },
})

test('wide: the third column shows the post; J and K move, L likes, keys are ignored in a field', async () => {
  stubWide()
  const api = mockApi(wideRoutes())
  const user = userEvent.setup()
  renderPage()
  expect(await screen.findByRole('heading', { level: 1, name: 'خبر a' })).toBeInTheDocument()

  await user.keyboard('j')
  expect(await screen.findByRole('heading', { level: 1, name: 'خبر b' })).toBeInTheDocument()
  await user.keyboard('l')
  await waitFor(() => expect(api.keys()).toContain('PUT /projects/p1/stories/b/like'))
  await user.keyboard('k')
  expect(await screen.findByRole('heading', { level: 1, name: 'خبر a' })).toBeInTheDocument()

  const input = document.createElement('input')
  document.body.appendChild(input)
  input.focus()
  await user.keyboard('j')
  expect(screen.getByRole('heading', { level: 1, name: 'خبر a' })).toBeInTheDocument()
  input.remove()
  expect(api.keys().filter((k) => k.endsWith('/seen'))).toEqual(['POST /projects/p1/stories/a/seen', 'POST /projects/p1/stories/b/seen', 'POST /projects/p1/stories/a/seen'])
})

test('narrow: no post column and the keys do nothing', async () => {
  const api = mockApi(wideRoutes())
  const user = userEvent.setup()
  renderPage()
  await screen.findByText('خبر a')
  await user.keyboard('j')
  expect(screen.queryByRole('heading', { level: 1, name: 'خبر a' })).not.toBeInTheDocument()
  expect(api.keys().some((k) => k.includes('/stories/'))).toBe(false)
})
