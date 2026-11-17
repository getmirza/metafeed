import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import { fa } from '../fa'
import { mockApi } from '../testing'
import Me from './Me'

afterEach(() => vi.unstubAllGlobals())

const projects = [
  { id: 'p1', title: 'هوش مصنوعی' },
  { id: 'p2', title: 'اقتصاد' },
]
const item = (n: number, pid = 'p1', extra = {}) => ({
  story_id: `s${n}`,
  title: `مطلب ${n}`,
  links: [{ title: 't', url: 'https://x.test', source: 'زومیت' }],
  published_at: null,
  image: null,
  project: { id: pid, title: pid === 'p1' ? 'هوش مصنوعی' : 'اقتصاد' },
  saved_at: `2026-11-${String(30 - n).padStart(2, '0')}T10:00:00+00:00`,
  ...extra,
})

const renderPage = () =>
  render(
    <MemoryRouter>
      <Me name="مهدی" />
    </MemoryRouter>,
  )

test('lists saved items linking to the post page, with usage in Persian digits', async () => {
  mockApi({
    'GET /projects': { body: projects },
    'GET /me/usage': { body: { used: 12, cap: 30 } },
    'GET /saved?limit=30': { body: { entries: [item(1), item(2)] } },
  })
  renderPage()
  const link = (await screen.findByText('مطلب 1')).closest('a')
  expect(link).toHaveAttribute('href', '/p/p1/s/s1')
  expect(screen.getAllByText('زومیت')).toHaveLength(2)
  expect(await screen.findByText('دستیار: ۱۲ از ۳۰ کار امروز')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: fa.me.manage })).toHaveAttribute('href', '/')
  expect(screen.queryByRole('button', { name: fa.me.more })).toBeNull()
})

test('a project chip filters the list through project_id', async () => {
  const m = mockApi({
    'GET /projects': { body: projects },
    'GET /me/usage': { body: { used: 0, cap: 30 } },
    'GET /saved?limit=30': { body: { entries: [item(1), item(2, 'p2')] } },
    'GET /saved?limit=30&project_id=p2': { body: { entries: [item(2, 'p2')] } },
  })
  const user = userEvent.setup()
  renderPage()
  await screen.findByText('مطلب 1')
  await user.click(await screen.findByRole('button', { name: 'اقتصاد' }))
  await vi.waitFor(() => expect(screen.queryByText('مطلب 1')).toBeNull())
  expect(screen.getByText('مطلب 2')).toBeInTheDocument()
  expect(m.keys()).toContain('GET /saved?limit=30&project_id=p2')
})

test('«بیشتر» loads the next page with before', async () => {
  const first = Array.from({ length: 30 }, (_, i) => item(i + 1))
  const m = mockApi({
    'GET /projects': { body: projects },
    'GET /me/usage': { body: { used: 0, cap: 30 } },
    'GET /saved?limit=30': { body: { entries: first } },
    [`GET /saved?limit=30&before=${encodeURIComponent(first[29].saved_at)}`]: { body: { entries: [item(31)] } },
  })
  const user = userEvent.setup()
  renderPage()
  await screen.findByText('مطلب 1')
  await user.click(screen.getByRole('button', { name: fa.me.more }))
  expect(await screen.findByText('مطلب 31')).toBeInTheDocument()
  expect(screen.getByText('مطلب 1')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: fa.me.more })).toBeNull()
  expect(m.keys().filter((k) => k.includes('before='))).toHaveLength(1)
})

test('empty state has one sentence and a link home', async () => {
  mockApi({
    'GET /projects': { body: [] },
    'GET /me/usage': { body: { used: 0, cap: 30 } },
    'GET /saved?limit=30': { body: { entries: [] } },
  })
  renderPage()
  expect(await screen.findByText(fa.me.empty, { exact: false })).toBeInTheDocument()
  const p = screen.getByText(fa.me.empty, { exact: false })
  expect(within(p).getByRole('link', { name: fa.me.emptyLink })).toHaveAttribute('href', '/')
})
