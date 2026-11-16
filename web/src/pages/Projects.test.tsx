import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import { fa } from '../fa'
import { mockApi } from '../testing'
import Projects from './Projects'

afterEach(() => vi.unstubAllGlobals())

function renderPage() {
  return render(
    <MemoryRouter>
      <Projects />
    </MemoryRouter>,
  )
}

test('empty state shows one sentence and the first-project button', async () => {
  mockApi({ 'GET /projects': { body: [] } })
  renderPage()
  expect(await screen.findByText(fa.projects.empty)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: fa.projects.first })).toHaveAttribute('href', '/new')
})

test('lists projects with topic and source count', async () => {
  mockApi({
    'GET /projects': {
      body: [{ id: 'p1', title: 'هوش مصنوعی', topic: 'مدل‌های زبانی', visibility: 'public', source_count: 2 }],
    },
  })
  renderPage()
  expect(await screen.findByText('هوش مصنوعی')).toBeInTheDocument()
  expect(screen.getByText('مدل‌های زبانی')).toBeInTheDocument()
  expect(screen.getByText(fa.projects.sources(2))).toBeInTheDocument()
  expect(screen.getByRole('link', { name: /هوش مصنوعی/ })).toHaveAttribute('href', '/p/p1')
})

test('shows the error message when loading fails', async () => {
  mockApi({ 'GET /projects': { status: 500, body: { error: 'internal_error', message: 'مشکل پیش آمد' } } })
  renderPage()
  expect(await screen.findByText('مشکل پیش آمد')).toBeInTheDocument()
})
