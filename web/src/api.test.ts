import { afterEach, expect, test, vi } from 'vitest'
import { ApiError, api } from './api'

function mockFetch(status: number, body: unknown) {
  const fn = vi.fn().mockResolvedValue(
    new Response(typeof body === 'string' ? body : JSON.stringify(body), { status }),
  )
  vi.stubGlobal('fetch', fn)
  return fn
}

afterEach(() => vi.unstubAllGlobals())

test('sends cookies to /api/v1 and returns JSON', async () => {
  const fn = mockFetch(200, { id: 'u1' })
  expect(await api('/me')).toEqual({ id: 'u1' })
  expect(fn).toHaveBeenCalledWith('/api/v1/me', expect.objectContaining({ credentials: 'include' }))
})

test('maps a 401 JSON error to ApiError', async () => {
  mockFetch(401, { error: 'unauthenticated', message: 'وارد شوید' })
  const err = (await api('/me').catch((e: ApiError) => e)) as ApiError
  expect(err).toBeInstanceOf(ApiError)
  expect(err).toMatchObject({ status: 401, code: 'unauthenticated', message: 'وارد شوید' })
})

test('maps a non-JSON error body to ApiError with a generic code', async () => {
  mockFetch(502, '<html>bad gateway</html>')
  const err = (await api('/me').catch((e: ApiError) => e)) as ApiError
  expect(err).toBeInstanceOf(ApiError)
  expect(err.status).toBe(502)
  expect(err.code).toBe('unknown')
})

test('returns null for a 204 response with no body', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 204 })))
  expect(await api('/projects/p1', { method: 'DELETE' })).toBeNull()
})
