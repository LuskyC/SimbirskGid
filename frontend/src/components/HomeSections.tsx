import { Clock, ImageOff, Star } from 'lucide-react'
import { useMemo, useState } from 'react'
import type { PlaceCard } from '../api'
import { useCatalog } from '../catalog'
import { CATEGORY_LABEL, CATEGORY_TEXT, duration, plural, priceLabel } from '../format'

const STEPS = [
  { title: 'Расскажите о поездке', text: 'Своими словами или в форме. Если чего-то не хватает, помощник переспросит прямо в чате.' },
  { title: 'Сравните три варианта', text: 'Эконом, сбалансированный и комфорт. В каждом до трёх маршрутов с разными местами и выбор отеля.' },
  { title: 'Идите по маршруту', text: 'План по дням на Яндекс Картах, смета до рубля, ссылка для попутчиков и PDF для печати.' },
]

export function HowItWorks() {
  return (
    <section id="how" className="scroll-mt-24 px-4 pt-20 pb-4">
      <div className="mx-auto max-w-6xl">
        <h2 className="text-3xl font-extrabold tracking-tight sm:text-[38px]">Как это работает</h2>
        <ol className="mt-7 grid gap-5 md:grid-cols-3">
          {STEPS.map((s, i) => (
            <li key={s.title} className="flex flex-col gap-3 rounded-[20px] border border-line bg-card p-6">
              <span className="grid size-12 place-items-center rounded-[14px] bg-volga-soft text-[22px] font-extrabold text-volga">{i + 1}</span>
              <h3 className="text-xl font-extrabold">{s.title}</h3>
              <p className="leading-relaxed text-body">{s.text}</p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  )
}

type TabKey = 'all' | 'free' | 'museum' | 'excursion' | 'aviation' | 'evening' | 'nature'
const TABS: { key: TabKey; label: string; test: (p: PlaceCard) => boolean }[] = [
  { key: 'all', label: 'Все', test: () => true },
  { key: 'free', label: 'Бесплатно', test: (p) => p.price_rub === 0 },
  { key: 'museum', label: 'Музеи', test: (p) => p.category === 'museum' },
  { key: 'excursion', label: 'Экскурсии с гидом', test: (p) => p.category === 'excursion' },
  { key: 'aviation', label: 'Авиация', test: (p) => p.category === 'aviation' || p.interests.includes('aviation') },
  { key: 'nature', label: 'Волга и парки', test: (p) => p.category === 'nature' },
  { key: 'evening', label: 'Вечером', test: (p) => p.slot === 'evening' },
]
const PAGE = 8

export function PlaceTile({ p, onOpen }: { p: PlaceCard; onOpen: (id: string) => void }) {
  const color = CATEGORY_TEXT[p.category] ?? '#A50D26'
  return (
    <article className="lift flex flex-col overflow-hidden rounded-[20px] border border-line bg-card">
      <button type="button" onClick={() => onOpen(p.id)} className="flex flex-1 flex-col text-left"
        aria-label={`${p.title}: подробнее`}>
        <div className="relative h-44 bg-line">
          {p.photo ? (
            <img src={p.photo.url} alt="" loading="lazy" className="size-full object-cover" />
          ) : (
            <span className="grid size-full place-items-center bg-[#EEEEEE] text-muted">
              <ImageOff className="size-8" aria-hidden />
            </span>
          )}
          <span className="absolute top-3 left-3 rounded-full bg-white/95 px-2.5 py-1 text-xs font-bold" style={{ color }}>
            {CATEGORY_LABEL[p.category] ?? 'Место'}
          </span>
          <span className="absolute right-3 bottom-3 rounded-[10px] bg-navy px-3 py-1.5 text-sm font-extrabold text-white">
            {priceLabel(p.price_rub, p.price_per)}
          </span>
        </div>
        <div className="flex flex-1 flex-col gap-2 p-4 pb-4.5">
          <h3 className="text-lg leading-tight font-extrabold">{p.title}</h3>
          <p className="line-clamp-3 text-sm leading-relaxed text-body">{p.short}</p>
          <div className="mt-auto flex gap-4 pt-2 text-[13px] font-semibold text-muted">
            <span className="flex items-center gap-1"><Star className="size-3.5 fill-sun-dark text-sun-dark" aria-hidden />
              <span className="sr-only">Рейтинг</span>{p.rating.toFixed(1).replace('.', ',')}</span>
            <span className="flex items-center gap-1"><Clock className="size-3.5" aria-hidden />{duration(p.duration_min)}</span>
          </div>
        </div>
      </button>
    </article>
  )
}

export function PlacesShowcase({ onOpen }: { onOpen: (id: string) => void }) {
  const { data, isLoading } = useCatalog()
  const [tab, setTab] = useState<TabKey>('all')
  const [shown, setShown] = useState(PAGE)

  const list = useMemo(() => {
    const t = TABS.find((x) => x.key === tab)!
    // Сначала места с фото и высоким рейтингом
    return data.places.filter(t.test).sort((a, b) => Number(!!b.photo) - Number(!!a.photo) || b.rating - a.rating)
  }, [data.places, tab])

  return (
    <section id="places" className="scroll-mt-24 px-4 pt-16 pb-4">
      <div className="mx-auto max-w-6xl">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h2 className="text-3xl font-extrabold tracking-tight sm:text-[38px]">Что посмотреть</h2>
            <p className="mt-2 text-body sm:text-[17px]">
              Бесплатные места, музеи, экскурсии с гидом и театр: всё это попадает в планы.
            </p>
          </div>
          {data.places.length > 0 && (
            <span className="font-bold text-volga">
              В каталоге {data.places.length} {plural(data.places.length, 'место', 'места', 'мест')}
            </span>
          )}
        </div>
        <div role="tablist" aria-label="Категории мест" className="mt-6 flex flex-wrap gap-2.5">
          {TABS.map((t) => {
            const on = t.key === tab
            return (
              <button key={t.key} type="button" role="tab" aria-selected={on}
                onClick={() => { setTab(t.key); setShown(PAGE) }}
                className={`min-h-11 rounded-full border px-4.5 text-[15px] font-bold transition ${
                  on ? 'border-navy bg-navy text-white' : 'border-[#D4D4D4] bg-white text-[#2E2E2E] hover:border-volga'}`}>
                {t.label}
              </button>
            )
          })}
        </div>
        {isLoading ? (
          <p className="mt-6 text-muted">Загружаю места…</p>
        ) : (
          <div role="tabpanel" className="mt-6 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {list.slice(0, shown).map((p) => <PlaceTile key={p.id} p={p} onOpen={onOpen} />)}
          </div>
        )}
        {list.length > shown && (
          <div className="mt-6 flex justify-center">
            <button type="button" onClick={() => setShown((n) => n + PAGE)}
              className="min-h-12 rounded-xl border-[1.5px] border-volga px-6 font-bold text-volga hover:bg-volga-soft">
              Показать ещё {Math.min(PAGE, list.length - shown)}
            </button>
          </div>
        )}
      </div>
    </section>
  )
}

const IDEAS = [
  { img: '/photos/idea-history.jpg', badge: '2 дня · 20 000 ₽', title: 'История и Волга на выходные',
    query: 'Мы вдвоём на выходные, есть 20 тысяч, любим историю' },
  { img: '/photos/idea-city.jpg', badge: '1 день · 5 000 ₽', title: 'Город и самолёты за один день',
    query: 'Еду один на 1 день, 5000 ₽, хочу посмотреть самолёты' },
  { img: '/photos/idea-family.jpg', badge: '3 дня · 45 000 ₽', title: 'Спокойно, с ребёнком',
    query: 'Семья с ребёнком на 3 дня, 45 тысяч, спокойно и без спешки' },
]

export function Ideas({ onPick }: { onPick: (query: string) => void }) {
  return (
    <section id="ideas" className="scroll-mt-24 px-4 pt-16 pb-20">
      <div className="mx-auto max-w-6xl">
        <h2 className="text-3xl font-extrabold tracking-tight sm:text-[38px]">Не знаете, с чего начать?</h2>
        <p className="mt-2 text-body sm:text-[17px]">Нажмите на идею: помощник подставит запрос и сразу соберёт варианты.</p>
        <div className="mt-6 grid gap-5 md:grid-cols-3">
          {IDEAS.map((i) => (
            <button key={i.title} type="button" onClick={() => onPick(i.query)}
              className="lift relative block h-72 overflow-hidden rounded-[22px] text-left text-white">
              <img src={i.img} alt="" loading="lazy" className="absolute inset-0 size-full object-cover" />
              <span className="absolute inset-0 bg-gradient-to-b from-transparent from-25% to-[rgb(20_20_20/0.9)]" aria-hidden />
              <span className="absolute inset-x-5 bottom-5 flex flex-col gap-2">
                <span className="self-start rounded-full bg-sun px-3 py-1 text-[13px] font-extrabold text-ink">{i.badge}</span>
                <span className="text-[23px] leading-tight font-extrabold">{i.title}</span>
                <span className="text-sm text-[#E6E6E6]">«{i.query}»</span>
              </span>
            </button>
          ))}
        </div>
      </div>
    </section>
  )
}
