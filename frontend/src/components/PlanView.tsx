import {
  AlertTriangle, ArrowRightLeft, BedDouble, Building2, Check, Clock, Drama, Footprints, Landmark, Link2, Lock, PenLine, Plane,
  Printer, Repeat, Route, Ticket, Trash2, Trees, Utensils, ExternalLink, type LucideIcon,
} from 'lucide-react'
import { useState } from 'react'
import { api } from '../api'
import type { CatalogSummary, PlanningResult, ScheduleItem, TripPlan } from '../api'
import { EXTERNAL, LINK_ACTION, withTrip } from '../booking'
import { photoOf, useCatalog } from '../catalog'
import {
  BANK_LABEL, CATEGORY_LABEL, fmtDate, INTERESTS, MEAL_LABEL, plural, rub, STRATEGY_HINT,
} from '../format'
import { useApp } from '../store'
import { BookingPanel } from './BookingPanel'
import { BudgetBar } from './BudgetBar'
import { HOTEL_LABEL, HotelDialog } from './HotelDialog'
import { MapView } from './MapView'
import { PlaceModal } from './PlaceModal'
import { SwapDialog } from './SwapDialog'

const TAG_STYLE: Record<string, { bg: string; fg: string }> = {
  museum: { bg: '#FFEDD5', fg: '#9A3412' },
  architecture: { bg: '#FEF3C7', fg: '#92400E' },
  monument: { bg: '#FEF3C7', fg: '#92400E' },
  nature: { bg: '#DCFCE7', fg: '#166534' },
  aviation: { bg: '#E0E7FF', fg: '#3730A3' },
  excursion: { bg: '#CFFAFE', fg: '#155E75' },
  theatre: { bg: '#F3E8FF', fg: '#6B21A8' },
  restaurant: { bg: '#FFE4E9', fg: '#9F1239' },
}

const PLACEHOLDER_ICON: Record<string, LucideIcon> = {
  museum: Landmark, monument: Landmark, architecture: Building2, nature: Trees, aviation: Plane,
  excursion: Route, theatre: Drama, restaurant: Utensils,
}

function dateRange(a: string, b: string) {
  const da = new Date(a + 'T12:00:00')
  const db = new Date(b + 'T12:00:00')
  const month = (d: Date) => d.toLocaleDateString('ru-RU', { month: 'long', day: 'numeric' }).split(' ')[1]
  if (a === b) return da.toLocaleDateString('ru-RU', { day: 'numeric', month: 'long' })
  if (da.getMonth() === db.getMonth()) return `${da.getDate()}–${db.getDate()} ${month(db)}`
  return `${da.toLocaleDateString('ru-RU', { day: 'numeric', month: 'long' })} – ${db.toLocaleDateString('ru-RU', { day: 'numeric', month: 'long' })}`
}

function TripSummary({ result, onEdit }: { result: PlanningResult; onEdit: () => void }) {
  const canBook = result.plans.length > 0
  const r = result.request
  const people = [`${r.adults} ${plural(r.adults, 'взрослый', 'взрослых', 'взрослых')}`]
  if (r.children) people.push(`${r.children} ${plural(r.children, 'ребёнок', 'ребёнка', 'детей')}`)
  const interests = r.interests.map((k) => INTERESTS.find((i) => i.key === k)?.label.toLowerCase()).filter(Boolean)
  const parts = [dateRange(r.date_from, r.date_to), people.join(' и '), rub(r.budget_rub), ...(interests.length ? [interests.join(', ')] : [])]
  return (
    <section className="flex flex-wrap items-center justify-between gap-4 rounded-[22px] bg-navy px-5 py-4 text-white sm:px-6">
      <div className="min-w-0">
        <p className="text-[13px] font-semibold text-[#B0B0B0]">Ваша поездка</p>
        <ul className="mt-2 flex flex-wrap gap-2 text-[15px] font-bold sm:text-base">
          {parts.map((p, i) => <li key={i} className="rounded-full bg-white/10 px-3 py-1">{p}</li>)}
        </ul>
      </div>
      <div className="no-print flex flex-wrap gap-2">
        <button type="button" onClick={onEdit}
          className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-white/30 bg-white/10 px-4 font-bold hover:bg-white/20">
          <PenLine className="size-4" /> Изменить
        </button>
        {canBook && <button type="button"
          onClick={() => document.getElementById('booking')?.scrollIntoView({ behavior: 'smooth', block: 'start' })}
          className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-sun px-4 font-extrabold text-ink hover:bg-sun-dark">
          <Ticket className="size-4" /> Забронировать
        </button>}
      </div>
    </section>
  )
}

