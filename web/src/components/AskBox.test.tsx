import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { fa } from '../fa'
import { mockApi } from '../testing'
import AskBox from './AskBox'

afterEach(() => vi.unstubAllGlobals())

test('opens the question field from the ask link', async () => {
  const user = userEvent.setup()
  render(<AskBox projectId="p1" storyId="s1" />)

  await user.click(screen.getByRole('link', { name: fa.ask.open }))

  expect(screen.getByRole('textbox', { name: fa.ask.question })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: fa.ask.send })).toBeDisabled()
})

test('sends one question and shows the answer with source links', async () => {
  const api = mockApi({
    'POST /projects/p1/stories/s1/ask': {
      body: {
        answer: 'پاسخ کوتاه فارسی',
        links: [{ title: 'مطلب اصلی', url: 'https://a.example/story', source: 'خبرگزاری' }],
      },
    },
  })
  const user = userEvent.setup()
  render(<AskBox projectId="p1" storyId="s1" />)
  await user.click(screen.getByRole('link', { name: fa.ask.open }))
  await user.type(screen.getByRole('textbox', { name: fa.ask.question }), 'پرسش آزمایشی')

  await user.click(screen.getByRole('button', { name: fa.ask.send }))

  expect(await screen.findByText('پاسخ کوتاه فارسی')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: /مطلب اصلی/ })).toHaveAttribute(
    'href',
    'https://a.example/story',
  )
  expect(api.calls).toEqual([
    { key: 'POST /projects/p1/stories/s1/ask', body: { question: 'پرسش آزمایشی' } },
  ])
})

test('allows only one in-flight question per card', async () => {
  let resolveRequest: ((response: Response) => void) | undefined
  vi.stubGlobal(
    'fetch',
    vi.fn(
      () =>
        new Promise<Response>((resolve) => {
          resolveRequest = resolve
        }),
    ),
  )
  const user = userEvent.setup()
  render(<AskBox projectId="p1" storyId="s1" />)
  await user.click(screen.getByRole('link', { name: fa.ask.open }))
  await user.type(screen.getByRole('textbox', { name: fa.ask.question }), 'پرسش آزمایشی')
  const send = screen.getByRole('button', { name: fa.ask.send })

  await user.click(send)

  expect(send).toBeDisabled()
  expect(fetch).toHaveBeenCalledTimes(1)
  resolveRequest?.(new Response(JSON.stringify({ answer: 'پاسخ', links: [] })))
  await waitFor(() => expect(screen.getByText('پاسخ')).toBeInTheDocument())
})

test('shows the Persian API error and permits retry', async () => {
  mockApi({
    'POST /projects/p1/stories/s1/ask': {
      status: 429,
      body: { error: 'daily_limit', message: 'سهمیهٔ امروز تمام شده است.' },
    },
  })
  const user = userEvent.setup()
  render(<AskBox projectId="p1" storyId="s1" />)
  await user.click(screen.getByRole('link', { name: fa.ask.open }))
  await user.type(screen.getByRole('textbox', { name: fa.ask.question }), 'پرسش آزمایشی')

  await user.click(screen.getByRole('button', { name: fa.ask.send }))

  expect(await screen.findByText('سهمیهٔ امروز تمام شده است.')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: fa.ask.send })).toBeEnabled()
})
