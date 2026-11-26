import { describe, expect, it } from 'vitest'
import { addDays, daysBetween, plural, rub } from '../format'
import { toRequest, defaultForm } from '../store'

describe('format', () => {
  it('склоняет слова', () => {
    expect(plural(1, 'день', 'дня', 'дней')).toBe('день')
    expect(plural(3, 'день', 'дня', 'дней')).toBe('дня')
    expect(plural(11, 'день', 'дня', 'дней')).toBe('дней')
    expect(plural(22, 'день', 'дня', 'дней')).toBe('дня')
  })
  it('форматирует рубли', () => {
    expect(rub(20000).replace(/\s/g, ' ')).toBe('20 000 ₽')
  })
  it('считает даты', () => {
    expect(addDays('2026-10-31', 1)).toBe('2026-11-01')
    expect(daysBetween('2026-10-17', '2026-10-19')).toBe(2)
  })
})

describe('toRequest', () => {
  it('отправляет только параметры поездки, без лишних полей', () => {
    const r = toRequest({ ...defaultForm, budget: 12345.6 })
    expect(r.budget_rub).toBe(12346)
    expect(Object.keys(r).sort()).toEqual(
      ['adults', 'arrival_time', 'budget_rub', 'children', 'date_from', 'date_to', 'departure_time', 'interests', 'needs',
        'pace', 'transport'],
    )
  })
})
