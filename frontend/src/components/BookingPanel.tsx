import { BedDouble, Check, ExternalLink, MapPin, Ticket, Utensils } from 'lucide-react'
import { useEffect, useMemo, useState, type ReactNode } from 'react'
import type { CatalogSummary, Link, PlanningResult, TripPlan } from '../api'
import { cafesNearUrl, EXTERNAL, LINK_ACTION, loadDone, saveDone, withTrip, yandexMapsUrl } from '../booking'
import { fmtDate, MEAL_LABEL, plural, rub } from '../format'

interface Row {
  key: string
  icon: ReactNode
  title: string
  meta: string
  hint?: string
  action?: { label: string; url: string; via: string }
  extra?: { label: string; url: string }
}

const OSTROVOK_CITY = 'https://ostrovok.ru/hotel/russia/ulyanovsk/'

function buildRows(plan: TripPlan, req: PlanningResult['request'], cat: CatalogSummary) {
  const stay: Row[] = []
  const tickets: Row[] = []
  const food: Row[] = []
  const museums: string[] = []

  if (plan.hotel) {
    const h = plan.hotel
    const e = cat.entities[h.hotel_id]
    const book = e?.links.find((l) => l.kind === 'book')
    const nights = `${h.nights} ${plural(h.nights, 'ночь', 'ночи', 'ночей')}`
    const rooms = h.rooms > 1 ? ` · ${h.rooms} ${plural(h.rooms, 'номер', 'номера', 'номеров')}` : ''
    stay.push({
      key: `hotel:${h.hotel_id}`,
      icon: <BedDouble className="size-5" />,
      title: h.title,
      meta: `${fmtDate(req.date_from)} — ${fmtDate(req.date_to)} · ${nights}${rooms} · ${rub(h.cost_total_rub)}`,
      hint: book ? 'Даты и число взрослых уже подставлены. Детей укажите на сайте.'
        : 'Найдите гостиницу по названию: даты уже подставлены.',
      action: { label: 'Забронировать', url: withTrip(book?.url ?? OSTROVOK_CITY, req), via: book?.title ?? 'Островок' },
      extra: e ? { label: 'Телефон и сайт на Яндекс Картах', url: yandexMapsUrl(e.title, e.address) } : undefined,
    })
  }

  const seen = new Set<string>()
  for (const d of plan.days) {
    for (const it of d.items) {
      if (!it.entity_id) continue
      const e = cat.entities[it.entity_id]
      const when = `День ${d.day_number}, ${fmtDate(d.date)}, ${it.start}`
      if (it.type === 'place') {
        const link: Link | undefined = e?.links.find((l) => l.kind === 'book' || l.kind === 'tickets')
        if (link) {
          const key = `ticket:${it.entity_id}:${d.date}`
          if (seen.has(key)) continue
          seen.add(key)
          tickets.push({
            key, icon: <Ticket className="size-5" />, title: it.title,
            meta: `${when} · ${it.cost_rub ? rub(it.cost_rub) : 'бесплатно'}`,
            hint: link.kind === 'book' ? `На сайте выберите ${fmtDate(d.date)} и время около ${it.start}.`
              : `Выберите спектакль на ${fmtDate(d.date)}.`,
            action: { label: LINK_ACTION[link.kind], url: link.url, via: link.title },
          })
        } else if (it.cost_rub > 0 && !museums.includes(it.title)) {
          museums.push(it.title)
        }
      } else if (it.type === 'restaurant') {
        const meal = it.meal ? MEAL_LABEL[it.meal] : 'Кафе'
        if (e && !e.demo) {
          const l = e.links.find((x) => x.kind === 'book' || x.kind === 'menu')
          food.push({
            key: `food:${it.entity_id}:${d.date}:${it.start}`, icon: <Utensils className="size-5" />, title: it.title,
            meta: `${meal} · ${when} · около ${rub(it.cost_rub)}`,
            hint: 'Меню, телефон и бронь столика в карточке на Яндекс Картах.',
            action: l ? { label: LINK_ACTION[l.kind], url: l.url, via: l.title }
              : { label: 'Меню и столик', url: yandexMapsUrl(e.title, e.address), via: 'Яндекс Карты' },
          })
        } else {
          // Кафе-заглушки: одна строка на день, чтобы список не разрастался
          const key = `food-day:${d.date}`
          const row = food.find((r) => r.key === key)
          const part = `${meal.toLowerCase()} в ${it.start}`
          if (row) row.meta += `, ${part}`
          else food.push({
            key, icon: <Utensils className="size-5" />, title: `Кафе на день ${d.day_number}`,
            meta: `${fmtDate(d.date)}: ${part}`,
            hint: 'Заведения пока не выбраны: подберите рядом с маршрутом, на карте видно меню, цены и отзывы.',
            action: it.lat != null && it.lon != null
              ? { label: 'Кафе рядом', url: cafesNearUrl(it.lat, it.lon), via: 'Яндекс Карты' } : undefined,
          })
        }
      }
    }
  }
  return { stay, tickets, food, museums }
}

