import { useMutation, useQuery } from '@tanstack/react-query'
import { RefreshCw, X } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { api, ApiError, type ScheduleItem } from '../api'
import { rub } from '../format'
import { useApp } from '../store'

export function SwapDialog({ planId, day, index, item, onClose }: {
  planId: string; day: number; index: number; item: ScheduleItem; onClose: () => void
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const { token, setResult } = useApp()
  const alts = useQuery({
    queryKey: ['alts', token, planId, day, index, item.entity_id],
    queryFn: () => api.alternatives(token!, planId, day, index),
    enabled: !!token,
  })
  const swap = useMutation({
    mutationFn: (entity_id: string) => api.swap(token!, { plan_id: planId, day_number: day, item_index: index, entity_id }),
    onSuccess: (res) => { setResult(token!, res); onClose() },
  })

  useEffect(() => {
    const d = ref.current
    if (d && !d.open) d.showModal()
    return () => d?.close()
  }, [])

  return (
    <dialog ref={ref} onClose={onClose} aria-labelledby="swap-title"
      className="m-auto w-[min(520px,calc(100vw-24px))] rounded-3xl border-0 p-0 shadow-2xl backdrop:bg-ink/50">
      <div className="space-y-4 p-5 sm:p-6">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 id="swap-title" className="text-lg font-bold">Заменить</h2>
            <p className="text-sm text-muted">{item.title}</p>
          </div>
          <button onClick={onClose} aria-label="Закрыть" className="grid size-9 place-items-center rounded-full hover:bg-bg">
            <X className="size-5" />
          </button>
        </div>
        {alts.isLoading && <p className="text-muted">Подбираю варианты…</p>}
        {alts.data?.length === 0 && (
          <p className="text-muted">Подходящих альтернатив на этом берегу и в это время нет.</p>
        )}
        <ul className="space-y-2">
          {alts.data?.map((a) => (
            <li key={a.entity_id}>
              <button disabled={!a.fits || swap.isPending} onClick={() => swap.mutate(a.entity_id)}
                className="flex w-full items-center justify-between gap-3 rounded-2xl border border-line p-4 text-left transition hover:border-volga disabled:cursor-not-allowed disabled:opacity-50">
                <span>
                  <span className="block font-medium">{a.title}</span>
                  <span className="text-sm text-muted">{a.cost_rub === 0 ? 'Бесплатно' : rub(a.cost_rub)}</span>
                  {!a.fits && <span className="block text-xs text-red-600">Не помещается в бюджет</span>}
                </span>
                <span className={`shrink-0 text-sm font-semibold tabular-nums ${a.delta_rub > 0 ? 'text-food' : 'text-nature'}`}>
                  {a.delta_rub > 0 ? '+' : a.delta_rub < 0 ? '−' : ''}{rub(Math.abs(a.delta_rub))}
                </span>
              </button>
            </li>
          ))}
        </ul>
        {swap.isError && (
          <p role="alert" className="text-sm text-red-700">
            {swap.error instanceof ApiError ? swap.error.message : 'Не удалось заменить'}
          </p>
        )}
        <p className="flex items-center gap-2 text-xs text-muted">
          <RefreshCw className="size-3.5" /> Смета и время пересчитываются сразу после замены.
        </p>
      </div>
    </dialog>
  )
}
