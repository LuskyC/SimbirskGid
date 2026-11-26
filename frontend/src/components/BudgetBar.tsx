import type { Breakdown } from '../api'
import { rub } from '../format'

const SEGMENTS: { key: keyof Breakdown; label: string; color: string }[] = [
  { key: 'accommodation_rub', label: 'Жильё', color: 'var(--color-hotel)' },
  { key: 'food_rub', label: 'Питание', color: 'var(--color-food)' },
  { key: 'tickets_rub', label: 'Билеты и экскурсии', color: 'var(--color-museum)' },
  { key: 'transport_rub', label: 'Транспорт', color: 'var(--color-aviation)' },
  { key: 'reserve_rub', label: 'Резерв', color: 'var(--color-reserve)' },
]

export function BudgetBar({ breakdown, total, limit }: { breakdown: Breakdown; total: number; limit: number }) {
  const left = limit - total
  return (
    <section aria-label="Смета поездки" className="rounded-[20px] border border-line bg-card p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-lg font-extrabold">Смета</h3>
        <p className="text-sm text-muted">
          <span className="text-[22px] font-extrabold text-ink tabular-nums">{rub(total)}</span> из {rub(limit)}
        </p>
      </div>
      <div className="mt-3 flex h-3.5 w-full gap-0.5 overflow-hidden rounded-full bg-bg" role="img"
        aria-label={SEGMENTS.map((s) => `${s.label} ${rub(breakdown[s.key])}`).join(', ')}>
        {SEGMENTS.map((s) => {
          const w = (breakdown[s.key] / limit) * 100
          return w > 0 ? <div key={s.key} style={{ width: `${w}%`, background: s.color }} className="h-full" /> : null
        })}
      </div>
      <dl className="mt-4 grid grid-cols-1 gap-y-2 text-[15px] sm:grid-cols-2 sm:gap-x-6 lg:grid-cols-1">
        {SEGMENTS.map((s) => (
          <div key={s.key} className="flex items-center gap-2">
            <span className="size-2.5 shrink-0 rounded-full" style={{ background: s.color }} />
            <dt className="text-muted">{s.label}</dt>
            <dd className="ml-auto font-bold tabular-nums">{rub(breakdown[s.key])}</dd>
          </div>
        ))}
        <div className="flex items-center gap-2">
          <span className="size-2.5 shrink-0 rounded-full border border-line bg-bg" />
          <dt className="text-muted">Останется</dt>
          <dd className="ml-auto font-bold text-nature tabular-nums">{rub(left)}</dd>
        </div>
      </dl>
    </section>
  )
}
