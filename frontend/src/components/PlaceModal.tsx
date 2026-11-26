import { useQuery } from '@tanstack/react-query'
import { Accessibility, Camera, Clock, ExternalLink, MapPin, MessageSquare, X } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { api } from '../api'
import { EXTERNAL, LINK_ACTION, withTrip, yandexMapsUrl } from '../booking'
import { credit } from '../catalog'
import { useApp } from '../store'
import { CATEGORY_COLOR, rub } from '../format'

const WEEKDAYS = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс']
const CATEGORY_LABEL: Record<string, string> = {
  museum: 'Музей', architecture: 'Архитектура', monument: 'Памятник', nature: 'Природа', aviation: 'Авиация',
  excursion: 'Экскурсия с гидом', theatre: 'Театр',
  hostel: 'Хостел', apartments: 'Апартаменты', hotel_3: 'Отель 3*', hotel_4: 'Отель 4*',
}

export function PlaceModal({ id, onClose }: { id: string; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  const q = useQuery({ queryKey: ['entity', id], queryFn: () => api.entity(id) })

  useEffect(() => {
    const d = ref.current
    if (d && !d.open) d.showModal()
    return () => d?.close()
  }, [])

  const e = q.data
  const photo = e?.photos[0] ?? null
  const req = useApp((st) => st.result?.request)
  const links = e ? [...(e.affiliate_url && !e.links.some((l) => l.kind === 'book')
    ? [{ kind: 'book' as const, title: 'Бронирование', url: e.affiliate_url }] : []), ...e.links] : []
  const price = e?.price ?? e?.avg_bill ?? e?.price_per_night
  const color = e?.kind === 'restaurant' ? CATEGORY_COLOR.restaurant
    : e?.kind === 'hotel' ? CATEGORY_COLOR.hotel : CATEGORY_COLOR[e?.category ?? 'museum']

  return (
    <dialog ref={ref} onClose={onClose} onClick={(ev) => ev.target === ref.current && onClose()}
      aria-labelledby="place-title"
      className="m-auto w-[min(640px,calc(100vw-24px))] rounded-3xl border-0 p-0 shadow-2xl backdrop:bg-ink/50">
      <div className="max-h-[85vh] overflow-y-auto">
        <div className="relative h-56 text-white sm:h-64" style={{ background: color }}>
          {photo ? (
            <img src={photo.url} alt={e?.title ?? ''} className="size-full object-cover" />
          ) : (
            <span className="grid size-full place-items-center"><Camera className="size-10 opacity-60" aria-hidden /></span>
          )}
          {photo ? (
            <span className="absolute right-3 bottom-2 left-3 text-right text-[11px] text-white [text-shadow:0_1px_3px_rgb(0_0_0/0.9)]">
              {photo.source ? (
                <a href={photo.source} target="_blank" rel="noopener noreferrer nofollow" className="underline-offset-2 hover:underline">
                  {credit(photo)}
                </a>
              ) : credit(photo)}
            </span>
          ) : e && (
            <span className="absolute bottom-3 left-4 text-xs text-white/85">Фото появится после проверки каталога</span>
          )}
          <button onClick={onClose} aria-label="Закрыть"
            className="absolute top-3 right-3 grid size-10 place-items-center rounded-full bg-black/45 hover:bg-black/65">
            <X className="size-5" />
          </button>
        </div>
        <div className="space-y-4 p-5 sm:p-6">
          {q.isLoading && <p className="text-muted">Загружаю…</p>}
          {q.isError && <p className="text-red-700">Не удалось загрузить карточку.</p>}
          {e && (
            <>
              <div>
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span className="rounded-full px-2.5 py-1 font-medium text-white" style={{ background: color }}>
                    {e.kind === 'restaurant' ? (e.cuisine ?? 'Кафе') : CATEGORY_LABEL[e.category ?? ''] ?? 'Место'}
                  </span>
                  <span className="text-muted">★ {e.rating.toFixed(1)}</span>
                  {e.demo ? (
                    <span className="rounded-full bg-amber-100 px-2.5 py-1 font-medium text-amber-800">
                      Заглушка: заведение ещё не выбрано
                    </span>
                  ) : e.needs_check.length > 0 && (
                    <span className="rounded-full bg-amber-100 px-2.5 py-1 font-medium text-amber-800">
                      Уточняется: {e.needs_check.join(', ')}
                    </span>
                  )}
                </div>
                <h2 id="place-title" className="mt-2 text-xl font-bold">{e.title}</h2>
                <p className="mt-1 flex items-start gap-1.5 text-sm text-muted">
                  <MapPin className="mt-0.5 size-4 shrink-0" /> {e.address}
                </p>
              </div>
              <p className="leading-relaxed">{e.description}</p>
              {e.tip && (
                <p className="rounded-2xl bg-volga-soft px-4 py-3 text-sm text-volga-dark">
                  <strong>Совет: </strong>{e.tip}
                </p>
              )}
              {(links.length > 0 || !e.demo) && (
                <div className="flex flex-wrap gap-2">
                  {links.map((l) => (
                    <a key={l.url} href={req && e.kind === 'hotel' ? withTrip(l.url, req) : l.url} {...EXTERNAL}
                      aria-label={`${LINK_ACTION[l.kind]} на сайте ${l.title} (откроется в новой вкладке)`}
                      className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-sun px-4 text-sm font-extrabold text-ink hover:bg-sun-dark">
                      {LINK_ACTION[l.kind]} <span className="font-semibold opacity-75">· {l.title}</span>
                      <ExternalLink className="size-4" aria-hidden />
                    </a>
                  ))}
                  {!e.demo && (
                    <a href={yandexMapsUrl(e.title, e.address)} {...EXTERNAL}
                      className="inline-flex min-h-11 items-center gap-2 rounded-xl border-[1.5px] border-volga px-4 text-sm font-bold text-volga hover:bg-volga-soft">
                      <MapPin className="size-4" aria-hidden /> Яндекс Карты: телефон и сайт
                    </a>
                  )}
                </div>
              )}
              <div className="grid gap-4 sm:grid-cols-2">
                {price && (
                  <div className="rounded-2xl border border-line p-4">
                    <p className="text-xs text-muted">
                      {e.kind === 'restaurant' ? 'Средний чек' : e.kind === 'hotel' ? 'За ночь' : e.price_per === 'group' ? 'Экскурсия' : 'Билет'}
                    </p>
                    <p className="text-lg font-bold">{price.adult_rub === 0 ? 'Бесплатно' : `≈ ${rub(price.adult_rub)}`}</p>
                    {e.price_per === 'group' && price.adult_rub > 0 && (
                      <p className="text-sm text-muted">за группу до {e.group_max} чел. с гидом</p>
                    )}
                    {price.reduced_rub != null && price.adult_rub > 0 && (
                      <p className="text-sm text-muted">Льготный: {rub(price.reduced_rub)}</p>
                    )}
                    <p className="mt-1 text-xs text-muted">
                      {price.verified ? 'Проверено' : 'Не проверено'}
                      {price.checked_at ? `, ${new Date(price.checked_at).toLocaleDateString('ru-RU')}` : ''}
                    </p>
                  </div>
                )}
                <div className="rounded-2xl border border-line p-4">
                  <p className="mb-1 flex items-center gap-1.5 text-xs text-muted"><Clock className="size-3.5" /> Часы работы</p>
                  <ul className="grid grid-cols-2 gap-x-3 text-sm">
                    {e.hours.map((h) => (
                      <li key={h.weekday} className="flex justify-between">
                        <span className="text-muted">{WEEKDAYS[h.weekday]}</span>
                        <span className={h.open ? '' : 'text-red-600'}>
                          {h.open ? `${h.open.slice(0, 5)}–${h.close?.slice(0, 5)}` : 'выходной'}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
              {e.accessible && (
                <p className="flex items-center gap-2 text-sm text-nature"><Accessibility className="size-4" /> Доступно для маломобильных гостей</p>
              )}
              <div>
                <h3 className="mb-2 flex items-center gap-2 font-semibold"><MessageSquare className="size-4" /> Отзывы</h3>
                {e.reviews.length === 0 ? (
                  <p className="text-sm text-muted">Отзывов пока нет. Мы показываем только собственные отзывы гостей и данные партнёров по договору.</p>
                ) : (
                  <ul className="space-y-2">
                    {e.reviews.map((r, i) => (
                      <li key={i} className="rounded-xl bg-bg p-3 text-sm">
                        <span className="text-amber-500">{'★'.repeat(r.rating)}</span> {r.text}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </dialog>
  )
}