function Group({ title, rows, done, toggle }: {
  title: string; rows: Row[]; done: Record<string, boolean>; toggle: (k: string) => void
}) {
  if (!rows.length) return null
  return (
    <div>
      <h3 className="mb-2 text-sm font-bold tracking-wide text-muted uppercase">{title}</h3>
      <ul className="space-y-2.5">
        {rows.map((r) => {
          const ok = !!done[r.key]
          return (
            <li key={r.key}
              className={`flex flex-wrap items-start gap-3 rounded-2xl border p-3.5 transition sm:flex-nowrap sm:items-center sm:gap-4 ${
                ok ? 'border-[#86EFAC] bg-[#F0FDF4]' : 'border-line bg-card'}`}>
              <span className={`grid size-11 shrink-0 place-items-center rounded-xl ${ok ? 'bg-[#DCFCE7] text-[#15803D]' : 'bg-volga-soft text-volga'}`}>
                {ok ? <Check className="size-5" strokeWidth={2.6} /> : r.icon}
              </span>
              <div className="min-w-0 flex-[1_1_220px]">
                <p className="leading-snug font-extrabold">{r.title}</p>
                <p className="text-[13px] text-muted">{r.meta}</p>
                {r.hint && <p className="mt-0.5 text-[13px] text-body">{r.hint}</p>}
                {r.action && <p className="mt-0.5 text-xs text-muted sm:hidden">Откроется {r.action.via}</p>}
                {r.extra && (
                  <a href={r.extra.url} {...EXTERNAL}
                    className="no-print mt-1 inline-flex items-center gap-1 text-[13px] font-semibold text-volga hover:underline">
                    <MapPin className="size-3.5" /> {r.extra.label}
                  </a>
                )}
              </div>
              <div className="no-print flex w-full shrink-0 items-center gap-2 sm:w-auto">
                {r.action && (
                  <a href={r.action.url} {...EXTERNAL}
                    className="inline-flex min-h-11 min-w-0 flex-1 items-center justify-center gap-2 rounded-xl bg-sun px-3 text-sm font-extrabold whitespace-nowrap text-ink hover:bg-sun-dark sm:flex-none sm:px-4"
                    aria-label={`${r.action.label}: ${r.title} на сайте ${r.action.via} (откроется в новой вкладке)`}>
                    {r.action.label}
                    <span className="hidden font-semibold opacity-75 sm:inline">· {r.action.via}</span>
                    <ExternalLink className="size-4" aria-hidden />
                  </a>
                )}
                <label className="inline-flex min-h-11 shrink-0 cursor-pointer items-center gap-2 rounded-xl border border-[#D4D4D4] px-3 text-sm font-semibold">
                  <input type="checkbox" checked={ok} onChange={() => toggle(r.key)} className="size-4 accent-[#15803D]" />
                  Готово
                </label>
              </div>
            </li>
          )
        })}
      </ul>
    </div>
  )
}

export function BookingPanel({ plan, result, token, cat }: {
  plan: TripPlan; result: PlanningResult; token: string | null; cat: CatalogSummary
}) {
  const storeKey = `booked:${token ?? 'local'}:${plan.plan_id}`
  const [done, setDone] = useState<Record<string, boolean>>(() => loadDone(storeKey))
  useEffect(() => { setDone(loadDone(storeKey)) }, [storeKey])

  const { stay, tickets, food, museums } = useMemo(() => buildRows(plan, result.request, cat), [plan, result.request, cat])
  const all = [...stay, ...tickets, ...food]
  const count = all.filter((r) => done[r.key]).length
  const toggle = (k: string) => {
    const next = { ...done, [k]: !done[k] }
    setDone(next)
    saveDone(storeKey, next)
  }

  return (
    <section id="booking" aria-labelledby="booking-title" className="scroll-mt-24 rounded-[22px] border border-line bg-white p-5 sm:p-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 id="booking-title" className="text-[22px] font-extrabold">Оформите поездку</h2>
          <p className="mt-1 text-body">Что стоит забронировать заранее по этому маршруту. Отмечайте готовое: отметки видны только вам.</p>
        </div>
        {all.length > 0 && (
          <span className="rounded-full bg-bg px-3.5 py-1.5 text-sm font-bold tabular-nums" aria-live="polite">
            Готово {count} из {all.length}
          </span>
        )}
      </div>
      <div className="mt-5 space-y-6">
        <Group title="Жильё" rows={stay} done={done} toggle={toggle} />
        <Group title="Экскурсии и билеты" rows={tickets} done={done} toggle={toggle} />
        <Group title="Кафе и рестораны" rows={food} done={done} toggle={toggle} />
        {museums.length > 0 && (
          <p className="rounded-2xl bg-bg px-4 py-3 text-sm text-body">
            <strong className="text-ink">Без брони:</strong> билеты в {museums.join(', ')} продаются в кассе на месте.
          </p>
        )}
        <p className="text-xs text-muted">
          Бронирование и оплата проходят на сайтах Островка, Спутник8, Яндекс Афиши и Яндекс Карт по их правилам.
          Мы не получаем ваши данные и не берём комиссию. Цены там могут отличаться от сметы.
        </p>
      </div>
    </section>
  )
}
