// Ссылки для оформления поездки: бронирование жилья, экскурсии, билеты, кафе.
// Все ссылки ведут на сторонние российские сервисы и открываются только по клику посетителя.
import type { Link, TripRequest } from './api'

const ULYANOVSK = 'https://yandex.ru/maps/195/ulyanovsk/'

export const LINK_ACTION: Record<Link['kind'], string> = {
  book: 'Забронировать',
  tickets: 'Купить билеты',
  site: 'Сайт',
  menu: 'Меню',
}

const ru = (iso: string) => iso.split('-').reverse().join('.')

/** Ссылка с датами поездки и числом гостей там, где сервис это поддерживает (Островок). */
export function withTrip(url: string, req: Pick<TripRequest, 'date_from' | 'date_to' | 'adults'>) {
  try {
    const u = new URL(url)
    if (u.hostname === 'ostrovok.ru' && req.date_to > req.date_from) {
      u.searchParams.set('dates', `${ru(req.date_from)}-${ru(req.date_to)}`)
      u.searchParams.set('guests', String(Math.max(1, req.adults)))
    }
    return u.toString()
  } catch {
    return url
  }
}

/** Карточка организации на Яндекс Картах: телефон, сайт, меню, онлайн-запись. */
export const yandexMapsUrl = (title: string, address: string) =>
  `${ULYANOVSK}?text=${encodeURIComponent(`${title.replace(/\s*\(заглушка\)\s*/i, '')}, ${address}, Ульяновск`)}`

/** Поиск кафе рядом с точкой маршрута (для записей-заглушек, пока кафе не выбрано). */
export const cafesNearUrl = (lat: number, lon: number) =>
  `${ULYANOVSK}search/${encodeURIComponent('кафе')}/?ll=${lon.toFixed(5)}%2C${lat.toFixed(5)}&z=16`

export const EXTERNAL = { target: '_blank', rel: 'noopener noreferrer nofollow', referrerPolicy: 'no-referrer' } as const

/** Отметки «оформлено» хранятся только в этом браузере. */
export function loadDone(key: string): Record<string, boolean> {
  try { return JSON.parse(localStorage.getItem(key) ?? '{}') as Record<string, boolean> } catch { return {} }
}
export function saveDone(key: string, v: Record<string, boolean>) {
  try { localStorage.setItem(key, JSON.stringify(v)) } catch { /* хранилище недоступно */ }
}
