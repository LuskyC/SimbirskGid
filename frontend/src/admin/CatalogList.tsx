import { useQuery } from '@tanstack/react-query'
import { Plus, Search } from 'lucide-react'
import { useEffect, useState } from 'react'
import { rub } from '../format'
import { api, type Me } from './api'
import { go } from './nav'
import { fmtDateTime, KIND_LABEL, ZONE_LABEL } from './labels'
import { Badge, Button, Card, Input, Notice, Select } from './ui'

interface Filters { kind: string; zone: string; status: string; unverified: boolean; q: string }
const KEY = 'guide-admin-filters'

function loadFilters(): Filters {
  const def = { kind: '', zone: '', status: 'active', unverified: false, q: '' }
  try { return { ...def, ...JSON.parse(sessionStorage.getItem(KEY) ?? '{}') } } catch { return def }
}

export function CatalogList({ me }: { me: Me }) {
  const [f, setF] = useState<Filters>(loadFilters)
  const [q, setQ] = useState(f.q)
  useEffect(() => { try { sessionStorage.setItem(KEY, JSON.stringify(f)) } catch { /* без хранилища */ } }, [f])
  useEffect(() => {
    const t = setTimeout(() => setF((cur) => ({ ...cur, q })), 250)
    return () => clearTimeout(t)
  }, [q])

  const list = useQuery({ queryKey: ['entities', f], queryFn: () => api.entities(f) })
  const all = useQuery({ queryKey: ['entities', 'stats'], queryFn: () => api.entities({ status: 'active' }) })
  const stats = all.data && {
    total: all.data.length,
    demo: all.data.filter((e) => e.demo).length,
    check: all.data.filter((e) => !e.demo && e.needs_check.length).length,
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Каталог</h1>
          {stats && (
            <p className="text-sm text-muted">
              Активных записей: {stats.total}. Заглушек: {stats.demo}. Требуют проверки: {stats.check}.
            </p>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="primary" onClick={() => go('new/place')}><Plus className="size-4" /> Место</Button>
          <Button onClick={() => go('new/hotel')}><Plus className="size-4" /> Жильё</Button>
          <Button onClick={() => go('new/restaurant')}><Plus className="size-4" /> Кафе</Button>
        </div>
      </div>

      <Card>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-[2fr_1fr_1fr_1fr_auto]">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-2.5 size-4 text-muted" />
            <Input placeholder="Поиск по названию или id" value={q} onChange={(e) => setQ(e.target.value)} className="pl-9" maxLength={100} />
          </div>
          <Select value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })} aria-label="Тип">
            <option value="">Все типы</option>
            <option value="place">Места</option>
            <option value="hotel">Жильё</option>
            <option value="restaurant">Кафе</option>
          </Select>
          <Select value={f.zone} onChange={(e) => setF({ ...f, zone: e.target.value })} aria-label="Район">
            <option value="">Все районы</option>
            {Object.entries(ZONE_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </Select>
          <Select value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })} aria-label="Статус">
            <option value="active">Активные</option>
            <option value="archived">В архиве</option>
            <option value="all">Все</option>
          </Select>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={f.unverified} onChange={(e) => setF({ ...f, unverified: e.target.checked })} />
            Только непроверенные
          </label>
        </div>
      </Card>

      {list.error && <Notice tone="error">{(list.error as Error).message}</Notice>}

      <div className="overflow-hidden rounded-2xl border border-line bg-card">
        <div className="hidden grid-cols-[minmax(0,3fr)_1fr_1fr_1fr_minmax(0,2fr)_1.3fr] gap-3 border-b border-line bg-bg px-4 py-2 text-xs font-semibold uppercase tracking-wide text-muted md:grid">
          <span>Название</span><span>Тип</span><span>Район</span><span>Цена</span><span>Статус</span><span>Изменено</span>
        </div>
        {list.isLoading && <div className="p-6 text-center text-muted">Загрузка…</div>}
        {list.data?.length === 0 && <div className="p-6 text-center text-muted">Ничего не найдено</div>}
        <ul className="divide-y divide-line">
          {list.data?.map((e) => (
            <li key={e.id}>
              <a href={`#/entity/${e.id}`}
                className="grid grid-cols-1 gap-1 px-4 py-3 hover:bg-bg md:grid-cols-[minmax(0,3fr)_1fr_1fr_1fr_minmax(0,2fr)_1.3fr] md:items-center md:gap-3">
                <span className="min-w-0">
                  <span className="block truncate font-medium">{e.title}</span>
                  <span className="block truncate font-mono text-xs text-muted">{e.id}</span>
                </span>
                <span className="text-sm">{KIND_LABEL[e.kind]}</span>
                <span className="text-sm">{ZONE_LABEL[e.zone] ?? e.zone}</span>
                <span className="text-sm">{e.price_rub == null ? '—' : e.price_rub === 0 ? 'бесплатно' : rub(e.price_rub)}</span>
                <span className="flex flex-wrap gap-1">
                  {!e.active && <Badge tone="gray">архив</Badge>}
                  {e.demo && <Badge tone="red">заглушка</Badge>}
                  {e.needs_check.map((n) => <Badge key={n} tone="amber">{n}</Badge>)}
                  {e.active && !e.demo && e.needs_check.length === 0 && <Badge tone="green">проверено</Badge>}
                </span>
                <span className="text-xs text-muted">{fmtDateTime(e.updated_at)}<br />{e.updated_by ?? ''}</span>
              </a>
            </li>
          ))}
        </ul>
      </div>
      {me.role !== 'admin' && <p className="text-xs text-muted">Архивировать записи может только администратор.</p>}
    </div>
  )
}
