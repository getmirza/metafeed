import Alert from '@mui/material/Alert'
import Button from '@mui/material/Button'
import CircularProgress from '@mui/material/CircularProgress'
import Link from '@mui/material/Link'
import Stack from '@mui/material/Stack'
import TextField from '@mui/material/TextField'
import Typography from '@mui/material/Typography'
import { type FormEvent, useState } from 'react'
import { api } from '../api'
import { fa } from '../fa'
import { readingText } from '../theme'
import { useAction } from '../useAction'

type SourceLink = {
  readonly title: string
  readonly url: string
  readonly source: string | null
}

type AskResponse = {
  readonly answer: string
  readonly links: readonly SourceLink[]
}

export default function AskBox({
  projectId,
  storyId,
  open: openProp,
}: {
  projectId: string
  storyId: string
  /** Set by the story card, which owns the toggle. Without it the box shows its own toggle. */
  open?: boolean
}) {
  const [selfOpen, setOpen] = useState(false)
  const open = openProp ?? selfOpen
  const [question, setQuestion] = useState('')
  const [result, setResult] = useState<AskResponse | null>(null)
  const action = useAction()
  const length = question.trim().length
  const valid = length >= 5 && length <= 300

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!valid) return
    await action.run(async () => {
      const response = await api<AskResponse>(`/projects/${projectId}/stories/${storyId}/ask`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: question.trim() }),
      })
      setResult(response)
    })
  }

  if (!open) {
    return (
      <Link
        href="#"
        onClick={(event) => {
          event.preventDefault()
          setOpen(true)
        }}
      >
        {fa.ask.open}
      </Link>
    )
  }

  return (
    <Stack component="form" spacing={1} onSubmit={submit}>
      <TextField
        label={fa.ask.question}
        value={question}
        onChange={(event) => setQuestion(event.target.value)}
        multiline
        minRows={2}
        disabled={action.busy}
        slotProps={{ htmlInput: { minLength: 5, maxLength: 300 } }}
        helperText={fa.ask.questionHelp}
      />
      <Button
        type="submit"
        variant="contained"
        size="small"
        disabled={action.busy || !valid}
        startIcon={action.busy ? <CircularProgress size={14} color="inherit" /> : undefined}
        sx={{ alignSelf: 'flex-start' }}
      >
        {fa.ask.send}
      </Button>
      {action.error && <Alert severity="error">{action.error}</Alert>}
      {result && (
        <Stack spacing={0.75} aria-live="polite" sx={{ p: 2, borderRadius: '8px', bgcolor: 'action.hover' }}>
          <Typography sx={readingText}>{result.answer}</Typography>
          {result.links.map((link) => (
            <Link
              key={link.url}
              href={link.url}
              target="_blank"
              rel="noopener noreferrer"
              variant="body2"
              sx={{ overflowWrap: 'anywhere' }}
            >
              {link.title}
              {link.source ? ` — ${link.source}` : ''}
            </Link>
          ))}
        </Stack>
      )}
    </Stack>
  )
}
