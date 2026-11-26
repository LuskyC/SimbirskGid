import { describe, expect, it } from 'vitest'
import { budgetProblem, cleanBudgetInput, routeEnd, routeStart, timeProblem } from '../tripLimits'

describe('бюджет', () => {
  it('принимает любое число, не только кратное 500', () => {
    expect(cleanBudgetInput('23 750 ₽')).toBe('23750')
    expect(budgetProblem(23750)).toBeNull()
  })
  it('поле можно очистить, ведущие нули убираются', () => {
    expect(cleanBudgetInput('')).toBe('')
    expect(cleanBudgetInput('000150')).toBe('150')
    expect(budgetProblem(0)).toMatch(/от 500/)
  })
  it('слишком большое число обрезается и даёт подсказку', () => {
    expect(cleanBudgetInput('5'.repeat(40)).length).toBe(8)
    expect(budgetProblem(9_999_999)).toMatch(/Максимум/)
    expect(budgetProblem(1_000_000)).toBeNull()
  })
})

describe('время', () => {
  it('маршрут начинается через час после приезда, не раньше 10:00', () => {
    expect(routeStart('09:00')).toBe('10:00')
    expect(routeStart('15:00')).toBe('16:00')
    expect(routeStart('14:20')).toBe('15:30')
    expect(routeEnd('18:30')).toBe('17:00')
  })
  it('один день: нужно хотя бы 4 часа', () => {
    const day = { dateFrom: '2026-10-31', dateTo: '2026-10-31' }
    expect(timeProblem({ ...day, arrivalTime: '10:00', departureTime: '13:00' })).toMatch(/4 часа/)
    expect(timeProblem({ ...day, arrivalTime: '10:00', departureTime: '15:00' })).toBeNull()
    expect(timeProblem({ ...day, arrivalTime: '03:00', departureTime: '15:00' })).toMatch(/приезда/)
  })
})
