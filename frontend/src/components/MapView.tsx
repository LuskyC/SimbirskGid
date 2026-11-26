import { Map as MapIcon, MapPinned } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import type { DayPlan, TripPlan } from '../api'
import { CATEGORY_COLOR, itemColor } from '../format'
import { fitLocation, loadYmaps, widgetUrl, YANDEX_MAPS_KEY, type LngLat } from '../yandexMaps'

const FORK = '<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M3 2v7c0 1.1.9 2 2 2h4a2 2 0 0 0 2-2V2"/><path d="M7 2v20"/><path d="M21 15V2a5 5 0 0 0-5 5v6c0 1.1.9 2 2 2h3Zm0 0v7"/></svg>'

function markerEl(label: number | string | null, color: string, title: string) {
  const el = document.createElement('div')
  el.className = 'num-marker'
  el.style.background = color
  el.title = title
  if (label === null) el.innerHTML = FORK // статичная строка, не пользовательские данные
  else el.textContent = String(label)
  return el
}

// Карта загружается по кнопке: бесплатный тариф Яндекса ограничен числом загрузок в сутки.
// Один раз показав карту, посетитель видит её до конца визита (переключение дней не тратит лимит).
let mapRequested = false

interface Stop { id: string | null; coords: LngLat; label: number | string | null; color: string; title: string }

export function MapView({ plan, day, onOpen }: { plan: TripPlan; day: DayPlan; onOpen: (id: string) => void }) {
  const box = useRef<HTMLDivElement>(null)
  const [state, setState] = useState<'loading' | 'ready' | 'no-key' | 'error'>(YANDEX_MAPS_KEY ? 'loading' : 'no-key')
  const [wanted, setWanted] = useState(mapRequested)

  // Номера как в таймлайне: считаются только места, у кафе значок вилки
  const stops = useMemo<Stop[]>(() => {
    const out: Stop[] = []
    if (plan.hotel) {
      out.push({ id: plan.hotel.hotel_id, coords: [plan.hotel.lon, plan.hotel.lat], label: 'H',
        color: CATEGORY_COLOR.hotel, title: plan.hotel.title })
    }
    let n = 0
    for (const it of day.items) {
      if (it.lat == null || it.lon == null || !it.entity_id) continue
      out.push({ id: it.entity_id, coords: [it.lon, it.lat], label: it.type === 'place' ? ++n : null,
        color: itemColor(it, it.category ?? undefined), title: `${it.start} · ${it.title}` })
    }
    return out
  }, [plan.hotel, day])

  useEffect(() => {
    if (!wanted || !YANDEX_MAPS_KEY || !box.current) return
    let map: { destroy: () => void } | null = null
    let cancelled = false
    loadYmaps()
      .then((ymaps3) => {
        if (cancelled || !box.current) return
        const { YMap, YMapDefaultSchemeLayer, YMapDefaultFeaturesLayer, YMapFeature, YMapMarker } = ymaps3
        const { clientWidth: w, clientHeight: h } = box.current
        const m = new YMap(box.current, { location: fitLocation(stops.map((s) => s.coords), w, h) }, [
          new YMapDefaultSchemeLayer({}),
          new YMapDefaultFeaturesLayer({}),
        ])
        if (stops.length > 1) {
          m.addChild(new YMapFeature({
            geometry: { type: 'LineString', coordinates: stops.map((s) => s.coords) },
            style: { stroke: [{ color: '#C8102Eb3', width: 3, dash: [6, 8] }] },
          }))
        }
        for (const s of stops) {
          m.addChild(new YMapMarker(
            { coordinates: s.coords, onClick: () => s.id && onOpen(s.id) },
            markerEl(s.label, s.color, s.title),
          ))
        }
        map = m
        setState('ready')
      })
      .catch(() => !cancelled && setState('error'))
    return () => {
      cancelled = true
      map?.destroy()
    }
  }, [stops, onOpen, wanted])

  if (!wanted) {
    return (
      <div className="grid h-80 place-items-center rounded-2xl border border-line bg-[linear-gradient(135deg,var(--color-volga-soft),#fff)] p-6 text-center lg:h-[520px]">
        <div className="max-w-xs space-y-3">
          <MapIcon className="mx-auto size-9 text-volga" />
          <p className="text-sm text-muted">Маршрут дня на Яндекс Картах: точки по порядку посещения, отель и кафе.</p>
          <button
            onClick={() => { mapRequested = true; setWanted(true) }}
            className="no-print inline-flex items-center gap-2 rounded-xl bg-volga px-4 py-2 text-sm font-semibold text-white hover:bg-volga-dark"
          >
            <MapPinned className="size-4" /> Показать карту
          </button>
        </div>
      </div>
    )
  }

  if (state === 'no-key' || state === 'error') {
    return <iframe title="Карта маршрута дня" src={widgetUrl(stops.map(s => s.coords))}
      className="h-80 w-full rounded-2xl border border-line lg:h-[520px]" />
  }

  return <div ref={box} aria-label="Карта маршрута дня" className="h-80 overflow-hidden rounded-2xl border border-line lg:h-[520px]" />
}
