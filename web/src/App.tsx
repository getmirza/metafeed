import Box from '@mui/material/Box'
import CircularProgress from '@mui/material/CircularProgress'
import Container from '@mui/material/Container'
import { useEffect, useState } from 'react'
import { Route, Routes } from 'react-router'
import { ApiError, api } from './api'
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

  return (
    <Box sx={{ minHeight: '100vh', overflowX: 'hidden' }}>
      <TopBar userName={user?.name} />
      <Container maxWidth={false} sx={{ maxWidth: 720, py: 3 }}>
        {session.state === 'loading' && (
          <Box sx={{ display: 'flex', justifyContent: 'center', py: 6 }}>
            <CircularProgress aria-label={fa.loading} />
          </Box>
        )}
        {session.state === 'anonymous' && <SignIn />}
        {user && (
          <Routes>
            <Route path="/" element={<Projects />} />
            <Route path="/new" element={<NewProject />} />
            <Route path="/p/:id" element={<Feed />} />
            <Route path="/p/:id/sources" element={<ProjectSources />} />
            <Route path="*" element={<NotFound />} />
          </Routes>
        )}
      </Container>
    </Box>
  )
}
