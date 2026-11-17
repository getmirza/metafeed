import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import IconButton from '@mui/material/IconButton'
import Menu from '@mui/material/Menu'
import MenuItem from '@mui/material/MenuItem'
import Stack from '@mui/material/Stack'
import { type ReactNode, useState } from 'react'
import { fa } from '../fa'
import { react, toggleLike } from '../storyActions'
import { useAction } from '../useAction'
import type { Entry } from './FeedRow'
import Icon from './Icon'

export const gradient = 'linear-gradient(135deg, #075DF0, #14C5E4, #13D8B8)'

/** Like, keep, more, and the assistant button (given by the caller) of one story. Shared by the row and the post page. */
export default function StoryActions({
  projectId,
  entry,
  onChange,
  assistant,
}: {
  projectId: string
  entry: Entry
  onChange: (entry: Entry) => void
  assistant: ReactNode
}) {
  const action = useAction()
  const [menu, setMenu] = useState<HTMLElement | null>(null)
  const stop = (e: React.SyntheticEvent) => e.stopPropagation()
  const run = (fn: () => Promise<Entry>) => action.run(async () => onChange(await fn()))

  return (
    <>
      <Stack direction="row" sx={{ alignItems: 'center', gap: 0.5, mt: 1 }} onClick={stop}>
        <IconButton
          aria-label={fa.feed.like}
          aria-pressed={entry.liked ? 'true' : 'false'}
          onClick={() => run(() => toggleLike(projectId, entry))}
          disabled={action.busy}
          sx={{ color: entry.liked ? 'error.main' : 'text.secondary' }}
        >
          <Icon name="heart" filled={entry.liked} />
        </IconButton>
        <IconButton
          aria-label={fa.feed.keep}
          aria-pressed={entry.reaction === 'add' ? 'true' : 'false'}
          onClick={() => entry.reaction !== 'add' && run(() => react(projectId, entry, 'add'))}
          disabled={action.busy}
          sx={{ color: entry.reaction === 'add' ? 'primary.main' : 'text.secondary' }}
        >
          <Icon name="save" filled={entry.reaction === 'add'} />
        </IconButton>
        <IconButton aria-label={fa.feed.more} aria-haspopup="menu" onClick={(e) => setMenu(e.currentTarget)} sx={{ color: 'text.secondary' }}>
          <Icon name="dots" />
        </IconButton>
        <Menu anchorEl={menu} open={menu !== null} onClose={() => setMenu(null)} onClick={stop}>
          <MenuItem
            disabled={action.busy || entry.reaction === 'reject'}
            onClick={() => {
              setMenu(null)
              run(() => react(projectId, entry, 'reject'))
            }}
          >
            {fa.feed.reject}
          </MenuItem>
        </Menu>
        <Box sx={{ flexGrow: 1 }} />
        {assistant}
      </Stack>
      {action.error && (
        <Alert severity="error" sx={{ mt: 1 }} onClick={stop}>
          {action.error}
        </Alert>
      )}
    </>
  )
}
