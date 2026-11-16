import { render, screen } from '@testing-library/react'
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
  expect(screen.getByText(fa.feed.end)).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'هوش مصنوعی' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: fa.project.sources })).toHaveAttribute('href', '/p/p1/sources')
  expect(screen.getByLabelText(fa.project.dayLabel)).toBeInTheDocument()
})

test('a reaction updates the card and keeps the other cards', async () => {
  mockApi({
    'GET /projects/p1': { body: project },
    'GET /projects/p1/feed/days': { body: { days: ['2026-11-16'] } },
    'GET /projects/p1/feed': { body: { day: '2026-11-16', status: 'ready', entries: [entry('a'), entry('b')] } },
    'POST /projects/p1/stories/a/reaction': { body: entry('a', { reaction: 'add' }) },
  })
  const user = userEvent.setup()
  renderPage()
  await screen.findByText('خبر a')
  await user.click(screen.getAllByRole('button', { name: fa.feed.add })[0])
  expect(await screen.findByText(fa.feed.added)).toBeInTheDocument()
  // Card a shows its choice instead of buttons; card b keeps its own add button.
  expect(screen.getAllByRole('button', { name: fa.feed.add })).toHaveLength(1)
  expect(screen.getByRole('button', { name: fa.feed.add })).toBeEnabled()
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
  expect(screen.queryByText(fa.feed.end)).toBeNull()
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
