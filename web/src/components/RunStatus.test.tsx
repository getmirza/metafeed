import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { fa } from '../fa'
import { mockApi } from '../testing'
import RunStatus from './RunStatus'

beforeEach(() => vi.useFakeTimers({ shouldAdvanceTime: true }))
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

const tick = (ms: number) => act(async () => void (await vi.advanceTimersByTimeAsync(ms)))

test('polls every 5 seconds and stops on done, calling onDone once', async () => {
  let n = 0
  const api = mockApi({
    'GET /projects/p1/run': () => ({ body: { request_id: 'r', status: ++n < 3 ? 'running' : 'done' } }),
  })
  const onDone = vi.fn()
  render(<RunStatus projectId="p1" onDone={onDone} />)
  expect(await screen.findByText(fa.run.building)).toBeInTheDocument()
  await tick(5000)
  await tick(5000)
  expect(onDone).toHaveBeenCalledTimes(1)
  const calls = api.calls.length
  await tick(20000)
  expect(api.calls).toHaveLength(calls)
})

test('stops after 10 minutes and says so', async () => {
  const api = mockApi({ 'GET /projects/p1/run': { body: { request_id: 'r', status: 'queued' } } })
  render(<RunStatus projectId="p1" onDone={() => {}} />)
  await screen.findByText(fa.run.building)
  await tick(10 * 60 * 1000 + 6000)
  expect(screen.getByText(fa.run.timeout)).toBeInTheDocument()
  const calls = api.calls.length
  await tick(30000)
  expect(api.calls).toHaveLength(calls)
})

test('failed shows the message and a retry button that queues a run', async () => {
  let polled = 0
  const api = mockApi({
    'GET /projects/p1/run': () => ({
      body: { request_id: 'r', status: ++polled === 1 ? 'failed' : 'queued', error: 'boom' },
    }),
    'POST /projects/p1/run': { body: { request_id: 'r2', status: 'queued' } },
  })
  render(<RunStatus projectId="p1" onDone={() => {}} />)
  expect(await screen.findByText(fa.run.failed)).toBeInTheDocument()
  expect(screen.queryByText('boom')).toBeNull()
  await userEvent.setup({ advanceTimers: vi.advanceTimersByTime }).click(screen.getByRole('button', { name: fa.run.retry }))
  expect(await screen.findByText(fa.run.building)).toBeInTheDocument()
  expect(api.keys()).toContain('POST /projects/p1/run')
})

test('404 (no request yet) offers a start button', async () => {
  let polled = 0
  mockApi({
    'GET /projects/p1/run': () =>
      ++polled === 1
        ? { status: 404, body: { error: 'not_found', message: 'x' } }
        : { body: { request_id: 'r', status: 'queued' } },
    'POST /projects/p1/run': { body: { request_id: 'r', status: 'queued' } },
  })
  render(<RunStatus projectId="p1" onDone={() => {}} />)
  const start = await screen.findByRole('button', { name: fa.run.start })
  await userEvent.setup({ advanceTimers: vi.advanceTimersByTime }).click(start)
  expect(await screen.findByText(fa.run.building)).toBeInTheDocument()
})
