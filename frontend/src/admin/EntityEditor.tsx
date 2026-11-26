import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Archive, ArchiveRestore, ArrowLeft, CheckCheck, History, Save } from 'lucide-react'
import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { api, ApiError, type EntityData, type EntityOut, type FieldError, type Hours, type Kind, type LinkData, type Me, type Meta, type PhotoData, type Price } from './api'
import { go } from './nav'
import { AuditList } from './AuditView'
import {
  CATEGORY_LABEL, FIELD_LABEL, fieldPath, fmtDateTime, INTEREST_LABEL, KIND_LABEL, MEAL_LABEL, TIER_LABEL, WEEKDAYS,
} from './labels'
import { PointPicker } from './PointPicker'
import { Badge, Button, Card, Field, Input, Notice, Select, Textarea } from './ui'

const today = () => new Date().toISOString().slice(0, 10)
const PRICE_KEY: Record<Kind, 'price' | 'price_per_night' | 'avg_bill'> = {
  place: 'price', hotel: 'price_per_night', restaurant: 'avg_bill',
}
const emptyPrice = (): Price => ({ adult_rub: 0, reduced_rub: null, checked_at: null, source_url: null, verified: false })
const allWeek = (open: string | null, close: string | null): Hours[] =>
  Array.from({ length: 7 }, (_, weekday) => ({ weekday, open, close }))

function template(kind: Kind): EntityData {
  const base: EntityData = {
    id: '', title: '', zone: 'center', address: '', lat: 54.3175, lon: 48.404, hours: allWeek('10:00', '18:00'),
    accessible: false, description: '', tip: null, photos: [], links: [], reviews: [], rating: 4.5, demo: false,
    needs_check: ['координаты', 'часы', 'цена'], sources: [],
  }
  if (kind === 'place') return { ...base, category: 'museum', interests: ['history'], price: emptyPrice(), duration_min: 60,
    price_per: 'person', group_max: null, slot: 'day', months: [] }
  if (kind === 'hotel') return { ...base, hours: allWeek('00:00', '23:59'), category: 'hotel_3', price_per_night: emptyPrice(),
    room_capacity: 2, breakfast_included: false, affiliate_url: null }
  return { ...base, hours: allWeek('09:00', '22:00'), cuisine: '', tier: 2, avg_bill: emptyPrice(),
    meal_types: ['lunch', 'dinner'], vegetarian: false }
}

// Время с сервера приходит как "10:00:00", поле ввода работает с "10:00"
function normalize(d: EntityData): EntityData {
  return { ...d, hours: [...d.hours].sort((a, b) => a.weekday - b.weekday)
    .map((h) => ({ ...h, open: h.open?.slice(0, 5) ?? null, close: h.close?.slice(0, 5) ?? null })) }
}

const slug = (s: string) => {
  const map: Record<string, string> = { а: 'a', б: 'b', в: 'v', г: 'g', д: 'd', е: 'e', ё: 'e', ж: 'zh', з: 'z', и: 'i', й: 'y',
    к: 'k', л: 'l', м: 'm', н: 'n', о: 'o', п: 'p', р: 'r', с: 's', т: 't', у: 'u', ф: 'f', х: 'h', ц: 'ts', ч: 'ch',
    ш: 'sh', щ: 'sch', ъ: '', ы: 'y', ь: '', э: 'e', ю: 'yu', я: 'ya' }
  return s.toLowerCase().split('').map((c) => map[c] ?? c).join('').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 64)
}

