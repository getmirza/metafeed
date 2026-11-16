import { useCallback, useRef, useState } from 'react'
import { ApiError } from './api'
import { fa } from './fa'

export function errorMessage(e: unknown): string {
  if (e instanceof ApiError) return e.message || fa.errors.unknown
  if (e instanceof TypeError) return fa.errors.network
  return fa.errors.unknown
}

/** Runs one async action at a time: a second call while it runs is ignored. */
export function useAction() {
  const running = useRef(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const run = useCallback(async (fn: () => Promise<void>): Promise<boolean> => {
    if (running.current) return false
    running.current = true
    setBusy(true)
    setError(null)
    try {
      await fn()
      return true
    } catch (e) {
      setError(errorMessage(e))
      return false
    } finally {
      running.current = false
      setBusy(false)
    }
  }, [])

  return { busy, error, run }
}
