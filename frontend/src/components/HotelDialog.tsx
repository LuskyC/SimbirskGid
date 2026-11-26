import { useMutation, useQuery } from '@tanstack/react-query'
import { BedDouble, Coffee, X } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { api, ApiError } from '../api'
import { rub } from '../format'
import { useApp } from '../store'

export const HOTEL_LABEL: Record<string, string> = {
  hostel: 'Хостел', apartments: 'Апартаменты', hotel_3: 'Отель 3*', hotel_4: 'Отель 4*',
}
const ZONE_SHORT: Record<string, string> = { center: 'центр', zasviyazhye: 'Засвияжье', zavolzhye: 'Заволжье' }

export function HotelDialog({ planId, currentTitle, onClose }: { planId: string; currentTitle: string; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  const { token, setResult } = useApp()
  const options = useQuery({
    queryKey: ['hotels', token, planId, currentTitle],
    queryFn: () => api.hotels(token!, planId),
    enabled: !!token,
  })
  const change = useMutation({
    mutationFn: (hotel_id: string) => api.changeHotel(token!, { plan_id: planId, hotel_id }),
    onSuccess: (res) => { setResult(token!, res); onClose() },
  })

  useEffect(() => {
    const d = ref.current
    if (d && !d.open) d.showModal()
    return () => d?.close()
  }, [])

  return (
    <dialog ref={ref} onClose={onClose} aria-labelledby="hotel-title"
      className="m-auto w-[min(600px,calc(100vw-24px))] rounded-3xl border-0 p-0 shadow-2xl backdrop:bg-ink/50">
      <div className="space-y-4 p-5 sm:p-6">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 id="hotel-title" className="text-lg font-bold">Другое жильё</h2>
            <p className="text-sm text-muted">Сейчас: {currentTitle}. Маршрут останется тем же, пересчитаются дорога и завтраки.</p>
          </div>
          <button onClick={onClose} aria-label="Закрыть" className="grid size-9 shrink-0 place-items-center rounded-full hover:bg-bg">
            <X className="size-5" />
          </button>
        </div>
        {options.isLoading && <p className="text-muted">Подбираю варианты…</p>}
        {options.data?.length === 0 && <p className="text-muted">Других подходящих вариантов нет.</p>}
        <ul className="max-h-[60vh] space-y-2 overflow-y-auto pr-1">
          {options.data?.map((o) => (
            <li key={o.hotel_id}>
              <button disabled={!o.fits || change.isPending} onClick={() => change.mutate(o.hotel_id)}
                className="flex w-full items-center gap-3 rounded-2xl border border-line p-3.5 text-left transition hover:border-hotel disabled:cursor-not-allowed disabled:opacity-50">
                <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-hotel/10 text-hotel">
                  <BedDouble className="size-5" />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium">{o.title}</span>
                  <span className="flex flex-wrap items-center gap-x-2 text-xs text-muted">
                    <span>{HOTEL_LABEL[o.category] ?? 'Жильё'}</span>
                    <span>· {ZONE_SHORT[o.zone] ?? o.zone}</span>
                    <span>· ★ {o.rating.toFixed(1)}</span>
                    {o.breakfast_included && <span className="inline-flex items-center gap-0.5">· <Coffee className="size-3" /> завтрак</span>}
                  </span>
                  {!o.fits && <span className="block text-xs text-red-600">Не помещается в бюджет</span>}
                </span>
                <span className="shrink-0 text-right">
                  <span className="block font-semibold tabular-nums">{rub(o.cost_total_rub)}</span>
                  <span className={`block text-xs font-semibold tabular-nums ${o.delta_rub > 0 ? 'text-food' : 'text-nature'}`}>
                    {o.delta_rub > 0 ? '+' : o.delta_rub < 0 ? '−' : ''}{rub(Math.abs(o.delta_rub))} к смете
                  </span>
                </span>
              </button>
            </li>
          ))}
        </ul>
        {change.isError && (
          <p role="alert" className="text-sm text-red-700">
            {change.error instanceof ApiError ? change.error.message : 'Не удалось сменить жильё'}
          </p>
        )}
        <p className="text-xs text-muted">Цены «от» с сайтов бронирования: на конкретные даты могут отличаться.</p>
      </div>
    </dialog>
  )
}
