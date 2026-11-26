import { describe, expect, it } from 'vitest'
import { licenseUrl } from '../components/LicensesPage'

describe('licenseUrl', () => {
  it('ведёт на страницу лицензии Creative Commons', () => {
    expect(licenseUrl('CC BY-SA 4.0')).toBe('https://creativecommons.org/licenses/by-sa/4.0/deed.ru')
    expect(licenseUrl('CC BY 3.0')).toBe('https://creativecommons.org/licenses/by/3.0/deed.ru')
    expect(licenseUrl('CC BY-SA 2.5')).toBe('https://creativecommons.org/licenses/by-sa/2.5/deed.ru')
  })
  it('для неизвестной лицензии ссылки нет', () => {
    expect(licenseUrl('Все права защищены')).toBeNull()
  })
})
