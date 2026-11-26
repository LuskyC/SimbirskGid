import { ExternalLink } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { loadYmaps, widgetUrl, YANDEX_MAPS_KEY } from '../yandexMaps'

/** Выбор точки кликом по Яндекс Карте. Без ключа остаются ручной ввод и ссылка на Яндекс Карты. */
export function PointPicker({ lat, lon, onPick }: { lat: number; lon: number; onPick: (lat: number, lon: number) => void }) {
  const box = useRef<HTMLDivElement>(null)
  const marker = useRef<{ update: (p: { coordinates: [number, number] }) => void } | null>(null)
  const pickRef = useRef(onPick)
  useEffect(() => { pickRef.current = onPick }, [onPick])
  const [state, setState] = useState<'loading' | 'ready' | 'no-key' | 'error'>(YANDEX_MAPS_KEY ? 'loading' : 'no-key')
  const [initial] = useState<[number, number]>(() => [lon, lat])

  useEffect(() => {
    if (!YANDEX_MAPS_KEY || !box.current) return
    let map: { destroy: () => void } | null = null
    let cancelled = false
    loadYmaps().then((ymaps3) => {
      if (cancelled || !box.current) return
      const { YMap, YMapDefaultSchemeLayer, YMapDefaultFeaturesLayer, YMapMarker, YMapListener } = ymaps3
      const m = new YMap(box.current, { location: { center: initial, zoom: 16 } }, [
        new YMapDefaultSchemeLayer({}), new YMapDefaultFeaturesLayer({}),
      ])
      const el = document.createElement('div')
      el.className = 'num-marker'
      el.style.background = '#C8102E'
      el.textContent = '•'
      const mk = new YMapMarker({ coordinates: initial, draggable: true,
        onDragEnd: (c: [number, number]) => pickRef.current(round(c[1]), round(c[0])) }, el)
      m.addChild(mk)
      marker.current = mk
      m.addChild(new YMapListener({
        layer: 'any',
        onClick: (_obj: unknown, ev: { coordinates: [number, number] }) => {
          mk.update({ coordinates: ev.coordinates })
          pickRef.current(round(ev.coordinates[1]), round(ev.coordinates[0]))
        },
      }))
      map = m
      setState('ready')
    }).catch(() => !cancelled && setState('error'))
    return () => { cancelled = true; map?.destroy() }
  }, [initial])

  // Ручной ввод координат двигает маркер
  useEffect(() => { marker.current?.update({ coordinates: [lon, lat] }) }, [lat, lon])

  const yandexLink = `https://yandex.ru/maps/?pt=${lon},${lat}&z=17&l=map`
  return (
    <div className="space-y-2">
      <div ref={box} className={`h-64 w-full overflow-hidden rounded-xl border border-line bg-bg ${state === 'ready' || state === 'loading' ? '' : 'hidden'}`} />
      {(state === 'no-key' || state === 'error') && <>
        <iframe src={widgetUrl([[lon, lat]], 16)} title="Точка на Яндекс Картах"
          className="h-64 w-full rounded-xl border border-line" />
        <p className="text-sm text-muted">Чтобы переместить точку, измените широту и долготу.</p>
      </>}
      <a href={yandexLink} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-sm font-medium text-volga hover:underline">
        Открыть точку в Яндекс Картах <ExternalLink className="size-3.5" />
      </a>
    </div>
  )
}

const round = (x: number) => Math.round(x * 1e6) / 1e6
