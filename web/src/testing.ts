import { vi } from 'vitest'

type Reply = { status?: number; body?: unknown }
type Handler = Reply | ((body: unknown) => Reply)

/** Mocks `fetch`. Keys look like `GET /projects`; paths exclude the `/api/v1` prefix. */
export function mockApi(routes: Record<string, Handler>) {
  const calls: { key: string; body: unknown }[] = []
  const fn = vi.fn(async (url: string, init: RequestInit = {}) => {
    const key = `${init.method ?? 'GET'} ${String(url).replace('/api/v1', '')}`
    const body = init.body ? JSON.parse(String(init.body)) : undefined
    calls.push({ key, body })
    const route = routes[key]
    if (!route) return new Response(JSON.stringify({ error: 'not_found', message: 'پیدا نشد' }), { status: 404 })
    const reply = typeof route === 'function' ? route(body) : route
    const status = reply.status ?? 200
    return new Response(status === 204 || reply.body === undefined ? null : JSON.stringify(reply.body), { status })
  })
  vi.stubGlobal('fetch', fn)
  return { calls, keys: () => calls.map((c) => c.key) }
}
