import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { historyApi, apiError } from '@/lib/api'
import { Button } from '@/components/ui/button'

export function ProjectWorkspace({ id, name, archived, saved }: { id: number; name: string; archived?: boolean; saved: () => Promise<unknown> }) {
  const [title, setTitle] = useState(name)
  const [confirmDelete, setConfirmDelete] = useState('')
  const navigate = useNavigate()
  const cache = useQueryClient()
  const revisions = useQuery({ queryKey: ['revisions', id], queryFn: async () => (await historyApi.revisions(id)).data })
  const action = useMutation({ mutationFn: (work: () => Promise<unknown>) => work(), onSuccess: async () => { await saved(); await cache.invalidateQueries({ queryKey: ['projects'] }); await cache.invalidateQueries({ queryKey: ['archived-projects'] }); await cache.invalidateQueries({ queryKey: ['dashboard'] }) } })
  const remove = useMutation({ mutationFn: () => historyApi.lifecycle(id, 'delete', confirmDelete), onSuccess: async () => { await cache.invalidateQueries({ queryKey: ['projects'] }); await cache.invalidateQueries({ queryKey: ['archived-projects'] }); await cache.invalidateQueries({ queryKey: ['dashboard'] }); navigate('/projects', { replace: true }) } })
  return <details className="border rounded p-4 print:hidden"><summary className="cursor-pointer font-semibold">Project details and revision timeline</summary>
    <div className="space-y-4 mt-4">
      <form onSubmit={e => { e.preventDefault(); action.mutate(() => historyApi.rename(id, { name: title, expected_name: name })) }} className="flex flex-wrap items-end gap-3">
        <label className="flex-1">Project name<input className="block w-full rounded border bg-secondary p-2" required maxLength={120} value={title} onChange={e => setTitle(e.target.value)} /></label>
        <Button disabled={action.isPending || archived || !title.trim()}>Save name</Button>
      </form>
      <Button variant="outline" disabled={action.isPending} onClick={() => action.mutate(() => historyApi.lifecycle(id, archived ? 'restore' : 'archive'))}>{archived ? 'Restore project' : 'Archive project'}</Button>
      {action.isError && <p role="alert" className="text-danger">{apiError(action.error)}</p>}
      {action.isSuccess && <p role="status">Project updated.</p>}
      <details className="border border-danger/40 rounded p-3">
        <summary className="cursor-pointer text-sm text-danger">Delete project</summary>
        <form className="mt-3 space-y-2" onSubmit={e => { e.preventDefault(); remove.mutate() }}>
          <p className="text-sm text-muted-foreground">Type <strong className="text-foreground">{name}</strong> to move this project to trash. Deleted projects can be restored for 30 days before permanent purge.</p>
          <label className="block text-sm">Confirm project name<input className="block w-full rounded border bg-secondary p-2 mt-1" value={confirmDelete} onChange={e => setConfirmDelete(e.target.value)} /></label>
          <Button type="submit" variant="destructive" disabled={remove.isPending || confirmDelete !== name}>{remove.isPending ? 'Deleting…' : 'Delete project'}</Button>
          {remove.isError && <p role="alert" className="text-danger">{apiError(remove.error)}</p>}
        </form>
      </details>
      <h3 className="font-semibold">Revision timeline</h3>
      {revisions.isPending ? <p role="status">Loading revisions…</p> : revisions.isError ? <p role="alert">{apiError(revisions.error)} <button onClick={() => revisions.refetch()}>Retry</button></p> : <ol className="space-y-2">{revisions.data.items.map(revision => <li key={revision.id}><Link className="underline text-primary" to={`/projects/${id}/revisions/${revision.id}`}>Revision {revision.number} — {revision.state}</Link><span> · {revision.artifacts.length} sources · {revision.analysis_profile?.replace(/_/g, ' ') || 'Legacy scope'}</span></li>)}</ol>}
      {(revisions.data?.total || 0) > 100 && <p>Showing the newest 100 revisions.</p>}
    </div>
  </details>
}