function HotelCard({ plan, onOpen, onChange, bookUrl }: {
  plan: TripPlan; onOpen: (id: string) => void; onChange: () => void; bookUrl: string | null
}) {
  if (!plan.hotel) {
    return (
      <div className="rounded-[20px] border border-line bg-card p-5 text-sm text-muted">
        Поездка без ночёвки: жильё не нужно.
      </div>
    )
  }
  const h = plan.hotel
  return (
    <section aria-label="Жильё" className="rounded-[20px] border border-line bg-card p-5">
      <button onClick={() => onOpen(h.hotel_id)} className="flex w-full items-center gap-4 text-left">
        <span className="grid size-13 shrink-0 place-items-center rounded-[14px] bg-[#EDE9FE] text-[#6D28D9]">
          <BedDouble className="size-6" />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-xs font-semibold text-muted">{HOTEL_LABEL[h.category] ?? 'Жильё'}</span>
          <span className="block font-extrabold hover:text-volga">{h.title}</span>
          <span className="block text-[13px] text-muted">
            {h.nights} {plural(h.nights, 'ночь', 'ночи', 'ночей')}
            {h.rooms > 1 ? ` · ${h.rooms} ${plural(h.rooms, 'номер', 'номера', 'номеров')}` : ''} · {rub(h.cost_per_night_rub)} за ночь
          </span>
        </span>
        <span className="shrink-0 text-right font-extrabold tabular-nums">{rub(h.cost_total_rub)}</span>
      </button>
      {bookUrl && (
        <a href={bookUrl} {...EXTERNAL}
          className="no-print mt-4 flex min-h-11 w-full items-center justify-center gap-2 rounded-xl bg-sun font-extrabold text-ink hover:bg-sun-dark">
          Забронировать на Островке <ExternalLink className="size-4" aria-hidden />
        </a>
      )}
      <button onClick={onChange}
        className="no-print mt-2.5 flex min-h-11 w-full items-center justify-center gap-2 rounded-xl border-[1.5px] border-[#6D28D9] font-bold text-[#6D28D9] hover:bg-[#F5F3FF]">
        <ArrowRightLeft className="size-4" /> Другие варианты жилья
      </button>
    </section>
  )
}

/** Приезд и отъезд: тонкая строка без цены и кнопок, чтобы было видно рамки дня. */
function TransferItem({ item }: { item: ScheduleItem }) {
  const arrive = item.title.startsWith('Приезд')
  return (
    <li className="flex gap-3 sm:gap-4">
      <div className="flex w-12 shrink-0 flex-col items-center gap-1.5 pt-2.5 sm:w-14">
        <span className="text-[15px] font-extrabold tabular-nums">{item.start}</span>
        {!arrive && <span className="text-xs text-muted tabular-nums">{item.end}</span>}
        {arrive && <span className="w-0.5 flex-1 rounded bg-[#D4D4D4]" aria-hidden />}
      </div>
      <div className="flex min-w-0 flex-1 items-center gap-3 rounded-[18px] border border-dashed border-[#D4D4D4] bg-bg px-3 py-2.5">
        <span className="grid size-9 shrink-0 place-items-center rounded-full bg-white text-volga">
          <Clock className="size-4" />
        </span>
        <div className="min-w-0">
          <span className="inline-block rounded-full bg-[#E6E6E6] px-2.5 py-0.5 text-xs font-bold text-[#333333]">
            {arrive ? 'Приезд' : 'Отъезд'}
          </span>
          <p className="mt-0.5 font-bold leading-snug">{item.title}</p>
          {item.note && <p className="text-[13px] text-muted">{item.note}</p>}
        </div>
      </div>
    </li>
  )
}

