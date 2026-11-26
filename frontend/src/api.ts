// Типы и клиент API. Повторяют модели бэкенда (app/models.py).

export type Interest = 'history' | 'architecture' | 'volga_nature' | 'aviation' | 'food' | 'kids'
export type Pace = 'calm' | 'active'
export type Transport = 'walk' | 'public' | 'taxi' | 'car'
export type Need = 'accessible' | 'vegetarian' | 'pets'
export type StrategyKey = 'economy' | 'balanced' | 'comfort'

export interface TripRequest {
  budget_rub: number
  date_from: string
  date_to: string
  adults: number
  children: number
  budget_includes_travel?: boolean
  arrival_time?: string | null
  departure_time?: string | null
  interests: Interest[]
  pace: Pace
  transport: Transport
  needs: Need[]
}

export interface ParsedTrip {
  budget_rub?: number | null
  date_from?: string | null
  date_to?: string | null
  adults?: number | null
  children?: number | null
  interests?: Interest[]
  pace?: Pace | null
  transport?: Transport | null
  needs?: Need[]
  arrival_time?: string | null
  departure_time?: string | null
  clarifying_question?: string | null
}

export interface ScheduleItem {
  start: string
  end: string
  type: 'place' | 'restaurant' | 'transfer'
  entity_id: string | null
  title: string
  meal: 'breakfast' | 'lunch' | 'dinner' | null
  cost_rub: number
  travel_min: number
  note: string | null
  lat: number | null
  lon: number | null
  category: string | null
}

export interface DayPlan {
  day_number: number
  date: string
  zone: 'center' | 'zasviyazhye' | 'zavolzhye'
  bank: 'right' | 'left'
  theme: string
  items: ScheduleItem[]
  transport_rub: number
}

export interface Breakdown {
  accommodation_rub: number
  food_rub: number
  tickets_rub: number
  transport_rub: number
  reserve_rub: number
}

export interface TripPlan {
  plan_id: string
  strategy: StrategyKey
  title: string
  summary: string
  variant: number
  route_title: string
  hotel: {
    hotel_id: string
    title: string
    nights: number
    rooms: number
    cost_per_night_rub: number
    cost_total_rub: number
    lat: number
    lon: number
    category: string
  } | null
  days: DayPlan[]
  budget_limit_rub: number
  breakdown: Breakdown
  total_rub: number
  remaining_rub: number
  has_demo_data: boolean
}

export interface PlanningResult {
  request: TripRequest
  plans: TripPlan[]
  unavailable: { strategy: StrategyKey; title: string; extra_needed_rub: number }[]
  deficit: { message: string; min_budget_rub: number; suggestions: string[] } | null
}

export interface OpeningHours { weekday: number; open: string | null; close: string | null }
export interface Price { adult_rub: number; reduced_rub: number | null; checked_at: string | null; source_url: string | null; verified: boolean }

export interface Entity {
  id: string
  kind: 'place' | 'hotel' | 'restaurant'
  title: string
  zone: DayPlan['zone']
  address: string
  lat: number
  lon: number
  hours: OpeningHours[]
  accessible: boolean
  description: string
  tip: string | null
  photos: Photo[]
  links: Link[]
  affiliate_url?: string | null
  reviews: { rating: number; text: string; created_at: string; source: string }[]
  rating: number
  demo: boolean
  needs_check: string[]
  sources: string[]
  category?: string
  price?: Price
  price_per_night?: Price
  avg_bill?: Price
  duration_min?: number
  price_per?: 'person' | 'group'
  group_max?: number | null
  slot?: 'day' | 'evening'
  cuisine?: string
  breakfast_included?: boolean
}

export interface Photo { url: string; author: string; license: string; source?: string | null }

export interface PlaceCard {
  id: string
  title: string
  category: string
  interests: Interest[]
  price_rub: number
  price_per: 'person' | 'group'
  group_max: number | null
  duration_min: number
  rating: number
  slot: 'day' | 'evening'
  short: string
  photo: Photo | null
}

export interface Link { kind: 'book' | 'tickets' | 'site' | 'menu'; title: string; url: string }

export interface EntityExtra {
  kind: 'place' | 'hotel' | 'restaurant'
  title: string
  address: string
  demo: boolean
  photo: Photo | null
  links: Link[]
}

export interface CatalogSummary { places: PlaceCard[]; entities: Record<string, EntityExtra> }

export interface HotelOption {
  hotel_id: string
  title: string
  category: string
  zone: string
  rating: number
  breakfast_included: boolean
  cost_total_rub: number
  delta_rub: number
  fits: boolean
  unverified: boolean
}

export interface Alternative { entity_id: string; title: string; cost_rub: number; delta_rub: number; fits: boolean }

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(path, {
      ...init,
      headers: init?.body ? { 'Content-Type': 'application/json' } : undefined,
      credentials: 'omit',
      referrerPolicy: 'no-referrer',
    })
  } catch {
    throw new ApiError(0, 'Нет связи с сервером. Проверьте интернет и попробуйте ещё раз.')
  }
  if (!res.ok) {
    let msg = 'Что-то пошло не так. Попробуйте ещё раз.'
    try {
      const body = await res.json()
      if (typeof body?.detail === 'string') msg = body.detail
    } catch { /* тело не JSON */ }
    throw new ApiError(res.status, msg)
  }
  if (res.status === 204) return undefined as T
  return res.json() as Promise<T>
}

export const api = {
  health: () => request<{ status: string; ai_mode: string }>('/api/v1/health'),
  parse: (text: string) => request<ParsedTrip>('/api/v1/parse', { method: 'POST', body: JSON.stringify({ text }) }),
  createPlans: (req: TripRequest) =>
    request<{ token: string; result: PlanningResult }>('/api/v1/plans', { method: 'POST', body: JSON.stringify(req) }),
  getPlans: (token: string) => request<PlanningResult>(`/api/v1/plans/${encodeURIComponent(token)}`),
  alternatives: (token: string, planId: string, day: number, idx: number) =>
    request<Alternative[]>(
      `/api/v1/plans/${encodeURIComponent(token)}/alternatives?` +
        new URLSearchParams({ plan_id: planId, day_number: String(day), item_index: String(idx) }),
    ),
  swap: (token: string, body: { plan_id: string; day_number: number; item_index: number; entity_id: string }) =>
    request<PlanningResult>(`/api/v1/plans/${encodeURIComponent(token)}/swap`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  hotels: (token: string, planId: string) =>
    request<HotelOption[]>(
      `/api/v1/plans/${encodeURIComponent(token)}/hotels?` + new URLSearchParams({ plan_id: planId }),
    ),
  changeHotel: (token: string, body: { plan_id: string; hotel_id: string }) =>
    request<PlanningResult>(`/api/v1/plans/${encodeURIComponent(token)}/hotel`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  deletePlans: (token: string) =>
    request<void>(`/api/v1/plans/${encodeURIComponent(token)}`, { method: 'DELETE' }),
  entity: (id: string) => request<Entity>(`/api/v1/places/${encodeURIComponent(id)}`),
  catalog: () => request<CatalogSummary>('/api/v1/catalog/summary'),
}
