// Клиент API админки. Сессия в HttpOnly-cookie (скрипт её не видит), CSRF-токен хранится
// только в памяти страницы и отправляется заголовком в каждом изменяющем запросе.

export type Kind = 'place' | 'hotel' | 'restaurant'
export type Role = 'editor' | 'admin'

export interface Me { username: string; role: Role; csrf_token: string; idle_minutes: number }

export interface Meta {
  zones: { value: string; title: string }[]
  place_categories: string[]
  hotel_categories: string[]
  interests: string[]
  meal_types: string[]
  tiers: number[]
  needs_check: string[]
  bounds: { lat: [number, number]; lon: [number, number] }
}

export interface EntitySummary {
  id: string
  kind: Kind
  title: string
  zone: string
  active: boolean
  demo: boolean
  needs_check: string[]
  price_rub: number | null
  rating: number | null
  version: number
  updated_at: string
  updated_by: string | null
}

export interface EntityOut {
  id: string
  kind: Kind
  active: boolean
  version: number
  updated_at: string
  updated_by: string | null
  data: EntityData
}

export interface Hours { weekday: number; open: string | null; close: string | null }
export interface Price {
  adult_rub: number
  reduced_rub: number | null
  checked_at: string | null
  source_url: string | null
  verified: boolean
}

// Поля записи каталога (общие и по видам). Неизвестные поля сервер отклонит.
export interface LinkData { kind: 'book' | 'tickets' | 'site' | 'menu'; title: string; url: string }

export interface PhotoData { url: string; author: string; license: string; source?: string | null }

export interface EntityData {
  id: string
  title: string
  zone: string
  address: string
  lat: number
  lon: number
  hours: Hours[]
  accessible: boolean
  description: string
  tip: string | null
  photos: PhotoData[]
  links: LinkData[]
  reviews: unknown[]
  rating: number
  demo: boolean
  needs_check: string[]
  sources: string[]
  // place
  category?: string
  interests?: string[]
  price?: Price
  duration_min?: number
  price_per?: 'person' | 'group'
  group_max?: number | null
  slot?: 'day' | 'evening'
  months?: number[]
  // hotel
  price_per_night?: Price
  room_capacity?: number
  breakfast_included?: boolean
  affiliate_url?: string | null
  // restaurant
  cuisine?: string
  tier?: number
  avg_bill?: Price
  meal_types?: string[]
  vegetarian?: boolean
}

export interface AuditItem {
  id: number
  at: string
  username: string
  action: string
  entity_id: string | null
  changed: string[]
  ip_masked: string | null
}
export interface AuditDetail extends AuditItem { before: Record<string, unknown> | null; after: Record<string, unknown> | null }

export interface UserOut {
  id: number
  username: string
  role: Role
  active: boolean
  locked: boolean
  created_at: string
  last_login_at: string | null
}
export interface TotpOut { user: UserOut; totp_secret: string; otpauth_uri: string; qr_svg: string }

export interface FieldError { loc: string[]; msg: string }

export class ApiError extends Error {
  status: number
  fields: FieldError[]
  constructor(status: number, message: string, fields: FieldError[] = []) {
    super(message)
    this.status = status
    this.fields = fields
  }
}

let csrf = ''
let onUnauthorized: () => void = () => {}

export function setSession(token: string) { csrf = token }
export function setUnauthorizedHandler(fn: () => void) { onUnauthorized = fn }

const BASE = '/admin-api/v1'

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {}
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (method !== 'GET') headers['X-CSRF-Token'] = csrf
  const r = await fetch(BASE + path, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    credentials: 'same-origin',
    cache: 'no-store',
  })
  if (r.status === 204) return undefined as T
  let data: unknown = null
  try { data = await r.json() } catch { /* пустой ответ */ }
  if (!r.ok) {
    if (r.status === 401 && path !== '/login') onUnauthorized()
    const detail = (data as { detail?: unknown } | null)?.detail
    if (detail && typeof detail === 'object') {
      const d = detail as { message?: string; errors?: FieldError[] }
      throw new ApiError(r.status, d.message ?? 'Ошибка', d.errors ?? [])
    }
    throw new ApiError(r.status, typeof detail === 'string' ? detail : `Ошибка ${r.status}`)
  }
  return data as T
}

const qs = (p: Record<string, string | number | boolean | undefined | null>) => {
  const u = new URLSearchParams()
  for (const [k, v] of Object.entries(p)) if (v !== undefined && v !== null && v !== '' && v !== false) u.set(k, String(v))
  const s = u.toString()
  return s ? `?${s}` : ''
}

export const api = {
  visitors: () => call<{ day: string; visits: number; calculations: number }[]>('GET', '/visitors'),
  me: () => call<Me>('GET', '/me'),
  login: (username: string, password: string, code: string) => call<Me>('POST', '/login', { username, password, code }),
  logout: () => call<void>('POST', '/logout'),
  changePassword: (current_password: string, new_password: string) =>
    call<void>('POST', '/me/password', { current_password, new_password }),
  meta: () => call<Meta>('GET', '/meta'),
  entities: (f: { kind?: string; zone?: string; status?: string; unverified?: boolean; q?: string }) =>
    call<EntitySummary[]>('GET', '/entities' + qs(f)),
  entity: (id: string) => call<EntityOut>('GET', `/entities/${encodeURIComponent(id)}`),
  create: (kind: Kind, data: EntityData) => call<EntityOut>('POST', '/entities', { kind, data }),
  update: (id: string, data: EntityData, version: number) =>
    call<EntityOut>('PUT', `/entities/${encodeURIComponent(id)}`, { data, version }),
  setActive: (id: string, active: boolean, version: number) =>
    call<EntityOut>('POST', `/entities/${encodeURIComponent(id)}/active`, { active, version }),
  audit: (f: { entity_id?: string; username?: string; action?: string; limit?: number; offset?: number }) =>
    call<AuditItem[]>('GET', '/audit' + qs(f)),
  auditDetail: (id: number) => call<AuditDetail>('GET', `/audit/${id}`),
  users: () => call<UserOut[]>('GET', '/users'),
  createUser: (username: string, role: Role, password: string) =>
    call<TotpOut>('POST', '/users', { username, role, password }),
  patchUser: (id: number, patch: { role?: Role; active?: boolean }) => call<UserOut>('PATCH', `/users/${id}`, patch),
  reset2fa: (id: number) => call<TotpOut>('POST', `/users/${id}/reset-2fa`),
  unlock: (id: number) => call<UserOut>('POST', `/users/${id}/unlock`),
  uploadPhoto: async (file: File) => {
    const r = await fetch(BASE + '/photos', {
      method: 'POST', body: file, credentials: 'same-origin', cache: 'no-store',
      headers: { 'Content-Type': file.type || 'application/octet-stream', 'X-CSRF-Token': csrf },
    })
    let data: unknown = null
    try { data = await r.json() } catch { /* пустой ответ */ }
    if (!r.ok) {
      if (r.status === 401) onUnauthorized()
      const detail = (data as { detail?: unknown } | null)?.detail
      throw new ApiError(r.status, typeof detail === 'string' ? detail : r.status === 413 ? 'Файл больше 8 МБ' : `Ошибка ${r.status}`)
    }
    return data as { url: string; width: number; height: number }
  },
}
