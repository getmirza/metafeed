export class ApiError extends Error {
  status: number
  code: string
  constructor(status: number, code: string, message: string) {
    super(message)
    this.status = status
    this.code = code
  }
}

export async function api<T = unknown>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(import.meta.env.BASE_URL + 'api/v1' + path, { ...options, credentials: 'include' })
  const text = await res.text()
  let body: { error?: string; message?: string } | null
  try {
    body = text ? JSON.parse(text) : null
  } catch {
    body = null
  }
  if (!res.ok) {
    throw new ApiError(res.status, body?.error ?? 'unknown', body?.message ?? '')
  }
  return body as T
}
