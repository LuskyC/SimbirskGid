import { describe, expect, it } from 'vitest'
import { fieldPath } from '../admin/labels'

describe('fieldPath', () => {
  it('переводит путь ошибки в понятные подписи', () => {
    expect(fieldPath(['price', 'adult_rub'])).toBe('Цена билета → взрослый, ₽')
    expect(fieldPath(['hours', '0', 'open'])).toBe('Часы работы → №1 → открытие')
    expect(fieldPath(['unknown_field'])).toBe('unknown_field')
  })
})
