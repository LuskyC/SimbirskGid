// Ограничения формы поездки. Совпадают с проверками сервера (app/models.py, TripRequest).

export const MIN_BUDGET = 500
export const MAX_BUDGET = 1_000_000
export const MAX_BUDGET_DIGITS = String(MAX_BUDGET).length

export const toMinutes = (hhmm: string) => {
  const [h, m] = hhmm.split(':').map(Number)
  return h * 60 + (m || 0)
}
export const fromMinutes = (m: number) => `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`

/** Только цифры, не длиннее предела: «20 000 ₽» -> «20000», ведущие нули убираются. */
export function cleanBudgetInput(raw: string) {
  return raw.replace(/\D/g, '').replace(/^0+(?=\d)/, '').slice(0, MAX_BUDGET_DIGITS + 1)
}

export function budgetProblem(budget: number): string | null {
  if (!budget || budget < MIN_BUDGET) return 'Укажите сумму от 500 ₽'
  if (budget > MAX_BUDGET) return 'Максимум 1 000 000 ₽'
  return null
}

/** С какого времени начнётся маршрут в день приезда: через час после приезда, но не раньше 10:00. */
export function routeStart(arrival: string) {
  if (!arrival) return '10:00'
  return fromMinutes(Math.max(10 * 60, Math.ceil((toMinutes(arrival) + 60) / 15) * 15))
}

/** Когда закончится маршрут в день отъезда: за полтора часа до отъезда. */
export const routeEnd = (departure: string) => (departure ? fromMinutes(Math.max(0, toMinutes(departure) - 90)) : '')

export function timeProblem(f: { dateFrom: string; dateTo: string; arrivalTime: string; departureTime: string }) {
  const a = f.arrivalTime ? toMinutes(f.arrivalTime) : null
  const d = f.departureTime ? toMinutes(f.departureTime) : null
  if (a !== null && (a < 5 * 60 || a > 23 * 60)) return 'Время приезда — с 5:00 до 23:00'
  if (d !== null && d < 6 * 60) return 'Время отъезда — не раньше 6:00'
  if (f.dateFrom === f.dateTo && a !== null && d !== null && d - a < 240) {
    return 'В поездке на один день отъезд — хотя бы через 4 часа после приезда'
  }
  return null
}
