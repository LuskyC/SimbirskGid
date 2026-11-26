// Загрузка JavaScript API Яндекс Карт v3.
// Ключ берётся из VITE_YANDEX_MAPS_API_KEY (frontend/.env.local, в git не попадает).
// Ключ JS API виден в браузере по определению, поэтому в кабинете разработчика Яндекса
// его нужно ограничить доменом сайта (HTTP Referer).

/* eslint-disable @typescript-eslint/no-explicit-any */
declare global {
  interface Window {
    ymaps3?: any
  }
}

export const YANDEX_MAPS_KEY: string = (import.meta.env.VITE_YANDEX_MAPS_API_KEY ?? '').trim()

let loading: Promise<any> | null = null

export function loadYmaps(): Promise<any> {
  if (!YANDEX_MAPS_KEY) return Promise.reject(new Error('no-key'))
  if (window.ymaps3) return window.ymaps3.ready.then(() => window.ymaps3)
  loading ??= new Promise((resolve, reject) => {
    const s = document.createElement('script')
    s.src = `https://api-maps.yandex.ru/v3/?apikey=${encodeURIComponent(YANDEX_MAPS_KEY)}&lang=ru_RU`
    s.async = true
    s.referrerPolicy = 'strict-origin'
    const fail = () => {
      clearTimeout(timer)
      loading = null
      s.remove()
      reject(new Error('load-failed'))
    }
    const timer = window.setTimeout(fail, 12000)
    s.onload = () => {
      if (!window.ymaps3?.ready) return fail()
      window.ymaps3.ready.then(() => { clearTimeout(timer); resolve(window.ymaps3) }, fail)
    }
    s.onerror = fail
    document.head.appendChild(s)
  })
  return loading
}

export type LngLat = [number, number]

export function widgetUrl(points: LngLat[], zoom?: number) {
  const location = fitLocation(points, 380, 320)
  const params = new URLSearchParams({
    ll: location.center.join(','), z: String(zoom ?? location.zoom), l: 'map',
    pt: points.map(([lon, lat], i) => `${lon},${lat},pm2rdm${i + 1}`).join('~'),
  })
  return `https://yandex.ru/map-widget/v1/?${params}`
}

/** Центр и масштаб, при которых все точки помещаются в окно карты (проекция Меркатора). */
export function fitLocation(points: LngLat[], width: number, height: number): { center: LngLat; zoom: number } {
  if (points.length === 0) return { center: [48.404, 54.3175], zoom: 13 }
  if (points.length === 1) return { center: points[0], zoom: 15 }
  const lngs = points.map((p) => p[0])
  const lats = points.map((p) => p[1])
  const minLng = Math.min(...lngs), maxLng = Math.max(...lngs)
  const minLat = Math.min(...lats), maxLat = Math.max(...lats)
  const merc = (lat: number) => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360))
  const unmerc = (y: number) => (Math.atan(Math.exp(y)) - Math.PI / 4) * (360 / Math.PI)
  const lngSpan = Math.max(maxLng - minLng, 0.002)
  const latSpan = Math.max(((merc(maxLat) - merc(minLat)) * 180) / Math.PI, 0.002)
  const pad = 0.75
  const zx = Math.log2((width * pad * 360) / (lngSpan * 256))
  const zy = Math.log2((height * pad * 360) / (latSpan * 256))
  const zoom = Math.max(9, Math.min(16, Math.floor(Math.min(zx, zy))))
  return { center: [(minLng + maxLng) / 2, unmerc((merc(minLat) + merc(maxLat)) / 2)], zoom }
}
