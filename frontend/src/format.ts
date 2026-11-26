import type { Interest, Need, Pace, ScheduleItem, Transport } from './api'

export const rub = (n: number) => `${Math.round(n).toLocaleString('ru-RU')} ₽`

export function plural(n: number, one: string, few: string, many: string) {
  const m10 = n % 10
  const m100 = n % 100
  if (m10 === 1 && m100 !== 11) return one
  if (m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14)) return few
  return many
}

export const fmtDate = (iso: string) =>
  new Date(iso + 'T12:00:00').toLocaleDateString('ru-RU', { day: 'numeric', month: 'long', weekday: 'short' })

export const toISO = (d: Date) => {
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

export const addDays = (iso: string, n: number) => {
  const d = new Date(iso + 'T12:00:00')
  d.setDate(d.getDate() + n)
  return toISO(d)
}

export const daysBetween = (a: string, b: string) =>
  Math.round((new Date(b + 'T12:00:00').getTime() - new Date(a + 'T12:00:00').getTime()) / 86_400_000)

export const INTERESTS: { key: Interest; label: string }[] = [
  { key: 'history', label: 'История Симбирска' },
  { key: 'architecture', label: 'Архитектура и модерн' },
  { key: 'volga_nature', label: 'Панорамы Волги и природа' },
  { key: 'aviation', label: 'Авиация и техника' },
  { key: 'food', label: 'Волжская гастрономия' },
  { key: 'kids', label: 'С детьми' },
]

export const PACES: { key: Pace; label: string; hint: string }[] = [
  { key: 'calm', label: 'Спокойно', hint: '3 места' },
  { key: 'active', label: 'Насыщенно', hint: '5 мест' },
]

export const TRANSPORTS: { key: Transport; label: string }[] = [
  { key: 'walk', label: 'Пешком' },
  { key: 'public', label: 'Автобус и трамвай' },
  { key: 'taxi', label: 'Такси' },
  { key: 'car', label: 'Свой автомобиль' },
]

export const NEEDS: { key: Need; label: string }[] = [
  { key: 'accessible', label: 'Без лестниц, можно с коляской' },
  { key: 'vegetarian', label: 'Вегетарианское меню' },
  { key: 'pets', label: 'С питомцем' },
]

export const MEAL_LABEL = { breakfast: 'Завтрак', lunch: 'Обед', dinner: 'Ужин' } as const

export const BANK_LABEL = { right: 'правый берег', left: 'левый берег' } as const

// Цвета категорий из ТЗ: музеи оранжевый, природа зелёный, авиация индиго, еда коралловый, отели фиолетовый
export const CATEGORY_COLOR: Record<string, string> = {
  museum: '#EA580C',
  architecture: '#D97706',
  monument: '#B45309',
  nature: '#16A34A',
  aviation: '#4F46E5',
  excursion: '#0891B2',
  theatre: '#9333EA',
  restaurant: '#F43F5E',
  hotel: '#7C3AED',
}

export function itemColor(item: ScheduleItem, category?: string) {
  if (item.type === 'restaurant') return CATEGORY_COLOR.restaurant
  return CATEGORY_COLOR[category ?? 'museum'] ?? CATEGORY_COLOR.museum
}

export const STRATEGY_HINT = {
  economy: 'Бесплатные виды и недорогие кафе',
  balanced: 'Экскурсия с гидом, музеи и спектакль',
  comfort: 'Отель выше классом, театр, ужины с панорамой',
} as const

export const CATEGORY_LABEL: Record<string, string> = {
  museum: 'Музей',
  architecture: 'Архитектура',
  monument: 'Памятник',
  nature: 'Волга и парки',
  aviation: 'Авиация',
  excursion: 'Экскурсия с гидом',
  theatre: 'Театр · вечер',
  restaurant: 'Кафе',
  hotel: 'Жильё',
}

// Те же цвета, но темнее: для текста на белом (контраст не ниже 4,5:1)
export const CATEGORY_TEXT: Record<string, string> = {
  museum: '#C2410C',
  architecture: '#B45309',
  monument: '#92400E',
  nature: '#15803D',
  aviation: '#4338CA',
  excursion: '#0E7490',
  theatre: '#7E22CE',
  restaurant: '#BE123C',
  hotel: '#6D28D9',
}

export function duration(min: number) {
  if (min < 60) return `${min} мин`
  const h = min / 60
  const s = Number.isInteger(h) ? String(h) : h.toFixed(1).replace('.', ',')
  return `${s} ${Number.isInteger(h) ? plural(h, 'час', 'часа', 'часов') : 'часа'}`
}

export function priceLabel(rubles: number, per: 'person' | 'group' = 'person') {
  if (rubles === 0) return 'Бесплатно'
  return per === 'group' ? `${rub(rubles)} за группу` : rub(rubles)
}
