import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import { fa } from '../fa'
import { mockApi } from '../testing'
import PostRoute from './Post'

afterEach(() => vi.unstubAllGlobals())

const entry = (extra = {}) => ({
  story_id: 's1',
  title: 'مدل متن‌باز تازه',
  summary: 'خلاصهٔ فارسی مطلب',
  why: 'دلیل',
  links: [
    { title: 'متن اصلی', url: 'https://z.example/a', source: 'زومیت' },
    { title: 'مقاله', url: 'https://a.example/b', source: 'arXiv' },
    { title: 'کد', url: 'https://g.example/c', source: 'گیت‌هاب' },
  ],
  outside: false,
  origin: 'own',
  reaction: null,
  published_at: null,
  image: null,
  kind: 'article',
  liked: false,
  seen: false,
  ...extra,
})

const assist = (action: string, text: string) => ({ body: { action, text } })

function setup(routes: Parameters<typeof mockApi>[0], story = entry()) {
  const api = mockApi({
    'GET /projects/p1/stories/s1': { body: story },
    'POST /projects/p1/stories/s1/seen': { status: 204 },
    ...routes,
  })
  render(
    <MemoryRouter initialEntries={['/p/p1/s/s1']}>
      <Routes>
        <Route path="/p/:id/s/:storyId" element={<PostRoute />} />
      </Routes>
    </MemoryRouter>,
  )
  return api
}

test('renders the summary and the source button, never the full text, and posts seen once', async () => {
  const api = setup({})
  expect(await screen.findByRole('heading', { name: 'مدل متن‌باز تازه' })).toBeInTheDocument()
  expect(screen.getByText('خلاصهٔ فارسی مطلب')).toBeInTheDocument()
  const read = screen.getByRole('link', { name: fa.post.readFull('زومیت') })
  expect(read).toHaveAttribute('href', 'https://z.example/a')
  expect(read).toHaveAttribute('target', '_blank')
  expect(read).toHaveAttribute('rel', 'noopener noreferrer')
  expect(screen.getByText(fa.post.othersTitle(2))).toBeInTheDocument()
  expect(screen.getByRole('link', { name: /arXiv/ })).toHaveAttribute('rel', 'noopener noreferrer')
  expect(screen.queryByRole('textbox')).not.toBeInTheDocument() // no comment box
  await vi.waitFor(() => expect(api.keys().filter((k) => k === 'POST /projects/p1/stories/s1/seen')).toHaveLength(1))
})

test('hides the other-sources block when the entry has one link', async () => {
  setup({}, entry({ links: [{ title: 'متن اصلی', url: 'https://z.example/a', source: 'زومیت' }] }))
  await screen.findByRole('heading', { name: 'مدل متن‌باز تازه' })
  expect(screen.queryByText(/منبع دیگر تو/)).not.toBeInTheDocument()
})

test.each([
  ['summary', fa.assistant.summary.label],
  ['notes', fa.assistant.notes.label],
  ['why', fa.assistant.why.chip],
])('chip %s calls assist with that action and shows the answer', async (action, label) => {
  const api = setup({ 'POST /projects/p1/stories/s1/assist': (b) => assist((b as { action: string }).action, `پاسخ ${(b as { action: string }).action}`) })
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: label }))
  expect(await screen.findByText(`پاسخ ${action}`)).toBeInTheDocument()
  expect(api.calls.filter((c) => c.key.endsWith('/assist')).map((c) => c.body)).toEqual([{ action }])
})

test('shows one result at a time', async () => {
  setup({ 'POST /projects/p1/stories/s1/assist': (b) => assist('x', `پاسخ ${(b as { action: string }).action}`) })
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: fa.assistant.summary.label }))
  await screen.findByText('پاسخ summary')
  await user.click(screen.getByRole('button', { name: fa.assistant.notes.label }))
  expect(await screen.findByText('پاسخ notes')).toBeInTheDocument()
  expect(screen.queryByText('پاسخ summary')).not.toBeInTheDocument()
})

test('shows the daily cap message in the result area', async () => {
  setup({
    'POST /projects/p1/stories/s1/assist': { status: 429, body: { error: 'daily_limit', message: 'سهمیهٔ روزانهٔ شما تمام شده است.' } },
  })
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: fa.assistant.summary.label }))
  expect(await screen.findByText('سهمیهٔ روزانهٔ شما تمام شده است.')).toBeInTheDocument()
})

test('the assistant menu lists the five items; rewrite is disabled until kept', async () => {
  setup({})
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: fa.feed.assistant }))
  const menu = await screen.findByRole('menu', { name: fa.assistant.title })
  const labels = within(menu).getAllByRole('menuitem').map((i) => i.textContent)
  expect(labels).toHaveLength(5)
  for (const l of [fa.assistant.ask.label, fa.assistant.summary.label, fa.assistant.notes.label, fa.assistant.why.label, fa.assistant.rewrite.label]) {
    expect(labels.some((t) => t?.includes(l))).toBe(true)
  }
  const rewrite = within(menu).getByRole('menuitem', { name: new RegExp(fa.assistant.rewrite.label) })
  expect(rewrite).toHaveAttribute('aria-disabled', 'true')
  expect(rewrite).toHaveTextContent(fa.assistant.rewrite.keepFirst)
})

test('a kept story can open the rewrite box; the ask item opens the question field', async () => {
  setup({}, entry({ reaction: 'add' }))
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: fa.feed.assistant }))
  await user.click(await screen.findByRole('menuitem', { name: new RegExp(fa.assistant.rewrite.label) }))
  expect(await screen.findByRole('button', { name: fa.rewrite.make })).toBeInTheDocument()

  await user.click(screen.getByRole('button', { name: fa.feed.assistant }))
  await user.click(await screen.findByRole('menuitem', { name: new RegExp(fa.assistant.ask.label) }))
  expect(await screen.findByRole('textbox', { name: fa.ask.question })).toBeInTheDocument()
})

test('like calls the like route', async () => {
  const api = setup({ 'PUT /projects/p1/stories/s1/like': { body: entry({ liked: true }) } })
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: fa.feed.like }))
  expect(await screen.findByRole('button', { name: fa.feed.like, pressed: true })).toBeInTheDocument()
  expect(api.keys()).toContain('PUT /projects/p1/stories/s1/like')
})
