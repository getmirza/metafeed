import Button from '@mui/material/Button'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { fa } from '../fa'

// The Mirza sign-in page on the same host; it accepts a relative returnTo.
const SIGN_IN_URL: string = import.meta.env.VITE_SIGN_IN_URL || '/auth/sign-in'

export default function SignIn() {
  const back = window.location.pathname + window.location.search
  const href = `${SIGN_IN_URL}?returnTo=${encodeURIComponent(back)}`
  return (
    <Stack spacing={3} sx={{ alignItems: 'center', textAlign: 'center', py: 4 }}>
      <Typography>{fa.signIn.text}</Typography>
      <Button variant="contained" size="large" href={href}>
        {fa.signIn.button}
      </Button>
    </Stack>
  )
}
