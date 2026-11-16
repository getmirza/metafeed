import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import { fa } from '../fa'
import { mockApi } from '../testing'
import ProjectSources from './ProjectSources'

afterEach(() => vi.unstubAllGlobals())

const project = {
  id: 'p1',
  title: 'هوش مصنوعی',
  topic: 'مدل‌های زبانی و کاربردشان',
  visibility: 'public',
  source_count: 1,
  sources: [{ id: 's1', kind: 'rss', url: 'https://a.example/rss', title: 'خبر یک' }],
}

function renderPage() {
  return render(
    <MemoryRouter initialEntries={['/p/p1/sources']}>
      <Routes>
        <Route path="/p/:id/sources" element={<ProjectSources />} />
        <Route path="/" element={<div>فهرست</div>} />
      </Routes>
    </MemoryRouter>,
  )
}

test('delete needs confirmation that names the project', async () => {
  const api = mockApi({ 'GET /projects/p1': { body: project }, 'DELETE /projects/p1': { status: 204 } })
  const user = userEvent.setup()
  renderPage()
  await user.click(await screen.findByRole('button', { name: fa.sources.delete }))
  const dialog = await screen.findByRole('dialog')
  expect(within(dialog).getByText(fa.sources.deleteTitle('هوش مصنوعی'))).toBeInTheDocument()
  expect(api.keys()).not.toContain('DELETE /projects/p1')
  await user.click(within(dialog).getByRole('button', { name: fa.sources.cancel }))
  expect(api.keys()).not.toContain('DELETE /projects/p1')
  await user.click(await screen.findByRole('button', { name: fa.sources.delete }))
  await user.click(within(await screen.findByRole('dialog')).getByRole('button', { name: fa.sources.deleteConfirm }))
  expect(await screen.findByText('فهرست')).toBeInTheDocument()
  expect(api.keys()).toContain('DELETE /projects/p1')
})

test('adds a source and shows it', async () => {
  const api = mockApi({
    'GET /projects/p1': { body: project },
    'POST /projects/p1/sources': { status: 201, body: { id: 's2', kind: 'rss', url: 'https://b.example/rss', title: null } },
  })
  const user = userEvent.setup()
  renderPage()
  await user.type(await screen.findByLabelText(fa.sources.urlLabel), 'https://b.example/rss')
  await user.click(screen.getByRole('button', { name: fa.sources.add }))
  expect(await screen.findByText('https://b.example/rss')).toBeInTheDocument()
  expect(api.calls.at(-1)?.body).toEqual({ kind: 'rss', url: 'https://b.example/rss' })
})

test('shows the API error near the add control', async () => {
  mockApi({
    'GET /projects/p1': { body: project },
    'POST /projects/p1/sources': { status: 422, body: { error: 'url_not_allowed', message: 'این نشانی مجاز نیست.' } },
  })
  const user = userEvent.setup()
  renderPage()
  await user.type(await screen.findByLabelText(fa.sources.urlLabel), 'http://10.0.0.1/x')
  await user.click(screen.getByRole('button', { name: fa.sources.add }))
  expect(await screen.findByText('این نشانی مجاز نیست.')).toBeInTheDocument()
})

test('removes a source', async () => {
  const api = mockApi({ 'GET /projects/p1': { body: project }, 'DELETE /projects/p1/sources/s1': { status: 204 } })
  const user = userEvent.setup()
  renderPage()
  await user.click(await screen.findByRole('button', { name: fa.sources.remove }))
  await waitFor(() => expect(screen.queryByText('خبر یک')).toBeNull())
  expect(api.keys()).toContain('DELETE /projects/p1/sources/s1')
})

test('saves changed title, topic and visibility with PATCH', async () => {
  const api = mockApi({
    'GET /projects/p1': { body: project },
    'PATCH /projects/p1': (b) => ({ body: { ...project, ...(b as object) } }),
  })
  const user = userEvent.setup()
  renderPage()
  const title = await screen.findByLabelText(fa.newProject.titleLabel)
  await user.clear(title)
  await user.type(title, 'نام تازه')
  await user.click(screen.getByRole('button', { name: fa.sources.save }))
  expect(await screen.findByText(fa.sources.saved)).toBeInTheDocument()
  expect(api.calls.at(-1)).toMatchObject({ key: 'PATCH /projects/p1', body: { title: 'نام تازه' } })
})
