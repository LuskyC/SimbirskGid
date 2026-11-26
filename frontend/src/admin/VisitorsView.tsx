import { useQuery } from '@tanstack/react-query'
import { api } from './api'
import { Card, Notice } from './ui'

export function VisitorsView() {
  const q = useQuery({ queryKey: ['visitors'], queryFn: api.visitors, refetchInterval: 60_000 })
  const rows = q.data ?? []
  return (
    <section className="max-w-3xl space-y-4">
      <h1 className="text-2xl font-bold">Посетители</h1>
      <p className="text-sm text-muted">За последние 30 дней по времени Ульяновска. Посещение засчитывается
        при первом открытии сайта во вкладке за день. Каждый завершённый расчёт поездки учитывается отдельно.</p>
      {q.isLoading ? <p>Загрузка…</p> : q.error ? <Notice tone="error">{q.error.message}</Notice>
        : rows.length === 0 ? <Card>За этот период посещений и расчётов пока нет.</Card>
        : <Card><table className="w-full text-left text-sm">
          <thead><tr className="border-b border-line"><th className="pb-2">Дата</th>
            <th className="pb-2 text-right">Посещения</th><th className="pb-2 text-right">Расчёты</th></tr></thead>
          <tbody>{rows.map(r => <tr key={r.day} className="border-b border-line">
            <td className="py-2">{r.day.split('-').reverse().join('.')}</td>
            <td className="text-right tabular-nums">{r.visits}</td>
            <td className="text-right tabular-nums">{r.calculations}</td>
          </tr>)}</tbody>
          <tfoot><tr><th className="pt-2">Итого</th>
            <td className="pt-2 text-right font-bold">{rows.reduce((n, r) => n + r.visits, 0)}</td>
            <td className="pt-2 text-right font-bold">{rows.reduce((n, r) => n + r.calculations, 0)}</td>
          </tr></tfoot>
        </table></Card>}
    </section>
  )
}