/** «10:00–21:30 · 4 места»: рамки дня без приезда и отъезда. */
function dayFrame(items: ScheduleItem[]) {
  const real = items.filter((x) => x.type !== 'transfer')
  if (!real.length) return 'свободный день'
  const places = real.filter((x) => x.type === 'place').length
  const what = places ? `${places} ${plural(places, 'место', 'места', 'мест')}` : 'без экскурсий'
  return `${real[0].start}–${real[real.length - 1].end} · ${what}`
}

function TimelineItem({ item, cat, onOpen, onSwap }: {
  item: ScheduleItem; cat: CatalogSummary; onOpen: () => void; onSwap: () => void
}) {
  const isMeal = item.type === 'restaurant'
  const key = isMeal ? 'restaurant' : item.category ?? 'museum'
  const tag = TAG_STYLE[key] ?? TAG_STYLE.museum
  const photo = photoOf(cat, item.entity_id)
  const Icon = PLACEHOLDER_ICON[key] ?? Landmark
  const cost = item.cost_rub === 0 ? 'Бесплатно' : rub(item.cost_rub)
  const swap = item.entity_id && (
    <button onClick={onSwap}
      className="no-print inline-flex min-h-9 items-center gap-1.5 rounded-[10px] border border-[#D4D4D4] px-3 text-[13px] font-semibold text-[#2E2E2E] hover:border-volga hover:text-volga">
      <Repeat className="size-3.5" /> Заменить
    </button>
  )
  const label = isMeal && item.meal ? MEAL_LABEL[item.meal] : CATEGORY_LABEL[key] ?? 'Место'
  const link = !isMeal ? cat.entities[item.entity_id ?? '']?.links.find((l) => l.kind === 'book' || l.kind === 'tickets') : undefined
  const book = link && (
    <a href={link.url} {...EXTERNAL}
      aria-label={`${LINK_ACTION[link.kind]}: ${item.title} на сайте ${link.title} (откроется в новой вкладке)`}
      className="no-print inline-flex min-h-9 items-center gap-1.5 rounded-[10px] bg-sun px-3 text-[13px] font-extrabold text-ink hover:bg-sun-dark">
      {LINK_ACTION[link.kind]} <ExternalLink className="size-3.5" aria-hidden />
    </a>
  )
  return (
    <li className="print-break flex gap-3 sm:gap-4">
      <div className="flex w-12 shrink-0 flex-col items-center gap-1.5 pt-3.5 sm:w-14">
        <span className="text-[15px] font-extrabold tabular-nums">{item.start}</span>
        <span className="text-xs text-muted tabular-nums">{item.end}</span>
        <span className="w-0.5 flex-1 rounded bg-[#D4D4D4]" aria-hidden />
      </div>
      <article className="flex min-w-0 flex-1 items-start gap-3 rounded-[18px] border border-line bg-card p-3 sm:items-center sm:gap-4">
        <button type="button" onClick={onOpen} disabled={!item.entity_id} tabIndex={-1} aria-hidden
          className="size-20 shrink-0 overflow-hidden rounded-xl sm:h-[86px] sm:w-[120px]">
          {photo ? (
            <img src={photo.url} alt="" loading="lazy" className="size-full object-cover" />
          ) : (
            <span className="grid size-full place-items-center" style={{ background: tag.bg, color: tag.fg }}>
              <Icon className="size-7" />
            </span>
          )}
        </button>
        <div className="min-w-0 flex-1">
          <span className="inline-block rounded-full px-2.5 py-0.5 text-xs font-bold" style={{ background: tag.bg, color: tag.fg }}>
            {label}
          </span>
          <button onClick={onOpen} disabled={!item.entity_id} className="mt-1 block text-left">
            <span className="block text-base leading-snug font-extrabold hover:text-volga sm:text-[17px]">{item.title}</span>
          </button>
          {item.travel_min > 3 && (
            <p className="mt-0.5 flex items-center gap-1 text-[13px] text-muted">
              <Footprints className="size-3.5" /> в пути ~{item.travel_min} мин
            </p>
          )}
          {item.note && <p className="mt-0.5 text-[13px] text-muted">{item.note}</p>}
          <div className="mt-2 flex flex-wrap items-center justify-between gap-2 sm:hidden">
            <span className="font-extrabold tabular-nums">{cost}</span>
            <span className="flex flex-wrap gap-2">{book}{swap}</span>
          </div>
        </div>
        <div className="hidden shrink-0 flex-col items-end gap-2 sm:flex">
          <span className="text-[17px] font-extrabold whitespace-nowrap tabular-nums">{cost}</span>
          <span className="flex gap-2">{book}{swap}</span>
        </div>
      </article>
    </li>
  )
}

