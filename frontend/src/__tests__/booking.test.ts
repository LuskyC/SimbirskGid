import { describe, expect, it } from 'vitest'
import { cafesNearUrl, withTrip, yandexMapsUrl } from '../booking'

describe('ссылки для оформления', () => {
  const req = { date_from: '2026-10-24', date_to: '2026-10-26', adults: 2 }

  it('Островок получает даты и гостей', () => {
    const u = new URL(withTrip('https://ostrovok.ru/hotel/russia/ulyanovsk/mid8579771/simbirsk/', req))
    expect(u.searchParams.get('dates')).toBe('24.10.2026-26.10.2026')
    expect(u.searchParams.get('guests')).toBe('2')
  })

  it('другие сайты не меняются', () => {
    const s = 'https://www.sputnik8.com/ru/ulyanovsk/activities/42541-neparadnyy-simbirsk'
    expect(withTrip(s, req)).toBe(s)
  })

  it('Яндекс Карты: адрес в запросе закодирован, «заглушка» убрана', () => {
    const u = new URL(yandexMapsUrl('Столовая в центре (заглушка)', 'ул. Ленина, 1'))
    expect(u.hostname).toBe('yandex.ru')
    expect(u.searchParams.get('text')).toBe('Столовая в центре, ул. Ленина, 1, Ульяновск')
    expect(cafesNearUrl(54.3141, 48.4031)).toContain('ll=48.40310%2C54.31410')
  })
})
