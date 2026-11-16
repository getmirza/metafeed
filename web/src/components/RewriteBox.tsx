import Alert from '@mui/material/Alert'
import Button from '@mui/material/Button'
import CircularProgress from '@mui/material/CircularProgress'
import FormControl from '@mui/material/FormControl'
import FormControlLabel from '@mui/material/FormControlLabel'
import FormLabel from '@mui/material/FormLabel'
import Radio from '@mui/material/Radio'
import RadioGroup from '@mui/material/RadioGroup'
import Stack from '@mui/material/Stack'
import TextField from '@mui/material/TextField'
import Typography from '@mui/material/Typography'
import { type FormEvent, useState } from 'react'
import { api } from '../api'
import { fa } from '../fa'
import { readingText } from '../theme'
import { useAction } from '../useAction'

type RewriteFormat = 'short' | 'thread' | 'note'

export default function RewriteBox({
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
  const [format, setFormat] = useState<RewriteFormat>('short')
  const [take, setTake] = useState('')
  const [result, setResult] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)
  const action = useAction()

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    await action.run(async () => {
      const trimmedTake = take.trim()
      const response = await api<{ text: string }>(
        `/projects/${projectId}/stories/${storyId}/rewrite`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ format, ...(trimmedTake ? { take: trimmedTake } : {}) }),
        },
      )
      setResult(response.text)
      setCopied(false)
    })
  }

  if (!open) {
    return (
      <Button variant="text" size="small" onClick={() => setOpen(true)} sx={{ alignSelf: 'flex-start' }}>
        {fa.rewrite.open}
      </Button>
    )
  }

  return (
    <Stack component="form" spacing={1} onSubmit={submit}>
      <FormControl>
        <FormLabel>{fa.rewrite.format}</FormLabel>
        <RadioGroup
          row
          value={format}
          onChange={(event) => setFormat(event.target.value as RewriteFormat)}
        >
          <FormControlLabel value="short" control={<Radio />} label={fa.rewrite.formats.short} />
          <FormControlLabel value="thread" control={<Radio />} label={fa.rewrite.formats.thread} />
          <FormControlLabel value="note" control={<Radio />} label={fa.rewrite.formats.note} />
        </RadioGroup>
      </FormControl>
      <TextField
        label={fa.rewrite.take}
        value={take}
        onChange={(event) => setTake(event.target.value)}
        multiline
        minRows={2}
        disabled={action.busy}
        slotProps={{ htmlInput: { maxLength: 300 } }}
        helperText={fa.rewrite.takeHelp}
      />
      <Button
        type="submit"
        variant="contained"
        size="small"
        disabled={action.busy}
        startIcon={action.busy ? <CircularProgress size={14} color="inherit" /> : undefined}
        sx={{ alignSelf: 'flex-start' }}
      >
        {fa.rewrite.make}
      </Button>
      {action.error && <Alert severity="error">{action.error}</Alert>}
      {result && (
        <Stack spacing={0.75} aria-live="polite" sx={{ p: 2, borderRadius: '8px', bgcolor: 'action.hover' }}>
          <Typography sx={{ ...readingText, whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{result}</Typography>
          <Button
            type="button"
            variant="text"
            size="small"
            onClick={async () => {
              await navigator.clipboard.writeText(result)
              setCopied(true)
            }}
            sx={{ alignSelf: 'flex-start' }}
          >
            {copied ? fa.rewrite.copied : fa.rewrite.copy}
          </Button>
        </Stack>
      )}
    </Stack>
  )
}