export function PlanView({ onBack }: { onBack: () => void }) {
  const { result, selectedPlan, selectPlan, selectedDay, selectDay, token, reset } = useApp()
  const { data: cat } = useCatalog()
  const [openId, setOpenId] = useState<string | null>(null)
  const [swapAt, setSwapAt] = useState<{ index: number; item: ScheduleItem } | null>(null)
  const [copied, setCopied] = useState(false)
  const [hotelOpen, setHotelOpen] = useState(false)
  if (!result) return null

  const plan = result.plans.find((p) => p.plan_id === selectedPlan) ?? result.plans[0]
  const day = plan?.days.find((d) => d.day_number === selectedDay) ?? plan?.days[0]
  const strategies = [...new Set(result.plans.map((p) => p.strategy))]
  const siblings = plan ? result.plans.filter((p) => p.strategy === plan.strategy) : []

  const removePlan = async () => {
    if (!token || !window.confirm('Удалить план с сервера? Ссылка перестанет работать.')) return
    try {
      await api.deletePlans(token)
    } finally {
      // Сначала уходим со страницы плана, потом очищаем состояние: иначе приложение
      // попытается заново загрузить только что удалённый план
      const done = () => { window.removeEventListener('hashchange', done); reset() }
      window.addEventListener('hashchange', done)
      window.location.hash = '#/'
    }
  }

  const share = async () => {
    try {
      await navigator.clipboard.writeText(window.location.href)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch { /* буфер обмена недоступен */ }
  }

  // Миниатюра маршрута: первое место с фото
  const thumbOf = (p: TripPlan) => {
    for (const d of p.days) for (const it of d.items) {
      const ph = it.type === 'place' ? photoOf(cat, it.entity_id) : null
      if (ph) return ph.url
    }
    return null
  }

  return (
    <div className="space-y-6">
      {plan && (
        <div className="no-print grid grid-cols-3 gap-2 sm:flex sm:justify-end">
          <button onClick={share} className="inline-flex min-h-11 items-center justify-center gap-2 rounded-xl border border-[#D4D4D4] bg-card px-3 text-sm sm:px-4 sm:text-[15px] font-semibold text-[#2E2E2E] hover:border-volga">
            {copied ? <Check className="size-4 text-nature" /> : <Link2 className="size-4" />}
            {copied ? 'Скопировано' : 'Поделиться'}
          </button>
          <button onClick={() => window.print()} className="inline-flex min-h-11 items-center justify-center gap-2 rounded-xl border border-[#D4D4D4] bg-card px-3 text-sm sm:px-4 sm:text-[15px] font-semibold text-[#2E2E2E] hover:border-volga">
            <Printer className="size-4" /> PDF
          </button>
          <button onClick={removePlan} aria-label="Удалить план с сервера"
            className="inline-flex min-h-11 items-center justify-center gap-2 rounded-xl border border-[#D4D4D4] bg-card px-3 text-sm sm:px-4 sm:text-[15px] font-semibold text-muted hover:border-red-300 hover:text-red-700">
            <Trash2 className="size-4" /> Удалить
          </button>
        </div>
      )}

      <TripSummary result={result} onEdit={onBack} />

      {result.deficit && (
        <section role="alert" className="rounded-3xl border border-amber-200 bg-amber-50 p-5 sm:p-6">
          <h2 className="flex items-center gap-2 text-lg font-bold text-amber-900">
            <AlertTriangle className="size-5" /> Бюджета не хватает
          </h2>
          <p className="mt-2 text-amber-900">{result.deficit.message}</p>
          <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-amber-900">
            {result.deficit.suggestions.map((s) => <li key={s}>{s}</li>)}
          </ul>
        </section>
      )}

      {plan && day && (
        <>
          {/* Варианты бюджета */}
          <div role="tablist" aria-label="Варианты поездки" className="grid gap-4 md:grid-cols-3">
            {strategies.map((k) => {
              const variants = result.plans.filter((x) => x.strategy === k)
              const p = variants.find((x) => x.plan_id === plan.plan_id) ?? variants[0]
              const active = k === plan.strategy
              return (
                <button key={k} role="tab" aria-selected={active} onClick={() => selectPlan(p.plan_id)}
                  className={`flex flex-col gap-1.5 rounded-[20px] p-5 text-left transition ${
                    active ? 'bg-volga text-white shadow-[0_0_0_4px_#FFD166,0_14px_30px_rgb(200_16_46/0.35)]'
                      : 'border border-line bg-card hover:border-volga'}`}>
                  <span className="flex items-center justify-between gap-2">
                    <span className="text-lg font-extrabold">{p.title}</span>
                    {active ? (
                      <span className="rounded-full bg-sun px-2.5 py-0.5 text-xs font-extrabold text-ink">Выбран</span>
                    ) : variants.length > 1 && (
                      <span className="text-[13px] text-muted">
                        {variants.length} {plural(variants.length, 'маршрут', 'маршрута', 'маршрутов')}
                      </span>
                    )}
                  </span>
                  <span className={`text-sm ${active ? 'text-[#FFE1E5]' : 'text-muted'}`}>{STRATEGY_HINT[p.strategy]}</span>
                  <span className="mt-1 text-3xl font-extrabold tabular-nums">{rub(p.total_rub)}</span>
                  <span className={`text-sm font-bold ${active ? 'text-[#FFE1E5]' : 'text-[#15803D]'}`}>
                    {p.remaining_rub > 0 ? `останется ${rub(p.remaining_rub)}` : 'весь бюджет'}
                    {active && variants.length > 1 ? ` · ${variants.length} ${plural(variants.length, 'маршрут', 'маршрута', 'маршрутов')}` : ''}
                  </span>
                </button>
              )
            })}
            {result.unavailable.map((u) => (
              <div key={u.strategy} className="flex flex-col gap-1.5 rounded-[20px] border-[1.5px] border-dashed border-[#C4C4C4] bg-card p-5">
                <span className="flex items-center justify-between">
                  <span className="text-lg font-extrabold text-body">{u.title}</span>
                  <Lock className="size-4 text-muted" aria-label="Недоступно" />
                </span>
                <span className="text-sm text-muted">{STRATEGY_HINT[u.strategy]}</span>
                <span className="mt-2 font-bold text-body">Добавьте {rub(u.extra_needed_rub)}, чтобы открыть</span>
              </div>
            ))}
          </div>

          {siblings.length > 1 && (
            <section aria-label="Маршруты" className="no-print space-y-3">
              <h2 className="text-[22px] font-extrabold">Выберите маршрут</h2>
              <div role="tablist" className="grid gap-3 md:grid-cols-3">
                {siblings.map((v) => {
                  const active = v.plan_id === plan.plan_id
                  const thumb = thumbOf(v)
                  return (
                    <button key={v.plan_id} role="tab" aria-selected={active} onClick={() => selectPlan(v.plan_id)}
                      className={`flex items-center gap-3 rounded-2xl border-2 bg-card p-2.5 text-left transition ${
                        active ? 'border-volga shadow-[0_6px_18px_rgb(200_16_46/0.15)]' : 'border-line hover:border-volga/50'}`}>
                      {thumb ? (
                        <img src={thumb} alt="" className="size-16 shrink-0 rounded-xl object-cover" />
                      ) : (
                        <span className="grid size-16 shrink-0 place-items-center rounded-xl bg-volga-soft text-xl font-extrabold text-volga">{v.variant}</span>
                      )}
                      <span className="min-w-0">
                        <span className={`block text-[13px] font-bold ${active ? 'text-volga' : 'text-muted'}`}>
                          Маршрут {v.variant} · {rub(v.total_rub)}
                        </span>
                        <span className="block text-[15px] leading-snug font-bold">{v.route_title}</span>
                      </span>
                    </button>
                  )
                })}
              </div>
            </section>
          )}

          {plan.has_demo_data && (
            <p className="flex items-start gap-2 rounded-2xl bg-amber-50 px-4 py-3 text-sm text-amber-900">
              <AlertTriangle className="mt-0.5 size-4 shrink-0" />
              Часть цен и адресов демонстрационные: каталог ещё проверяется. Сверяйте цены перед поездкой.
            </p>
          )}

          <p className="text-body">{plan.summary}</p>

          <div className="flex flex-wrap items-start gap-6">
            <section aria-label={`План дня ${day.day_number}`} className="min-w-0 flex-[999_1_600px] space-y-4">
              <div role="tablist" aria-label="Дни поездки" className="no-print flex gap-2.5 overflow-x-auto pb-1">
                {plan.days.map((d) => {
                  const on = d.day_number === day.day_number
                  return (
                    <button key={d.day_number} role="tab" aria-selected={on} onClick={() => selectDay(d.day_number)}
                      className={`flex min-h-14 shrink-0 flex-col items-start justify-center rounded-[14px] px-5 transition ${
                        on ? 'bg-navy text-white' : 'border border-[#D4D4D4] bg-card hover:border-volga'}`}>
                      <span className="font-extrabold">День {d.day_number}</span>
                      <span className={`text-xs ${on ? 'text-[#BDBDBD]' : 'text-muted'}`}>{fmtDate(d.date)}</span>
                    </button>
                  )
                })}
              </div>
              <div>
                <h3 className="text-2xl font-extrabold">{day.theme}</h3>
                <p className="mt-1 text-sm text-muted">
                  {fmtDate(day.date)} · <span className="font-semibold text-ink tabular-nums">{dayFrame(day.items)}</span>
                  {' '}· {BANK_LABEL[day.bank]} · транспорт {rub(day.transport_rub)}
                </p>
              </div>
              <ol className="space-y-3">
                {day.items.map((it, i) => it.type === 'transfer' ? (
                  <TransferItem key={`t-${i}`} item={it} />
                ) : (
                  <TimelineItem key={`${it.entity_id}-${i}`} item={it} cat={cat}
                    onOpen={() => it.entity_id && setOpenId(it.entity_id)}
                    onSwap={() => setSwapAt({ index: i, item: it })} />
                ))}
              </ol>
            </section>

            <aside className="min-w-0 flex-[1_1_340px] space-y-4">
              <BudgetBar breakdown={plan.breakdown} total={plan.total_rub} limit={plan.budget_limit_rub} />
              <HotelCard plan={plan} onOpen={setOpenId} onChange={() => setHotelOpen(true)}
                bookUrl={plan.hotel ? withTrip(cat.entities[plan.hotel.hotel_id]?.links.find((l) => l.kind === 'book')?.url
                  ?? 'https://ostrovok.ru/hotel/russia/ulyanovsk/', result.request) : null} />
              <div className="no-print">
                <MapView plan={plan} day={day} onOpen={setOpenId} />
                <p className="mt-2 text-xs text-muted">Время в пути оценочное. Все места дня на одном берегу Волги.</p>
              </div>
            </aside>
          </div>

          <BookingPanel plan={plan} result={result} token={token} cat={cat} />
        </>
      )}

      {openId && <PlaceModal id={openId} onClose={() => setOpenId(null)} />}
      {hotelOpen && plan?.hotel && (
        <HotelDialog planId={plan.plan_id} currentTitle={plan.hotel.title} onClose={() => setHotelOpen(false)} />
      )}
      {swapAt && plan && day && (
        <SwapDialog planId={plan.plan_id} day={day.day_number} index={swapAt.index} item={swapAt.item}
          onClose={() => setSwapAt(null)} />
      )}
    </div>
  )
}
