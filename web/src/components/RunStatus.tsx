import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import CircularProgress from '@mui/material/CircularProgress'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { useEffect, useRef, useState } from 'react'
import { ApiError, api } from '../api'
import { fa } from '../fa'
import { errorMessage, useAction } from '../useAction'

const POLL_MS = 5000
const GIVE_UP_MS = 10 * 60 * 1000

type Phase = 'loading' | 'none' | 'building' | 'failed' | 'timeout'
type Run = { request_id: string; status: 'queued' | 'running' | 'done' | 'failed' }

export default function RunStatus({ projectId, onDone }: { projectId: string; onDone: () => void }) {
  const [phase, setPhase] = useState<Phase>('loading')
  const [pollError, setPollError] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)
  const start = useAction()
  const onDoneRef = useRef(onDone)
  useEffect(() => {
    onDoneRef.current = onDone
  })

  useEffect(() => {
    let live = true
    let timer: ReturnType<typeof setTimeout> | undefined
    const began = Date.now()

    async function check() {
      try {
        const run = await api<Run>(`/projects/${projectId}/run`)
        if (!live) return
        setPollError(null)
        if (run.status === 'done') return onDoneRef.current()
        if (run.status === 'failed') return setPhase('failed')
        if (Date.now() - began >= GIVE_UP_MS) return setPhase('timeout')
        setPhase('building')
        timer = setTimeout(check, POLL_MS)
      } catch (e) {
        if (!live) return
        if (e instanceof ApiError && e.status === 404) return setPhase('none')
        setPollError(errorMessage(e))
        setPhase('failed')
      }
    }
    check()
    return () => {
      live = false
      clearTimeout(timer)
    }
  }, [projectId, attempt])

  async function queue() {
    const ok = await start.run(async () => {
      await api(`/projects/${projectId}/run`, { method: 'POST' })
    })
    if (ok) {
      setPhase('loading')
      setAttempt((n) => n + 1)
    }
  }

  const button = (label: string) => (
    <Button
      variant="contained"
      onClick={queue}
      disabled={start.busy}
      startIcon={start.busy ? <CircularProgress size={16} color="inherit" /> : undefined}
    >
      {label}
    </Button>
  )

  return (
    <Stack
      spacing={2}
      sx={{ alignItems: 'center', textAlign: 'center', py: 5, px: 3, border: 1, borderColor: 'divider', borderRadius: '12px', bgcolor: 'background.paper' }}
    >
      {(phase === 'loading' || phase === 'building') && (
        <>
          <CircularProgress aria-label={fa.loading} />
          {phase === 'building' && (
            <>
              <Typography variant="h2">{fa.run.building}</Typography>
              <Typography variant="body2" color="text.secondary" sx={{ maxWidth: 420 }}>
                {fa.run.buildingHint}
              </Typography>
            </>
          )}
        </>
      )}
      {phase === 'none' && (
        <>
          <Box component="img" src={`${import.meta.env.BASE_URL}logo-mark.svg`} alt="" sx={{ width: 56, height: 56 }} />
          <Typography variant="h2">{fa.run.noneTitle}</Typography>
          <Typography color="text.secondary">{fa.run.none}</Typography>
          {button(fa.run.start)}
        </>
      )}
      {phase === 'failed' && (
        <>
          <Typography>{fa.run.failed}</Typography>
          {pollError && <Alert severity="error">{pollError}</Alert>}
          {button(fa.run.retry)}
        </>
      )}
      {phase === 'timeout' && <Typography>{fa.run.timeout}</Typography>}
      {start.error && <Alert severity="error">{start.error}</Alert>}
    </Stack>
  )
}
