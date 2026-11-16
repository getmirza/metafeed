import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Card from '@mui/material/Card'
import CardActionArea from '@mui/material/CardActionArea'
import Skeleton from '@mui/material/Skeleton'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { api } from '../api'
import Icon from '../components/Icon'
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

  return (
    <Stack spacing={2.5}>
      <Stack direction="row" sx={{ alignItems: 'flex-end', justifyContent: 'space-between', gap: 2 }}>
        <Box>
          <Typography variant="h1">{fa.projects.title}</Typography>
          <Typography variant="body2" color="text.secondary">
            {fa.projects.subtitle}
          </Typography>
        </Box>
        {projects && projects.length > 0 && (
          <Button component={Link} to="/new" variant="contained" startIcon={<Icon name="add" />} sx={{ flexShrink: 0 }}>
            {fa.projects.create}
          </Button>
        )}
      </Stack>

      {!projects &&
        [0, 1].map((i) => <Skeleton key={i} variant="rounded" height={128} sx={{ borderRadius: '18px' }} aria-label={fa.loading} />)}

      {projects?.length === 0 && (
        <Card sx={{ p: { xs: 3, sm: 5 }, textAlign: 'center' }}>
          <Box
            component="img"
            src={`${import.meta.env.BASE_URL}logo-mark.svg`}
            alt=""
            sx={{ width: 64, height: 64, mb: 2 }}
          />
          <Typography variant="h2" sx={{ mb: 1 }}>
            {fa.projects.emptyTitle}
          </Typography>
          <Typography color="text.secondary" sx={{ mb: 3, maxWidth: 420, mx: 'auto' }}>
            {fa.projects.empty}
          </Typography>
          <Button component={Link} to="/new" variant="contained" size="large" startIcon={<Icon name="add" />}>
            {fa.projects.first}
          </Button>
        </Card>
      )}

      {projects?.map((p) => (
        <Card key={p.id}>
          <CardActionArea component={Link} to={`/p/${p.id}`} sx={{ p: 2.5 }}>
            <Stack direction="row" sx={{ alignItems: 'center', gap: 2 }}>
              <Box sx={{ flexGrow: 1, minWidth: 0 }}>
                <Typography variant="h2">{p.title}</Typography>
                <Typography
                  variant="body2"
                  color="text.secondary"
                  sx={{ display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden' }}
                >
                  {p.topic}
                </Typography>
                <Stack direction="row" sx={{ mt: 1.25, gap: 2, color: 'text.secondary', alignItems: 'center' }}>
                  <Typography variant="caption" sx={{ fontWeight: 600 }}>
                    {fa.projects.sources(p.source_count)}
                  </Typography>
                  <Stack direction="row" sx={{ alignItems: 'center', gap: 0.5 }}>
                    <Icon name={p.visibility === 'private' ? 'lock' : 'globe'} sx={{ fontSize: 15 }} />
                    <Typography variant="caption" sx={{ fontWeight: 600 }}>
                      {fa.visibility[p.visibility]}
                    </Typography>
                  </Stack>
                </Stack>
              </Box>
              <Box
                sx={{
                  width: 36,
                  height: 36,
                  flexShrink: 0,
                  borderRadius: '50%',
                  display: 'grid',
                  placeItems: 'center',
                  bgcolor: 'action.hover',
                  color: 'primary.main',
                }}
              >
                <Icon name="back" sx={{ fontSize: 20, transform: 'scaleX(-1)' }} />
              </Box>
            </Stack>
          </CardActionArea>
        </Card>
      ))}
    </Stack>
  )
}
