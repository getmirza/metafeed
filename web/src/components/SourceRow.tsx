import Alert from '@mui/material/Alert'
import Avatar from '@mui/material/Avatar'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import CircularProgress from '@mui/material/CircularProgress'
import Dialog from '@mui/material/Dialog'
import DialogActions from '@mui/material/DialogActions'
import DialogContent from '@mui/material/DialogContent'
import DialogContentText from '@mui/material/DialogContentText'
import DialogTitle from '@mui/material/DialogTitle'
import IconButton from '@mui/material/IconButton'
import Menu from '@mui/material/Menu'
import MenuItem from '@mui/material/MenuItem'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { type ReactNode, useState } from 'react'
import { fa } from '../fa'
import { useAction } from '../useAction'
import Icon from './Icon'

type Props = {
  title: string
  detail: string
  /** Share of the week's picks, 0 to 100; no bar when absent. */
  share?: number
  /** Removes the source. When given, a ⋯ menu offers «حذف منبع» after a confirmation. */
  onRemove?: () => Promise<void>
  /** Control at the end of the row (a follow button, a check box). */
  action?: ReactNode
}

export default function SourceRow({ title, detail, share, onRemove, action }: Props) {
  const [anchor, setAnchor] = useState<HTMLElement | null>(null)
  const [confirming, setConfirming] = useState(false)
  const remove = useAction()

  async function confirm() {
    if (!onRemove) return
    const ok = await remove.run(onRemove)
    if (ok) setConfirming(false)
  }

  return (
    <Box sx={{ py: 1.25 }}>
      <Stack direction="row" spacing={1.5} sx={{ alignItems: 'center' }}>
        <Avatar variant="rounded" sx={{ width: 36, height: 36, borderRadius: '10px', bgcolor: 'primary.lighter', color: 'primary.dark', fontSize: '0.95rem', fontWeight: 700 }}>
          {title.trim().charAt(0).toUpperCase()}
        </Avatar>
        <Box sx={{ flexGrow: 1, minWidth: 0 }}>
          <Typography variant="body2" sx={{ fontWeight: 700 }} noWrap>
            {title}
          </Typography>
          <Typography variant="caption" color="text.secondary" component="div" noWrap>
            {detail}
          </Typography>
          {share !== undefined && (
            <Box aria-hidden sx={{ mt: 0.75, height: 4, borderRadius: 2, bgcolor: 'action.hover', overflow: 'hidden' }}>
              <Box sx={{ height: '100%', width: `${share}%`, bgcolor: 'primary.main', borderRadius: 2 }} />
            </Box>
          )}
        </Box>
        {action}
        {onRemove && (
          <>
            <IconButton size="small" aria-label={`${fa.projectPage.sourceMenu}: ${title}`} onClick={(e) => setAnchor(e.currentTarget)} sx={{ color: 'text.secondary' }}>
              <Icon name="dots" sx={{ fontSize: 20 }} />
            </IconButton>
            <Menu open={!!anchor} anchorEl={anchor} onClose={() => setAnchor(null)}>
              <MenuItem
                onClick={() => {
                  setAnchor(null)
                  setConfirming(true)
                }}
                sx={{ color: 'error.main' }}
              >
                {fa.projectPage.sourceRemove}
              </MenuItem>
            </Menu>
            <Dialog open={confirming} onClose={() => !remove.busy && setConfirming(false)}>
              <DialogTitle>{fa.projectPage.sourceRemoveTitle(title)}</DialogTitle>
              <DialogContent>
                <DialogContentText>{fa.projectPage.sourceRemoveText}</DialogContentText>
                {remove.error && <Alert severity="error" sx={{ mt: 1 }}>{remove.error}</Alert>}
              </DialogContent>
              <DialogActions>
                <Button onClick={() => setConfirming(false)} disabled={remove.busy}>
                  {fa.projectPage.cancel}
                </Button>
                <Button
                  color="error"
                  variant="contained"
                  onClick={confirm}
                  disabled={remove.busy}
                  startIcon={remove.busy ? <CircularProgress size={16} color="inherit" /> : undefined}
                >
                  {fa.projectPage.sourceRemoveConfirm}
                </Button>
              </DialogActions>
            </Dialog>
          </>
        )}
      </Stack>
    </Box>
  )
}
