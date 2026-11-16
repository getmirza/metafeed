import Button from '@mui/material/Button'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { fa } from '../fa'

const SSO_LOGIN_URL: string = import.meta.env.VITE_SSO_LOGIN_URL || 'https://sso.getmirza.ir/login'

export default function SignIn() {
  const href = `${SSO_LOGIN_URL}?callback=${encodeURIComponent(window.location.href)}`
  return (
    <Stack spacing={3} sx={{ alignItems: 'center', textAlign: 'center', py: 4 }}>
      <Typography>{fa.signIn.text}</Typography>
      <Button variant="contained" size="large" href={href}>
        {fa.signIn.button}
      </Button>
    </Stack>
  )
}
