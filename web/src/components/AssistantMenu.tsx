import Box from '@mui/material/Box'
import Drawer from '@mui/material/Drawer'
import ListItemButton from '@mui/material/ListItemButton'
import Popover from '@mui/material/Popover'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import useMediaQuery from '@mui/material/useMediaQuery'
import { fa } from '../fa'
import Icon, { type IconName } from './Icon'
import { WIDE } from './Shell'
import { gradient } from './StoryActions'

export type MenuChoice = 'ask' | 'summary' | 'notes' | 'why' | 'rewrite'

const items: { id: MenuChoice; icon: IconName }[] = [
  { id: 'ask', icon: 'ask' },
  { id: 'summary', icon: 'spark' },
  { id: 'notes', icon: 'save' },
  { id: 'why', icon: 'spark' },
  { id: 'rewrite', icon: 'share' },
]

/** The assistant menu: a bottom sheet on narrow screens, a popover from the assistant button on wide ones. */
export default function AssistantMenu({
  anchor,
  kept,
  onClose,
  onPick,
}: {
  anchor: HTMLElement | null
  kept: boolean
  onClose: () => void
  onPick: (choice: MenuChoice) => void
}) {
  const wide = useMediaQuery(WIDE)
  const open = anchor !== null

  const content = (
    <Box role="menu" aria-label={fa.assistant.title} sx={{ p: 1, minWidth: wide ? 320 : undefined }}>
      <Stack direction="row" sx={{ alignItems: 'center', gap: 1, px: 1.5, py: 1 }}>
        <Box sx={{ width: 28, height: 28, borderRadius: '50%', display: 'grid', placeItems: 'center', color: '#fff', backgroundImage: gradient }}>
          <Icon name="spark" sx={{ fontSize: 16 }} />
        </Box>
        <Typography sx={{ fontWeight: 700 }}>{fa.assistant.title}</Typography>
        <Typography variant="caption" color="text.secondary">
          {fa.assistant.subtitle}
        </Typography>
      </Stack>
      {items.map(({ id, icon }) => {
        const locked = id === 'rewrite' && !kept
        return (
          <ListItemButton
            key={id}
            role="menuitem"
            disabled={locked}
            onClick={() => {
              onClose()
              onPick(id)
            }}
            sx={{ borderRadius: '8px', gap: 1.5, alignItems: 'center' }}
          >
            <Icon name={icon} sx={{ color: 'text.secondary' }} />
            <Box>
              <Typography sx={{ fontWeight: 700 }}>{fa.assistant[id].label}</Typography>
              <Typography variant="caption" color="text.secondary">
                {locked ? fa.assistant.rewrite.keepFirst : fa.assistant[id].hint}
              </Typography>
            </Box>
          </ListItemButton>
        )
      })}
    </Box>
  )

  if (wide) {
    return (
      <Popover
        open={open}
        anchorEl={anchor}
        onClose={onClose}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'left' }}
        transformOrigin={{ vertical: 'top', horizontal: 'left' }}
      >
        {content}
      </Popover>
    )
  }
  return (
    <Drawer anchor="bottom" open={open} onClose={onClose} slotProps={{ paper: { sx: { borderRadius: '16px 16px 0 0', pb: 2 } } }}>
      {content}
    </Drawer>
  )
}
