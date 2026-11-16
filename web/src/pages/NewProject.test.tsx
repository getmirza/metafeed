import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import { fa } from '../fa'
import { mockApi } from '../testing'
import NewProject from './NewProject'

afterEach(() => vi.unstubAllGlobals())

const catalog = [
  { id: 'c1', title: 'خبر یک', url: 'https://a.example/rss', lang: 'fa' },
  { id: 'c2', title: 'خبر دو', url: 'https://b.example/rss', lang: 'fa' },
]

function renderPage() {
  return render(
    <MemoryRouter initialEntries={['/new']}>
      <Routes>
        <Route path="/new" element={<NewProject />} />
        <Route path="/p/:id" element={<div>صفحهٔ پروژه</div>} />
      </Routes>
    </MemoryRouter>,
  )
}

async function fillStep1(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText(fa.newProject.titleLabel), 'هوش مصنوعی')
  await user.type(screen.getByLabelText(fa.newProject.topicLabel), 'مدل‌های زبانی و کاربردشان')
  await user.click(screen.getByRole('button', { name: fa.newProject.next }))
}

test('step 1 shows a validation message and does not advance', async () => {
  mockApi({ 'GET /catalog': { body: catalog } })
  const user = userEvent.setup()
  renderPage()
  await user.type(screen.getByLabelText(fa.newProject.titleLabel), 'ab')
  await user.click(screen.getByRole('button', { name: fa.newProject.next }))
  expect(screen.getByText(fa.newProject.titleInvalid)).toBeInTheDocument()
  expect(screen.getByText(fa.newProject.topicInvalid)).toBeInTheDocument()
  expect(screen.queryByText(fa.newProject.catalogTitle)).toBeNull()
})

test('finish creates the project, adds sources in order, queues the run, then opens the project', async () => {
  const api = mockApi({
    'GET /catalog': { body: catalog },
    'POST /projects': { status: 201, body: { id: 'p9', title: 'هوش مصنوعی', sources: [] } },
    'POST /projects/p9/sources': { status: 201, body: { id: 's', kind: 'rss', url: 'x' } },
    'POST /projects/p9/run': { body: { request_id: 'r', status: 'queued' } },
  })
  const user = userEvent.setup()
  renderPage()
  await fillStep1(user)
  await user.click(await screen.findByRole('checkbox', { name: /خبر یک/ }))
  await user.click(screen.getByRole('checkbox', { name: /خبر دو/ }))
  await user.type(screen.getByLabelText(fa.newProject.pasteLabel), 'https://c.example/feed')
  await user.click(screen.getByRole('button', { name: fa.newProject.pasteAdd }))
  await user.click(screen.getByRole('button', { name: fa.newProject.finish }))
  expect(await screen.findByText('صفحهٔ پروژه')).toBeInTheDocument()
  expect(api.keys()).toEqual([
    'GET /catalog',
    'POST /projects',
    'POST /projects/p9/sources',
    'POST /projects/p9/sources',
    'POST /projects/p9/sources',
    'POST /projects/p9/run',
  ])
  expect(api.calls[1].body).toMatchObject({ title: 'هوش مصنوعی' })
  expect(api.calls[2].body).toEqual({ kind: 'rss', url: 'https://a.example/rss' })
  expect(api.calls[4].body).toEqual({ kind: 'rss', url: 'https://c.example/feed' })
})

test('a double tap on finish sends one create call', async () => {
  const api = mockApi({
    'GET /catalog': { body: catalog },
    'POST /projects': { status: 201, body: { id: 'p9' } },
    'POST /projects/p9/sources': { status: 201, body: {} },
    'POST /projects/p9/run': { body: {} },
  })
  const user = userEvent.setup()
  renderPage()
  await fillStep1(user)
  await user.click(await screen.findByRole('checkbox', { name: /خبر یک/ }))
  const finish = screen.getByRole('button', { name: fa.newProject.finish })
  await Promise.all([user.click(finish), user.click(finish)])
  await screen.findByText('صفحهٔ پروژه')
  expect(api.keys().filter((k) => k === 'POST /projects')).toHaveLength(1)
})

test('an API error is shown near the button and a retry does not create a second project', async () => {
  let n = 0
  const api = mockApi({
    'GET /catalog': { body: catalog },
    'POST /projects': { status: 201, body: { id: 'p9' } },
    'POST /projects/p9/sources': () =>
      ++n === 1 ? { status: 422, body: { error: 'url_not_allowed', message: 'این نشانی مجاز نیست.' } } : { status: 201, body: {} },
    'POST /projects/p9/run': { body: {} },
  })
  const user = userEvent.setup()
  renderPage()
  await fillStep1(user)
  await user.click(await screen.findByRole('checkbox', { name: /خبر یک/ }))
  await user.click(screen.getByRole('button', { name: fa.newProject.finish }))
  expect(await screen.findByText('این نشانی مجاز نیست.')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: fa.newProject.retry }))
  await waitFor(() => expect(screen.getByText('صفحهٔ پروژه')).toBeInTheDocument())
  expect(api.keys().filter((k) => k === 'POST /projects')).toHaveLength(1)
})
