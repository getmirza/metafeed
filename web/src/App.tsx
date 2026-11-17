import Box from '@mui/material/Box'
import CircularProgress from '@mui/material/CircularProgress'
import Container from '@mui/material/Container'
import Typography from '@mui/material/Typography'
import { useEffect, useState } from 'react'
import { Navigate, Route, Routes, useParams } from 'react-router'
import { ApiError, api } from './api'
import Shell from './components/Shell'
import TopBar from './components/TopBar'
import { fa } from './fa'
import Feed from './pages/Feed'
import NewProject from './pages/NewProject'
import NotFound from './pages/NotFound'
import ProjectSources from './pages/ProjectSources'
import Projects from './pages/Projects'
import SignIn from './pages/SignIn'

export type User = { id: string; name: string }
type Session = { state: 'loading' } | { state: 'anonymous' } | { state: 'user'; user: User }

export default function App() {
  const [session, setSession] = useState<Session>({ state: 'loading' })

  useEffect(() => {
    let live = true
    api<User>('/me')
      .then((user) => live && setSession({ state: 'user', user }))
      .catch((e) => {
        if (!live) return
        // Any failure keeps the person out; 401 is the normal "not signed in" case.
        if (!(e instanceof ApiError && e.status === 401)) console.error(e)
        setSession({ state: 'anonymous' })
      })
    return () => {
      live = false
    }
  }, [])

  const user = session.state === 'user' ? session.user : null

  if (user) {
    return (
      <Shell userName={user.name}>
        <Routes>
          <Route path="/" element={<Projects />} />
          <Route path="/new" element={<NewProject />} />
          <Route path="/me" element={<Soon />} />
          <Route path="/p/:id" element={<Feed />} />
          <Route path="/p/:id/s/:storyId" element={<Soon />} />
          <Route path="/p/:id/settings" element={<ProjectSources />} />
          <Route path="/p/:id/sources" element={<SourcesRedirect />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </Shell>
    )
  }

  return (
    <Box sx={{ minHeight: '100vh', overflowX: 'hidden' }}>
      <TopBar />
      <Container maxWidth={false} sx={{ maxWidth: 720, py: 3 }}>
        {session.state === 'loading' && (
          <Box sx={{ display: 'flex', justifyContent: 'center', py: 6 }}>
            <CircularProgress aria-label={fa.loading} />
          </Box>
        )}
        {session.state === 'anonymous' && <SignIn />}
      </Container>
    </Box>
  )
}

// Until the page of a later task lands, its route shows one short line.
function Soon() {
  return <Typography color="text.secondary">{fa.shell.soon}</Typography>
}

function SourcesRedirect() {
  const { id = '' } = useParams()
  return <Navigate to={`/p/${id}/settings`} replace />
}
