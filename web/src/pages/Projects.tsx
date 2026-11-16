import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Card from '@mui/material/Card'
import CardActionArea from '@mui/material/CardActionArea'
import CardContent from '@mui/material/CardContent'
import Chip from '@mui/material/Chip'
import CircularProgress from '@mui/material/CircularProgress'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { api } from '../api'
import { fa } from '../fa'
import { errorMessage } from '../useAction'

export type ProjectSummary = {
  id: string
  title: string
  topic: string
  visibility: 'public' | 'private'
  source_count: number
}

export default function Projects() {
  const [projects, setProjects] = useState<ProjectSummary[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let live = true
    api<ProjectSummary[]>('/projects')
      .then((list) => live && setProjects(list))
      .catch((e) => live && setError(errorMessage(e)))
    return () => {
      live = false
    }
  }, [])

  if (error) return <Alert severity="error">{error}</Alert>
  if (!projects) {
    return (
      <Box sx={{ display: 'flex', justifyContent: 'center', py: 6 }}>
        <CircularProgress aria-label={fa.loading} />
      </Box>
    )
  }

  return (
    <Stack spacing={2}>
      <Stack direction="row" sx={{ alignItems: 'center', justifyContent: 'space-between' }}>
        <Typography variant="h5" component="h1">
          {fa.projects.title}
        </Typography>
        {projects.length > 0 && (
          <Button component={Link} to="/new" variant="contained">
            {fa.projects.create}
          </Button>
        )}
      </Stack>
      {projects.length === 0 ? (
        <Stack spacing={2} sx={{ alignItems: 'center', textAlign: 'center', py: 4 }}>
          <Typography color="text.secondary">{fa.projects.empty}</Typography>
          <Button component={Link} to="/new" variant="contained" size="large">
            {fa.projects.first}
          </Button>
        </Stack>
      ) : (
        projects.map((p) => (
          <Card key={p.id} variant="outlined">
            <CardActionArea component={Link} to={`/p/${p.id}`}>
              <CardContent>
                <Typography variant="h6" component="h2">
                  {p.title}
                </Typography>
                <Typography color="text.secondary" sx={{ mb: 1, overflowWrap: 'anywhere' }}>
                  {p.topic}
                </Typography>
                <Stack direction="row" spacing={1}>
                  <Chip size="small" label={fa.projects.sources(p.source_count)} />
                  <Chip size="small" variant="outlined" label={fa.visibility[p.visibility]} />
                </Stack>
              </CardContent>
            </CardActionArea>
          </Card>
        ))
      )}
    </Stack>
  )
}
