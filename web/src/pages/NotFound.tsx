import Button from '@mui/material/Button'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { Link } from 'react-router'
import { fa } from '../fa'

export default function NotFound() {
  return (
    <Stack spacing={2} sx={{ alignItems: 'flex-start' }}>
      <Typography variant="h5" component="h1">
        {fa.notFound.title}
      </Typography>
      <Typography color="text.secondary">{fa.notFound.text}</Typography>
      <Button component={Link} to="/">
        {fa.notFound.back}
      </Button>
    </Stack>
  )
}
