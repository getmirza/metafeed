import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import App from '../App'
import { fa } from '../fa'
import { mockApi } from '../testing'

/** jsdom has no layout: answer `(min-width:Npx)` from a fixed width. */
function setWidth(width: number) {
  vi.stubGlobal(
    'matchMedia',
    (query: string) => {
      const min = Number(/min-width:\s*(\d+)px/.exec(query)?.[1] ?? 0)
      return {
        matches: width >= min,
        media: query,
        addEventListener: () => {},
        removeEventListener: () => {},
        addListener: () => {},
        removeListener: () => {},
      }
    },
  )
}

const projects = [
  { id: 'p1', title: 'هوش مصنوعی', topic: 'موضوع', visibility: 'public', source_count: 2, unread: 12 },
  { id: 'p2', title: 'اقتصاد', topic: 'موضوع', visibility: 'private', source_count: 1, unread: 3 },
]
const detail = {
  ...projects[0],
  settings: { outside_enabled: true, feed_cap: 9, in_all_feed: true },
  week: { items: 5, picked: 2, saved: 1 },
  sources: [
    { id: 's1', kind: 'rss', url: 'https://a.example/feed', title: 'هکرنیوز', week_items: 5, week_picked: 2 },
    { id: 's2', kind: 'item', url: 'https://a.example/x', title: 'یک مطلب تکی' },
  ],
}
const routes = {
  'GET /me': { body: { id: 'u1', name: 'علی' } },
  'GET /projects': { body: projects },
  'GET /saved?limit=30': { body: { entries: [] } },
  'GET /me/usage': { body: { used: 1, cap: 30 } },
  'GET /projects/p1': { body: detail },
  'GET /projects/p1/feed': { body: { day: '2026-11-17', status: 'empty', entries: [] } },
  'GET /projects/p1/feed/days': { body: { days: [] } },
  'GET /feed': { body: { day: '2026-11-17', status: 'empty', entries: [] } },
}

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
}

afterEach(() => vi.unstubAllGlobals())

test.each([
  ['/new', fa.projectPage.build],
  ['/me', fa.me.saved],
  ['/p/p1/s/x1', fa.shell.soon],
  ['/nope', fa.notFound.title],
])('route %s renders its page', async (path, text) => {
  setWidth(390)
  mockApi(routes)
  renderAt(path)
  expect(await screen.findByText(text)).toBeInTheDocument()
})

test('project feed and project page routes render', async () => {
  setWidth(390)
  mockApi({ ...routes, 'GET /projects/p1/feed': { body: { day: '2026-11-17', status: 'empty', entries: [] } } })
  renderAt('/p/p1')
  expect(await screen.findByText(fa.feed.empty)).toBeInTheDocument()
})

test('/p/:id/sources redirects to settings', async () => {
  setWidth(390)
  mockApi(routes)
  renderAt('/p/p1/sources')
  expect(await screen.findByText(fa.projectPage.settingsTitle)).toBeInTheDocument()
})

test('narrow: tabs select the open project, bottom bar shows, no sidebar', async () => {
  setWidth(390)
  mockApi(routes)
  renderAt('/p/p1')
  const tab = await screen.findByRole('tab', { name: 'هوش مصنوعی' })
  expect(tab).toHaveAttribute('aria-selected', 'true')
  expect(screen.getByRole('tab', { name: 'اقتصاد' })).toHaveAttribute('aria-selected', 'false')
  expect(screen.getByRole('tab', { name: fa.shell.all })).toHaveAttribute('aria-selected', 'false')
  const bar = screen.getByRole('navigation', { name: fa.shell.bottomBar })
  expect(within(bar).getByRole('link', { name: fa.shell.home })).toBeInTheDocument()
  expect(within(bar).getByRole('link', { name: fa.shell.me })).toHaveAttribute('href', '/me')
  expect(screen.queryByRole('navigation', { name: fa.shell.sidebar })).toBeNull()
})

test('narrow: «همه» tab is selected on /', async () => {
  setWidth(390)
  mockApi(routes)
  renderAt('/')
  expect(await screen.findByRole('tab', { name: fa.shell.all })).toHaveAttribute('aria-selected', 'true')
})

test('wide: sidebar with Persian unread numbers, no bottom bar, no top bar', async () => {
  setWidth(1280)
  mockApi(routes)
  renderAt('/p/p1')
  const side = await screen.findByRole('navigation', { name: fa.shell.sidebar })
  expect(await within(side).findByText('۱۲')).toBeInTheDocument()
  expect(within(side).getByText('۳')).toBeInTheDocument()
  expect(within(side).getByText('۱۵')).toBeInTheDocument() // total beside «همه»
  expect(within(side).getByRole('link', { name: fa.shell.saved })).toHaveAttribute('href', '/me')
  expect(within(side).getByRole('link', { name: fa.shell.newProject })).toHaveAttribute('href', '/new')
  expect(await within(side).findByText('هکرنیوز')).toBeInTheDocument() // rss source of the open project
  expect(within(side).queryByText('یک مطلب تکی')).toBeNull()
  expect(screen.queryByRole('navigation', { name: fa.shell.bottomBar })).toBeNull()
  expect(screen.queryByRole('banner')).toBeNull()
  expect(screen.queryByRole('tab')).toBeNull()
})

test('wide: shows no number when the API sends no unread field', async () => {
  setWidth(1280)
  mockApi({ ...routes, 'GET /projects': { body: projects.map((p) => ({ ...p, unread: undefined })) } })
  renderAt('/')
  const side = await screen.findByRole('navigation', { name: fa.shell.sidebar })
  await within(side).findByText('هوش مصنوعی')
  expect(side.textContent).not.toMatch(/[۰-۹]/)
})
