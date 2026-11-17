import { api } from './api'
import type { Entry } from './components/FeedRow'

const base = (projectId: string, entry: Entry) => `/projects/${projectId}/stories/${entry.story_id}`

/** Likes or unlikes a story; resolves to the entry as the API now has it. */
export async function toggleLike(projectId: string, entry: Entry): Promise<Entry> {
  const updated = await api<Entry>(`${base(projectId, entry)}/like`, { method: entry.liked ? 'DELETE' : 'PUT' })
  return { ...entry, ...updated }
}

/** Keeps («add») or rejects a story. */
export async function react(projectId: string, entry: Entry, kind: 'add' | 'reject'): Promise<Entry> {
  const updated = await api<Entry>(`${base(projectId, entry)}/reaction`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ kind }),
  })
  return { ...entry, ...updated }
}
