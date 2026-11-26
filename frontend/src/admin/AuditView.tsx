import { useQuery } from '@tanstack/react-query'
import { X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, type Me } from './api'
import { ACTION_LABEL, FIELD_LABEL, fmtDateTime } from './labels'
import { Button, Card, Input, Notice, Select } from './ui'

const PAGE = 50

export function AuditView({ me }: { me: Me }) {
  const [entity, setEntity] = useState('')
  const [username, setUsername] = useState('')
  const [action, setAction] = useState('')
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold">Журнал действий</h1>
        <p className="text-sm text-muted">
          Каждая правка каталога сохраняется с версиями «до» и «после». {me.role === 'admin'
            ? 'Администратор видит также входы и действия с учётными записями.'
            : 'Входы и действия с учётными записями видит администратор.'}
        </p>
      </div>
      <Card>
        <div className="grid gap-3 sm:grid-cols-3">
        <Input aria-label="Логин сотрудника" placeholder="Логин сотрудника" value={username} maxLength={32}
          onChange={(e) => setUsername(e.target.value.toLowerCase().replace(/[^a-z0-9._-]/g, ''))} />
        <Select aria-label="Вид действия" value={action} onChange={(e) => setAction(e.target.value)}>
          <option value="">Все действия</option>
          {Object.entries(ACTION_LABEL).filter(([key]) => me.role === 'admin' ||
            ['create', 'update', 'archive', 'restore', 'import', 'photo_upload'].includes(key))
            .map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </Select>
        <Input aria-label="ID записи каталога" placeholder="ID записи каталога" value={entity} maxLength={64}
          onChange={(e) => setEntity(e.target.value.toLowerCase().replace(/[^a-z0-9-]/g, ''))} />
        </div>
      </Card>
      <Card><AuditList key={JSON.stringify([entity, username, action])} me={me} username={username || undefined}
        action={action || undefined} entityId={entity.length >= 2 ? entity : undefined} /></Card>
    </div>
  )
}

export function AuditList({ entityId, username, action, compact = false }: {
  me: Me; entityId?: string; username?: string; action?: string; compact?: boolean
}) {
  const [page, setPage] = useState(0)
  const [open, setOpen] = useState<number | null>(null)
  const limit = compact ? 10 : PAGE
  const q = useQuery({
    queryKey: ['audit', entityId ?? '', username, action, page, limit],
    queryFn: () => api.audit({ entity_id: entityId, username, action, limit: limit + 1, offset: page * limit }),
  })
  if (q.error) return <Notice tone="error">{(q.error as Error).message}</Notice>
  if (!q.data) return <div className="text-sm text-muted">Загрузка…</div>
  if (q.data.length === 0) return <div className="text-sm text-muted">Записей нет</div>
  return (
    <div className="space-y-3">
      <ul className="divide-y divide-line">
        {q.data.slice(0, limit).map((a) => (
          <li key={a.id}>
            <button onClick={() => setOpen(a.id)} className="w-full py-2 text-left hover:bg-bg">
              <div className="flex flex-wrap items-baseline gap-x-2 text-sm">
                <span className="font-semibold">{ACTION_LABEL[a.action] ?? a.action}</span>
                {!compact && a.entity_id && <span className="font-mono text-xs text-muted">{a.entity_id}</span>}
                <span className="ml-auto text-xs text-muted">{fmtDateTime(a.at)}</span>
              </div>
              <div className="text-xs text-muted">
                {a.username}{a.ip_masked ? ` · ${a.ip_masked}` : ''}
                {a.changed.length > 0 && <> · {a.changed.map((c) => FIELD_LABEL[c] ?? c).join(', ')}</>}
              </div>
            </button>
          </li>
        ))}
      </ul>
      {!compact && (
        <div className="flex gap-2">
          <Button disabled={page === 0} onClick={() => setPage(page - 1)}>Новее</Button>
          <Button disabled={q.data.length <= limit} onClick={() => setPage(page + 1)}>Старее</Button>
        </div>
      )}
      {open !== null && <AuditModal id={open} onClose={() => setOpen(null)} />}
    </div>
  )
}

function AuditModal({ id, onClose }: { id: number; onClose: () => void }) {
  const q = useQuery({ queryKey: ['audit-detail', id], queryFn: () => api.auditDetail(id) })
  const d = q.data
  useEffect(() => {
    const on = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', on)
    return () => window.removeEventListener('keydown', on)
  }, [onClose])
  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-slate-900/40 p-4" onClick={onClose}>
      <div role="dialog" aria-modal="true" className="max-h-[85vh] w-full max-w-3xl overflow-y-auto rounded-2xl bg-card p-5"
        onClick={(e) => e.stopPropagation()}>
        <div className="mb-3 flex items-center justify-between">
          <h3 className="text-lg font-semibold">{d ? `${ACTION_LABEL[d.action] ?? d.action}: ${d.entity_id ?? ''}` : 'Загрузка…'}</h3>
          <button onClick={onClose} aria-label="Закрыть"><X className="size-5" /></button>
        </div>
        {d && (
          <>
            <p className="mb-3 text-sm text-muted">{fmtDateTime(d.at)} · {d.username}</p>
            {d.changed.length === 0 && <p className="text-sm text-muted">Без изменений полей</p>}
            <div className="space-y-3">
              {d.changed.map((k) => (
                <div key={k} className="rounded-xl border border-line">
                  <div className="border-b border-line bg-bg px-3 py-1.5 text-sm font-semibold">{FIELD_LABEL[k] ?? k}</div>
                  <div className="grid grid-cols-1 gap-0 sm:grid-cols-2">
                    <pre className="overflow-x-auto whitespace-pre-wrap break-words bg-red-50/60 p-3 text-xs">{show(d.before?.[k])}</pre>
                    <pre className="overflow-x-auto whitespace-pre-wrap break-words bg-emerald-50/60 p-3 text-xs">{show(d.after?.[k])}</pre>
                  </div>
                </div>
              ))}
            </div>
          </>
        )}
      </div>
    </div>
  )
}

const show = (v: unknown) => (v === undefined ? '—' : typeof v === 'string' ? v : JSON.stringify(v, null, 2))
