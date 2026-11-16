import Typography from '@mui/material/Typography'
import { fa } from '../fa'

export default function Home() {
  return (
    <>
      <Typography variant="h5" component="h1" gutterBottom>
        {fa.home.title}
      </Typography>
      <Typography color="text.secondary">{fa.home.placeholder}</Typography>
    </>
  )
}
