import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { fa } from '../fa'
import { mockApi } from '../testing'
import RewriteBox from './RewriteBox'

afterEach(() => vi.unstubAllGlobals())

test('opens the rewrite panel and sends the selected format and optional take', async () => {
  const api = mockApi({
    'POST /projects/p1/stories/s1/rewrite': { body: { text: 'بازآفرینی آماده' } },
  })
  const user = userEvent.setup()
  render(<RewriteBox projectId="p1" storyId="s1" />)

  await user.click(screen.getByRole('button', { name: fa.rewrite.open }))
  await user.click(screen.getByRole('radio', { name: fa.rewrite.formats.thread }))
  await user.type(screen.getByRole('textbox', { name: fa.rewrite.take }), 'برداشت شخصی')
  await user.click(screen.getByRole('button', { name: fa.rewrite.make }))

  expect(await screen.findByText('بازآفرینی آماده')).toBeInTheDocument()
  expect(api.calls).toEqual([
    {
      key: 'POST /projects/p1/stories/s1/rewrite',
      body: { format: 'thread', take: 'برداشت شخصی' },
    },
  ])
})

test('copies the result and visibly confirms it', async () => {
  mockApi({
    'POST /projects/p1/stories/s1/rewrite': { body: { text: 'متن قابل کپی' } },
  })
  const user = userEvent.setup()
  const writeText = vi.spyOn(navigator.clipboard, 'writeText').mockResolvedValue(undefined)
  render(<RewriteBox projectId="p1" storyId="s1" />)
  await user.click(screen.getByRole('button', { name: fa.rewrite.open }))
  await user.click(screen.getByRole('button', { name: fa.rewrite.make }))

  await user.click(await screen.findByRole('button', { name: fa.rewrite.copy }))

  expect(writeText).toHaveBeenCalledWith('متن قابل کپی')
  expect(screen.getByText(fa.rewrite.copied)).toBeInTheDocument()
})
