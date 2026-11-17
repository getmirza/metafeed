import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import App from './App'
import { fa } from './fa'

function mockMe(status: number, body: unknown) {
  vi.stubGlobal(
    'fetch',
    vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status })),
  )
}

function renderAt(path = '/') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
}

afterEach(() => vi.unstubAllGlobals())

test('shows the sign-in screen on 401 from /me', async () => {
  mockMe(401, { error: 'unauthenticated', message: 'x' })
  renderAt()
  const link = await screen.findByRole('link', { name: fa.signIn.button })
  const href = link.getAttribute('href') ?? ''
  // The Mirza sign-in page on the same host, coming back to this page.
  expect(href).toBe(`/auth/sign-in?returnTo=${encodeURIComponent(window.location.href)}`)
})

test('shows the user name and home on 200 from /me', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn((url: string) =>
      Promise.resolve(
        url.endsWith('/me')
          ? new Response(JSON.stringify({ id: 'u1', name: 'علی' }), { status: 200 })
          : new Response('[]', { status: 200 }),
      ),
    ),
  )
  renderAt()
  expect(await screen.findByTitle('علی')).toBeInTheDocument() // the avatar carries the name
  expect(await screen.findByText(fa.feed.combinedTitle, { selector: 'h1' })).toBeInTheDocument()
  expect(screen.queryByText(fa.signIn.button)).toBeNull()
})

test('shows not found for an unknown route when signed in', async () => {
  mockMe(200, { id: 'u1', name: 'علی' })
  renderAt('/nope')
  expect(await screen.findByText(fa.notFound.title)).toBeInTheDocument()
})
