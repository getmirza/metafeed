import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { afterEach, expect, test, vi } from 'vitest'
import { fa } from '../fa'
import { mockApi } from '../testing'
import StoryCard, { type Entry } from './StoryCard'

afterEach(() => vi.unstubAllGlobals())

const entry: Entry = {
  story_id: 's1',
  title: 'عنوان خبر',
  summary: 'خلاصهٔ خبر',
  why: 'چون به موضوع شما مربوط است',
  links: [{ title: 'متن خبر', url: 'https://a.example/x', source: 'خبرگزاری' }],
  outside: true,
  origin: 'catalog',
  reaction: null,
  published_at: '2026-11-15T08:00:00+00:00',
}

test('shows title, summary, why line, outside chip and a safe external link', () => {
  render(<StoryCard projectId="p1" entry={entry} onChange={() => {}} />)
  expect(screen.getByText('عنوان خبر')).toBeInTheDocument()
  expect(screen.getByText('خلاصهٔ خبر')).toBeInTheDocument()
  expect(screen.getByText(/چون به موضوع شما مربوط است/)).toBeInTheDocument()
  expect(screen.getByText(fa.feed.outside)).toBeInTheDocument()
  const link = screen.getByRole('link', { name: /متن خبر/ })
  expect(link).toHaveAttribute('href', 'https://a.example/x')
  expect(link).toHaveAttribute('target', '_blank')
  expect(link).toHaveAttribute('rel', 'noopener noreferrer')
  expect(screen.getByRole('link', { name: fa.ask.open })).toBeInTheDocument()
})

test('no outside chip for an own-feed story', () => {
  render(<StoryCard projectId="p1" entry={{ ...entry, outside: false, origin: 'own' }} onChange={() => {}} />)
  expect(screen.queryByText(fa.feed.outside)).toBeNull()
})

test('reaction calls the API once, reports the result, and a double tap sends one call', async () => {
  const api = mockApi({
    'POST /projects/p1/stories/s1/reaction': { body: { ...entry, reaction: 'add' } },
  })
  const onChange = vi.fn()
  const user = userEvent.setup()
  // Like the real Feed page: the parent stores the updated entry, so the card disables itself.
  function Parent() {
    const [current, setCurrent] = useState(entry)
    return <StoryCard projectId="p1" entry={current} onChange={(e) => (onChange(e), setCurrent(e))} />
  }
  render(<Parent />)
  const button = screen.getByRole('button', { name: fa.feed.add })
  await Promise.all([user.click(button), user.click(button)])
  await waitFor(() => expect(onChange).toHaveBeenCalledTimes(1))
  expect(api.calls).toHaveLength(1)
  expect(api.calls[0].body).toEqual({ kind: 'add' })
})

test('after a reaction the state shows and both buttons are disabled', () => {
  render(<StoryCard projectId="p1" entry={{ ...entry, reaction: 'reject' }} onChange={() => {}} />)
  expect(screen.getByText(fa.feed.rejected)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: fa.feed.add })).toBeDisabled()
  expect(screen.getByRole('button', { name: fa.feed.reject })).toBeDisabled()
  expect(screen.queryByRole('button', { name: fa.rewrite.open })).toBeNull()
})

test('only an added story offers rewriting', () => {
  const { rerender } = render(
    <StoryCard projectId="p1" entry={{ ...entry, reaction: null }} onChange={() => {}} />,
  )
  expect(screen.queryByRole('button', { name: fa.rewrite.open })).toBeNull()

  rerender(<StoryCard projectId="p1" entry={{ ...entry, reaction: 'add' }} onChange={() => {}} />)
  expect(screen.getByRole('button', { name: fa.rewrite.open })).toBeInTheDocument()
})

test('shows the API error near the buttons and keeps them usable', async () => {
  mockApi({
    'POST /projects/p1/stories/s1/reaction': { status: 404, body: { error: 'not_found', message: 'پیدا نشد' } },
  })
  const user = userEvent.setup()
  render(<StoryCard projectId="p1" entry={entry} onChange={() => {}} />)
  await user.click(screen.getByRole('button', { name: fa.feed.reject }))
  expect(await screen.findByText('پیدا نشد')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: fa.feed.reject })).toBeEnabled()
})
