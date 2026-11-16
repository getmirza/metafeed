import Button from '@mui/material/Button'
import Stack from '@mui/material/Stack'
import { Link, useParams } from 'react-router'
import { fa } from '../fa'

// Placeholder until T07 replaces it with today's feed.
export default function Feed() {
  const { id = '' } = useParams()
  return (
    <Stack spacing={2} sx={{ alignItems: 'flex-start' }}>
      <Button component={Link} to={`/p/${id}/sources`}>
        {fa.project.sources}
      </Button>
      <Button component={Link} to="/">
        {fa.sources.allProjects}
      </Button>
    </Stack>
  )
}