export function EntityEditor({ id, newKind, me }: { id?: string; newKind?: string; me: Me }) {
  const qc = useQueryClient()
  const meta = useQuery({ queryKey: ['meta'], queryFn: api.meta, staleTime: Infinity })
  const existing = useQuery({ queryKey: ['entity', id], queryFn: () => api.entity(id!), enabled: !!id })
  const kind = (existing.data?.kind ?? newKind) as Kind
  const [draft, setDraft] = useState<EntityData | null>(null)
  const [saved, setSaved] = useState<EntityOut | null>(null)
  const [errors, setErrors] = useState<FieldError[]>([])
  const [message, setMessage] = useState<{ tone: 'error' | 'ok'; text: string } | null>(null)
  const [extraJson, setExtraJson] = useState('')
  const [idTouched, setIdTouched] = useState(false)

  const current = saved ?? existing.data ?? null

  useEffect(() => {
    if (!draft && (existing.data || newKind)) {
      const d = existing.data ? normalize(existing.data.data) : template(newKind as Kind)
      setDraft(d)
      setExtraJson(JSON.stringify({ reviews: d.reviews }, null, 2))
    }
  }, [existing.data, newKind, draft])

  const dirty = useMemo(() => {
    if (!draft) return false
    if (!current) return true
    return JSON.stringify(draft) !== JSON.stringify(normalize(current.data)) ||
      extraJson !== JSON.stringify({ reviews: current.data.reviews }, null, 2)
  }, [draft, current, extraJson])

  useEffect(() => {
    const warn = (e: BeforeUnloadEvent) => { if (dirty) e.preventDefault() }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])

  const onSaved = (out: EntityOut, text: string) => {
    setSaved(out)
    setDraft(normalize(out.data))
    setExtraJson(JSON.stringify({ reviews: out.data.reviews }, null, 2))
    setErrors([])
    setMessage({ tone: 'ok', text })
    qc.invalidateQueries({ queryKey: ['entities'] })
    qc.invalidateQueries({ queryKey: ['audit'] })
    qc.setQueryData(['entity', out.id], out)
  }
  const onError = (e: unknown) => {
    if (e instanceof ApiError) { setErrors(e.fields); setMessage({ tone: 'error', text: e.message }) }
    else setMessage({ tone: 'error', text: 'Сервер недоступен' })
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const save = useMutation({
    mutationFn: async () => {
      let extra: { reviews?: unknown[] }
      try { extra = JSON.parse(extraJson || '{}') } catch {
        throw new ApiError(422, 'Поле «Отзывы» содержит некорректный JSON')
      }
      const data = { ...draft!, reviews: extra.reviews ?? [] }
      return current ? api.update(current.id, data, current.version) : api.create(kind, data)
    },
    onSuccess: (out) => {
      const created = !current
      onSaved(out, created ? 'Запись создана и уже доступна планировщику' : 'Сохранено. Планировщик использует новую версию.')
      if (created) go(`entity/${out.id}`)
    },
    onError,
  })

  const toggle = useMutation({
    mutationFn: () => api.setActive(current!.id, !current!.active, current!.version),
    onSuccess: (out) => onSaved(out, out.active ? 'Запись возвращена из архива' : 'Запись в архиве: в новые планы не попадёт'),
    onError,
  })

  if (existing.error) return <Notice tone="error">{(existing.error as Error).message}</Notice>
  if (!draft || !meta.data || !kind) return <div className="text-muted">Загрузка…</div>

  const set = <K extends keyof EntityData>(k: K, v: EntityData[K]) => setDraft({ ...draft, [k]: v })
  const err = (...path: string[]) => {
    const e = errors.find((x) => path.every((p, i) => x.loc[i] === p))
    return e?.msg
  }
  const markChecked = (what: string, patch: Partial<EntityData> = {}) =>
    setDraft({ ...draft, ...patch, needs_check: draft.needs_check.filter((n) => n !== what) })
  const pk = PRICE_KEY[kind]
  const price = (draft[pk] as Price | undefined) ?? emptyPrice()

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <button onClick={() => go('catalog')} className="mb-1 inline-flex items-center gap-1 text-sm font-medium text-volga hover:underline">
            <ArrowLeft className="size-4" /> К каталогу
          </button>
          <h1 className="truncate text-2xl font-bold">{draft.title || (current ? current.id : `Новая запись: ${KIND_LABEL[kind].toLowerCase()}`)}</h1>
          {current && (
            <p className="text-sm text-muted">
              {KIND_LABEL[kind]} · версия {current.version} · изменено {fmtDateTime(current.updated_at)} ({current.updated_by ?? '—'})
              {!current.active && <> · <Badge>архив</Badge></>}
            </p>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          {current && me.role === 'admin' && (
            <Button variant={current.active ? 'danger' : 'soft'} onClick={() => toggle.mutate()} disabled={toggle.isPending || dirty}
              title={dirty ? 'Сначала сохраните изменения' : undefined}>
              {current.active ? <><Archive className="size-4" /> В архив</> : <><ArchiveRestore className="size-4" /> Вернуть</>}
            </Button>
          )}
          <Button variant="primary" onClick={() => save.mutate()} disabled={save.isPending || !dirty}>
            <Save className="size-4" /> {save.isPending ? 'Сохраняем…' : current ? 'Сохранить' : 'Создать'}
          </Button>
        </div>
      </div>

      {message && <Notice tone={message.tone}>{message.text}</Notice>}
      {errors.length > 0 && (
        <Notice tone="error">
          <ul className="list-disc pl-5">
            {errors.map((e, i) => <li key={i}><b>{fieldPath(e.loc)}</b>: {e.msg}</li>)}
          </ul>
        </Notice>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <div className="min-w-0 space-y-4">
          <Card title="Основное">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <Field label="Название" error={err('title')} className="sm:col-span-2">
                <Input value={draft.title} maxLength={200} onChange={(e) => {
                  const title = e.target.value
                  setDraft({ ...draft, title, id: !current && !idTouched ? slug(title) : draft.id })
                }} />
              </Field>
              <Field label="Идентификатор (латиница)" error={err('id')}
                hint={current ? 'Не меняется: на него ссылаются сохранённые планы' : 'Используется в ссылках, потом не меняется'}>
                <Input value={draft.id} disabled={!!current} maxLength={64} className="font-mono"
                  onChange={(e) => { setIdTouched(true); set('id', e.target.value.toLowerCase()) }} />
              </Field>
              <Field label="Район" error={err('zone')}>
                <Select value={draft.zone} onChange={(e) => set('zone', e.target.value)}>
                  {meta.data.zones.map((z) => <option key={z.value} value={z.value}>{z.title}</option>)}
                </Select>
              </Field>
              <KindFields kind={kind} draft={draft} set={set} setDraftFields={(patch) => setDraft({ ...draft, ...patch })} meta={meta.data} err={err} />
              <Field label="Рейтинг (0–5)" error={err('rating')}>
                <Input type="number" step="0.05" min={0} max={5} value={draft.rating} onChange={(e) => set('rating', Number(e.target.value))} />
              </Field>
              <Field label="Описание" error={err('description')} className="sm:col-span-2">
                <Textarea rows={5} maxLength={4000} value={draft.description} onChange={(e) => set('description', e.target.value)} />
              </Field>
              <Field label="Совет туристу" error={err('tip')} className="sm:col-span-2" hint="Показывается в плане рядом с местом">
                <Input value={draft.tip ?? ''} maxLength={500} onChange={(e) => set('tip', e.target.value || null)} />
              </Field>
              <Check label="Доступно для маломобильных" checked={draft.accessible} onChange={(v) => set('accessible', v)} />
            </div>
          </Card>

          <Card title={FIELD_LABEL[pk]} actions={
            <Button variant="soft" onClick={() => markChecked('цена', { [pk]: { ...price, verified: true, checked_at: today() } })}>
              <CheckCheck className="size-4" /> Цена проверена сегодня
            </Button>
          }>
            <PriceEditor value={price} onChange={(p) => set(pk, p)} err={(...p) => err(pk, ...p)} reduced={kind === 'place'} />
          </Card>

          <Card title="Часы работы" actions={
            <Button variant="soft" onClick={() => markChecked('часы')}><CheckCheck className="size-4" /> Часы проверены</Button>
          }>
            <HoursEditor value={draft.hours} onChange={(h) => set('hours', h)} error={err('hours')} />
          </Card>

          <Card title="Фото">
            <PhotoEditor value={draft.photos} onChange={(p) => set('photos', p)} error={err('photos')} />
          </Card>

          <Card title="Ссылки для оформления">
            <LinksEditor value={draft.links ?? []} onChange={(l) => set('links', l)} error={err('links')} />
          </Card>

          <Card title="Отзывы (JSON)">
            <p className="mb-2 text-xs text-muted">
              Отзывы: rating 1–5, text, created_at, source («own», «partner_api» или «demo»). Отзывы с чужих сайтов
              копировать нельзя.
            </p>
            <Textarea rows={5} className="font-mono text-xs" value={extraJson} onChange={(e) => setExtraJson(e.target.value)} spellCheck={false} />
          </Card>
        </div>

        <div className="min-w-0 space-y-4">
          <Card title="Проверка данных">
            <div className="space-y-3">
              <Check label="Запись-заглушка (вымышленные данные)" checked={draft.demo} onChange={(v) => set('demo', v)} />
              <div>
                <div className="mb-1 text-xs font-semibold uppercase tracking-wide text-muted">Ещё не проверено</div>
                <div className="flex flex-wrap gap-2">
                  {meta.data.needs_check.map((n) => (
                    <label key={n} className={`cursor-pointer rounded-full border px-3 py-1 text-sm ${draft.needs_check.includes(n)
                      ? 'border-amber-300 bg-amber-50 text-amber-800' : 'border-line text-muted'}`}>
                      <input type="checkbox" className="sr-only" checked={draft.needs_check.includes(n)}
                        onChange={(e) => set('needs_check', e.target.checked ? [...draft.needs_check, n] : draft.needs_check.filter((x) => x !== n))} />
                      {n}
                    </label>
                  ))}
                </div>
              </div>
              <Field label="Источники (по одному URL в строке)" error={err('sources')}>
                <Textarea rows={3} className="text-xs" value={draft.sources.join('\n')}
                  onChange={(e) => set('sources', e.target.value.split('\n').map((s) => s.trim()).filter(Boolean))} />
              </Field>
            </div>
          </Card>

          <Card title="Адрес и точка на карте" actions={
            <Button variant="soft" onClick={() => markChecked('координаты')}><CheckCheck className="size-4" /> Точка проверена</Button>
          }>
            <div className="space-y-3">
              <Field label="Адрес" error={err('address')}>
                <Input value={draft.address} maxLength={300} onChange={(e) => set('address', e.target.value)} />
              </Field>
              <div className="grid grid-cols-2 gap-3">
                <Field label="Широта" error={err('lat')}>
                  <Input type="number" step="0.000001" value={draft.lat} onChange={(e) => set('lat', Number(e.target.value))} />
                </Field>
                <Field label="Долгота" error={err('lon')}>
                  <Input type="number" step="0.000001" value={draft.lon} onChange={(e) => set('lon', Number(e.target.value))} />
                </Field>
              </div>
              <PointPicker lat={draft.lat} lon={draft.lon} onPick={(lat, lon) => setDraft((d) => d && { ...d, lat, lon })} />
            </div>
          </Card>

          {current && (
            <Card title="История правок" actions={<History className="size-4 text-muted" />}>
              <AuditList me={me} entityId={current.id} compact />
            </Card>
          )}
        </div>
      </div>
    </div>
  )
}

const LINK_KINDS: { value: LinkData['kind']; label: string }[] = [
  { value: 'book', label: 'Бронирование' }, { value: 'tickets', label: 'Билеты' },
  { value: 'site', label: 'Сайт' }, { value: 'menu', label: 'Меню' },
]

function LinksEditor({ value, onChange, error }: { value: LinkData[]; onChange: (l: LinkData[]) => void; error?: string }) {
  const upd = (i: number, patch: Partial<LinkData>) => onChange(value.map((l, j) => (j === i ? { ...l, ...patch } : l)))
  return (
    <div className="space-y-3">
      <p className="text-xs text-muted">
        Туристы увидят кнопки «Забронировать», «Купить билеты», «Сайт» или «Меню» в плане и в блоке «Оформите поездку».
        Только адреса https://. Для Островка достаточно ссылки на страницу отеля: даты и гостей сайт подставит сам.
      </p>
      {value.map((l, i) => (
        <div key={i} className="grid gap-2 rounded-xl border border-line p-3 sm:grid-cols-[150px_1fr_2fr_auto] sm:items-end">
          <Field label="Тип">
            <Select value={l.kind} onChange={(e) => upd(i, { kind: e.target.value as LinkData['kind'] })}>
              {LINK_KINDS.map((k) => <option key={k.value} value={k.value}>{k.label}</option>)}
            </Select>
          </Field>
          <Field label="Сервис"><Input value={l.title} maxLength={60} placeholder="Спутник8" onChange={(e) => upd(i, { title: e.target.value })} /></Field>
          <Field label="Адрес"><Input value={l.url} maxLength={500} placeholder="https://" onChange={(e) => upd(i, { url: e.target.value.trim() })} /></Field>
          <Button variant="soft" onClick={() => onChange(value.filter((_, j) => j !== i))}>Убрать</Button>
        </div>
      ))}
      {value.length < 6 && (
        <Button variant="soft" onClick={() => onChange([...value, { kind: 'book', title: '', url: 'https://' }])}>Добавить ссылку</Button>
      )}
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    </div>
  )
}

function PhotoEditor({ value, onChange, error }: { value: PhotoData[]; onChange: (p: PhotoData[]) => void; error?: string }) {
  const [busy, setBusy] = useState(false)
  const [upErr, setUpErr] = useState<string | null>(null)
  const upd = (i: number, patch: Partial<PhotoData>) => onChange(value.map((p, j) => (j === i ? { ...p, ...patch } : p)))
  const upload = async (files: FileList | null) => {
    if (!files?.length) return
    setBusy(true); setUpErr(null)
    try {
      const added: PhotoData[] = []
      for (const f of Array.from(files).slice(0, 8 - value.length)) {
        const r = await api.uploadPhoto(f)
        added.push({ url: r.url, author: '', license: '', source: null })
      }
      onChange([...value, ...added])
    } catch (e) {
      setUpErr(e instanceof ApiError ? e.message : 'Не удалось загрузить фото')
    } finally { setBusy(false) }
  }
  return (
    <div className="space-y-3">
      <p className="text-xs text-muted">
        Первое фото главное: оно на карточке места и в плане. Укажите автора и лицензию: своё фото, разрешение владельца
        или свободная лицензия (CC BY, CC BY-SA). При загрузке удаляются координаты съёмки и данные камеры.
      </p>
      {value.map((p, i) => (
        <div key={p.url + i} className="flex flex-wrap gap-3 rounded-xl border border-line p-3">
          <img src={p.url} alt="" className="h-24 w-36 shrink-0 rounded-lg object-cover" />
          <div className="grid min-w-0 flex-1 gap-2 sm:grid-cols-2">
            <Field label="Автор"><Input value={p.author} maxLength={200} onChange={(e) => upd(i, { author: e.target.value })} /></Field>
            <Field label="Лицензия" hint="Например: CC BY-SA 4.0 или «собственное фото»">
              <Input value={p.license} maxLength={100} onChange={(e) => upd(i, { license: e.target.value })} />
            </Field>
            <Field label="Страница фото (https://…)" className="sm:col-span-2">
              <Input value={p.source ?? ''} maxLength={500} onChange={(e) => upd(i, { source: e.target.value || null })} />
            </Field>
          </div>
          <div className="flex flex-col gap-2">
            {i > 0 && <Button variant="soft" onClick={() => onChange([p, ...value.filter((_, j) => j !== i)])}>Сделать главным</Button>}
            <Button variant="soft" onClick={() => onChange(value.filter((_, j) => j !== i))}>Убрать</Button>
          </div>
        </div>
      ))}
      {value.length < 8 && (
        <label className="inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-xl border border-dashed border-line px-4 text-sm font-semibold hover:border-ink/40">
          <input type="file" accept="image/jpeg,image/png,image/webp" multiple className="sr-only" disabled={busy}
            onChange={(e) => { void upload(e.target.files); e.target.value = '' }} />
          {busy ? 'Загружаю…' : 'Загрузить фото (JPEG, PNG, WebP до 8 МБ)'}
        </label>
      )}
      {(upErr || error) && <p role="alert" className="text-sm text-red-700">{upErr ?? error}</p>}
    </div>
  )
}

function Check({ label, checked, onChange }: { label: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="flex items-center gap-2 text-sm">
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} /> {label}
    </label>
  )
}

function Chips({ options, value, onChange, label }: {
  options: string[]; value: string[]; onChange: (v: string[]) => void; label: (v: string) => string
}) {
  return (
    <div className="flex flex-wrap gap-2">
      {options.map((o) => (
        <label key={o} className={`cursor-pointer rounded-full border px-3 py-1 text-sm ${value.includes(o)
          ? 'border-volga bg-volga-soft text-volga-dark' : 'border-line text-muted'}`}>
          <input type="checkbox" className="sr-only" checked={value.includes(o)}
            onChange={(e) => onChange(e.target.checked ? [...value, o] : value.filter((x) => x !== o))} />
          {label(o)}
        </label>
      ))}
    </div>
  )
}

type Setter = <K extends keyof EntityData>(k: K, v: EntityData[K]) => void
const MONTHS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]
const MONTHS_SHORT = ['янв', 'фев', 'мар', 'апр', 'май', 'июн', 'июл', 'авг', 'сен', 'окт', 'ноя', 'дек']
type ErrFn = (...path: string[]) => string | undefined

function KindFields({ kind, draft, set, setDraftFields, meta, err }: {
  kind: Kind; draft: EntityData; set: Setter; setDraftFields: (patch: Partial<EntityData>) => void; meta: Meta; err: ErrFn
}): ReactNode {
  if (kind === 'place') return (
    <>
      <Field label="Категория" error={err('category')}>
        <Select value={draft.category} onChange={(e) => set('category', e.target.value)}>
          {meta.place_categories.map((c) => <option key={c} value={c}>{CATEGORY_LABEL[c] ?? c}</option>)}
        </Select>
      </Field>
      <Field label="Длительность визита, мин" error={err('duration_min')}>
        <Input type="number" min={1} max={600} value={draft.duration_min} onChange={(e) => set('duration_min', Number(e.target.value))} />
      </Field>
      <Field label="Интересы" error={err('interests')} className="sm:col-span-2">
        <Chips options={meta.interests} value={draft.interests ?? []} onChange={(v) => set('interests', v)} label={(v) => INTEREST_LABEL[v] ?? v} />
      </Field>
      <Field label="Цена указана" error={err('price_per')}>
        <Select value={draft.price_per ?? 'person'} onChange={(e) => {
          const v = e.target.value as 'person' | 'group'
          setDraftFields({ price_per: v, group_max: v === 'group' ? (draft.group_max ?? 10) : null })
        }}>
          <option value="person">за человека (билет)</option>
          <option value="group">за группу (экскурсия с гидом)</option>
        </Select>
      </Field>
      {draft.price_per === 'group' && (
        <Field label="Человек в группе, до" error={err('group_max')} hint="Большая компания возьмёт несколько групп">
          <Input type="number" min={1} max={50} value={draft.group_max ?? 10} onChange={(e) => set('group_max', Number(e.target.value))} />
        </Field>
      )}
      <Field label="Время суток" error={err('slot')} hint="Вечернее событие начинается ровно во время открытия, после дневной программы">
        <Select value={draft.slot ?? 'day'} onChange={(e) => set('slot', e.target.value as 'day' | 'evening')}>
          <option value="day">днём</option>
          <option value="evening">вечером (спектакль, концерт)</option>
        </Select>
      </Field>
      <Field label="Сезон" error={err('months')} className="sm:col-span-2" hint="Не отмечено ничего — работает круглый год">
        <Chips options={MONTHS.map(String)} value={(draft.months ?? []).map(String)}
          onChange={(v) => set('months', v.map(Number).sort((a, b) => a - b))} label={(v) => MONTHS_SHORT[Number(v) - 1]} />
      </Field>
    </>
  )
  if (kind === 'hotel') return (
    <>
      <Field label="Категория" error={err('category')}>
        <Select value={draft.category} onChange={(e) => set('category', e.target.value)}>
          {meta.hotel_categories.map((c) => <option key={c} value={c}>{CATEGORY_LABEL[c] ?? c}</option>)}
        </Select>
      </Field>
      <Field label="Мест в номере" error={err('room_capacity')}>
        <Input type="number" min={1} max={6} value={draft.room_capacity} onChange={(e) => set('room_capacity', Number(e.target.value))} />
      </Field>
      <Field label="Ссылка на бронирование" error={err('affiliate_url')} className="sm:col-span-2">
        <Input value={draft.affiliate_url ?? ''} onChange={(e) => set('affiliate_url', e.target.value || null)} placeholder="https://" />
      </Field>
      <Check label="Завтрак включён в цену" checked={!!draft.breakfast_included} onChange={(v) => set('breakfast_included', v)} />
    </>
  )
  return (
    <>
      <Field label="Кухня" error={err('cuisine')}>
        <Input value={draft.cuisine ?? ''} maxLength={100} onChange={(e) => set('cuisine', e.target.value)} />
      </Field>
      <Field label="Уровень" error={err('tier')}>
        <Select value={draft.tier} onChange={(e) => set('tier', Number(e.target.value))}>
          {meta.tiers.map((t) => <option key={t} value={t}>{TIER_LABEL[t] ?? t}</option>)}
        </Select>
      </Field>
      <Field label="Приёмы пищи" error={err('meal_types')} className="sm:col-span-2">
        <Chips options={meta.meal_types} value={draft.meal_types ?? []} onChange={(v) => set('meal_types', v)} label={(v) => MEAL_LABEL[v] ?? v} />
      </Field>
      <Check label="Есть вегетарианское меню" checked={!!draft.vegetarian} onChange={(v) => set('vegetarian', v)} />
    </>
  )
}

function PriceEditor({ value, onChange, err, reduced }: {
  value: Price; onChange: (p: Price) => void; err: ErrFn; reduced: boolean
}) {
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
      <Field label={reduced ? 'Взрослый, ₽' : 'Цена, ₽'} error={err('adult_rub')}>
        <Input type="number" min={0} max={100000} value={value.adult_rub} onChange={(e) => onChange({ ...value, adult_rub: Number(e.target.value) })} />
      </Field>
      {reduced && (
        <Field label="Детский или льготный, ₽" error={err('reduced_rub')} hint="Пусто, если льгот нет">
          <Input type="number" min={0} max={100000} value={value.reduced_rub ?? ''}
            onChange={(e) => onChange({ ...value, reduced_rub: e.target.value === '' ? null : Number(e.target.value) })} />
        </Field>
      )}
      <Field label="Дата проверки" error={err('checked_at')}>
        <Input type="date" value={value.checked_at ?? ''} onChange={(e) => onChange({ ...value, checked_at: e.target.value || null })} />
      </Field>
      <Field label="Где проверено (URL)" error={err('source_url')}>
        <Input value={value.source_url ?? ''} placeholder="https://" onChange={(e) => onChange({ ...value, source_url: e.target.value || null })} />
      </Field>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={value.verified} onChange={(e) => onChange({ ...value, verified: e.target.checked })} />
        Цена подтверждена официальным источником
      </label>
    </div>
  )
}

function HoursEditor({ value, onChange, error }: { value: Hours[]; onChange: (h: Hours[]) => void; error?: string }) {
  const byDay = WEEKDAYS.map((_, wd) => value.find((h) => h.weekday === wd) ?? { weekday: wd, open: null, close: null })
  const update = (wd: number, patch: Partial<Hours>) => onChange(byDay.map((h) => (h.weekday === wd ? { ...h, ...patch } : h)))
  return (
    <div className="space-y-2">
      {byDay.map((h) => {
        const closed = h.open === null
        return (
          <div key={h.weekday} className="grid grid-cols-[2.5rem_1fr_1fr_auto] items-center gap-2">
            <span className="text-sm font-semibold">{WEEKDAYS[h.weekday]}</span>
            <Input type="time" value={h.open ?? ''} disabled={closed} aria-label={`${WEEKDAYS[h.weekday]}: открытие`}
              onChange={(e) => update(h.weekday, { open: e.target.value || null })} />
            <Input type="time" value={h.close ?? ''} disabled={closed} aria-label={`${WEEKDAYS[h.weekday]}: закрытие`}
              onChange={(e) => update(h.weekday, { close: e.target.value || null })} />
            <label className="flex items-center gap-1 text-xs text-muted">
              <input type="checkbox" checked={closed}
                onChange={(e) => update(h.weekday, e.target.checked ? { open: null, close: null } : { open: '10:00', close: '18:00' })} />
              выходной
            </label>
          </div>
        )
      })}
      <Button variant="ghost" onClick={() => onChange(byDay.map((h) => ({ ...h, open: byDay[0].open, close: byDay[0].close })))}>
        Как в понедельник на всю неделю
      </Button>
      {error && <div className="text-xs font-medium text-red-600">{error}</div>}
    </div>
  )
}
