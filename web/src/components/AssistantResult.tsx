import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import CircularProgress from '@mui/material/CircularProgress'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { fa } from '../fa'
import { readingText } from '../theme'
import Icon from './Icon'
import { gradient } from './StoryActions'

export type AssistAction = 'summary' | 'notes' | 'why'

/** The answer of one assistant action, under the chips. Shows the API's Persian message when the call fails. */
export default function AssistantResult({
  action,
  text,
  busy,
  error,
}: {
  action: AssistAction
  text: string | null
  busy: boolean
  error: string | null
}) {
  const lines = (text ?? '')
    .split('\n')
    .map((l) => l.replace(/^\s*[-•*]\s*/, '').trim())
    .filter(Boolean)
  const list = action !== 'why' && lines.length > 1
  return (
    <Stack spacing={1} aria-live="polite" sx={{ p: 2, borderRadius: '12px', bgcolor: 'action.hover' }}>
      <Stack direction="row" sx={{ alignItems: 'center', gap: 1, fontWeight: 700 }}>
        <Box sx={{ width: 24, height: 24, borderRadius: '50%', display: 'grid', placeItems: 'center', color: '#fff', backgroundImage: gradient }}>
          <Icon name="spark" sx={{ fontSize: 14 }} />
        </Box>
        <Typography variant="body2" sx={{ fontWeight: 700 }}>
          {fa.assistant[action].result}
        </Typography>
        {busy && <CircularProgress size={14} aria-label={fa.assistant.working} />}
      </Stack>
      {error && <Alert severity="error">{error}</Alert>}
      {text &&
        (list ? (
          <Box component="ul" sx={{ m: 0, pl: 2.5, ...readingText }}>
            {lines.map((l, i) => (
              <li key={i}>{l}</li>
            ))}
          </Box>
        ) : (
          <Typography sx={{ ...readingText, whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{text}</Typography>
        ))}
    </Stack>
  )
}
