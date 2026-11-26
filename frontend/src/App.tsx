import { useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { api } from './api'
import { BrandMark } from './components/BrandMark'
import { HowItWorks, Ideas, PlacesShowcase } from './components/HomeSections'
import { LegalPage } from './components/LegalPage'
import { PlaceModal } from './components/PlaceModal'
import { PlanView } from './components/PlanView'
import { TripComposer } from './components/TripComposer'
import { useApp } from './store'

const TOKEN_RX = /^#\/plan\/([A-Za-z0-9_-]{16,64})$/

function tokenFromHash() {
  return TOKEN_RX.exec(window.location.hash)?.[1] ?? null
}

function legalFromHash(): 'privacy' | 'terms' | 'licenses' | null {
  const h = window.location.hash
  return h === '#/privacy' ? 'privacy' : h === '#/terms' ? 'terms' : h === '#/licenses' ? 'licenses' : null
}

const NAV = [
  { id: 'how', label: 'Как это работает' },
  { id: 'places', label: 'Что посмотреть' },
  { id: 'ideas', label: 'Идеи поездок' },
]

export function Logo({ onClick }: { onClick?: () => void }) {
  return (
    <a href="#/" onClick={onClick} className="flex items-center gap-3 text-ink" aria-label="Симбирск Гид, на главную">
      <BrandMark size={46} className="shrink-0" />
      <span className="flex flex-col leading-tight">
        <span className="text-xl font-extrabold tracking-tight">Симбирск <span className="text-volga">Гид</span></span>
        <span className="text-xs font-medium text-muted">путешествие в вашем бюджете</span>
      </span>
    </a>
  )
}

export default function App() {
  const { result, token, setResult, reset } = useApp()
  const [hashToken, setHashToken] = useState(tokenFromHash)
  const [legal, setLegal] = useState(legalFromHash)
  const [openId, setOpenId] = useState<string | null>(null)
  const [example, setExample] = useState<{ text: string; nonce: number } | null>(null)

  useEffect(() => {
    const onHash = () => { setHashToken(tokenFromHash()); setLegal(legalFromHash()) }
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  // Открытие сохранённого плана по ссылке
  const saved = useQuery({
    queryKey: ['plans', hashToken],
    queryFn: () => api.getPlans(hashToken!),
    enabled: !!hashToken && hashToken !== token,
    retry: false,
  })
  useEffect(() => {
    if (saved.data && hashToken) setResult(hashToken, saved.data)
  }, [saved.data, hashToken, setResult])

  const showPlan = !!hashToken && !!result
  const home = !legal && !showPlan && !hashToken

  useEffect(() => {
    window.scrollTo({ top: 0 })
  }, [showPlan, legal])

  const goTo = (id: string) => {
    const scroll = () => document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    if (home) scroll()
    else { window.location.hash = '#/'; setTimeout(scroll, 150) }
  }

  return (
    <div className="flex min-h-dvh flex-col">
      <header className="no-print sticky top-0 z-40 border-b border-[#E0E0E0] bg-white shadow-[0_2px_14px_rgb(20_20_20/0.07)]">
        <div className="h-1 bg-gradient-to-r from-navy via-volga to-sun" aria-hidden />
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 py-3">
          <Logo onClick={() => reset()} />
          <nav aria-label="Разделы" className="hidden items-center gap-1 md:flex">
            {NAV.map((n) => (
              <button key={n.id} type="button" onClick={() => goTo(n.id)}
                className="min-h-11 rounded-xl px-3.5 text-[15px] font-semibold text-[#2E2E2E] hover:bg-volga-soft/60 hover:text-volga">
                {n.label}
              </button>
            ))}
          </nav>
        </div>
      </header>

      <main className="flex-1">
        {hashToken && saved.isLoading && <p className="mx-auto max-w-6xl px-4 py-8 text-muted">Открываю сохранённый план…</p>}
        {hashToken && saved.isError && !result && (
          <div className="mx-auto max-w-6xl px-4 py-8">
            <p role="alert" className="rounded-2xl bg-red-50 p-4 text-red-700">
              План по этой ссылке не найден или срок его хранения истёк. <a href="#/" className="underline">Соберите новый</a>.
            </p>
          </div>
        )}
        {legal ? (
          <div className="mx-auto max-w-6xl px-4 py-8">
            <LegalPage kind={legal} onBack={() => { window.location.hash = '#/' }} />
          </div>
        ) : showPlan ? (
          <div className="mx-auto max-w-6xl px-4 py-6 sm:py-8">
            <PlanView onBack={() => { window.location.hash = '#/' }} />
          </div>
        ) : !hashToken && (
          <>
            <TripComposer example={example} onPlanned={(t) => { window.location.hash = `#/plan/${t}` }} />
            <HowItWorks />
            <PlacesShowcase onOpen={setOpenId} />
            <Ideas onPick={(q) => setExample({ text: q, nonce: Date.now() })} />
          </>
        )}
      </main>

      <footer className="no-print bg-navy px-4 py-11 text-sm leading-relaxed text-[#D0D0D0]">
        <div className="mx-auto flex max-w-6xl flex-wrap justify-between gap-x-12 gap-y-6">
          <div className="flex max-w-xl flex-col gap-1.5">
            <span className="flex items-center gap-2.5 text-lg font-extrabold text-white">
              <BrandMark size={34} rim="#FFFFFF" /> <span>Симбирск <span className="text-sun">Гид</span></span>
            </span>
            <span>Регистрация не нужна. Мы не собираем имя, телефон и почту. Cookies не используются.</span>
            <span className="text-xs text-[#A8A8A8]">
              Фото: Wikimedia Commons, лицензии CC BY и CC BY-SA. Первый экран — Vyacheslav Bukharov (CC BY-SA 4.0).
              Авторы всех фото — на странице «Лицензии и источники».
            </span>
          </div>
          <nav aria-label="Документы" className="flex flex-col gap-1.5">
            <a href="#/privacy" className="text-white underline-offset-2 hover:underline">Политика конфиденциальности</a>
            <a href="#/terms" className="text-white underline-offset-2 hover:underline">Условия использования</a>
            <a href="#/licenses" className="text-white underline-offset-2 hover:underline">Лицензии и источники</a>
          </nav>
        </div>
        <p className="mx-auto mt-8 max-w-6xl border-t border-white/15 pt-5 text-xs leading-relaxed text-[#B0B0B0]">
          <strong className="font-semibold text-[#D0D0D0]">Отказ от ответственности.</strong> Планы и сметы носят
          справочный характер и не являются публичной офертой. Цены, часы работы, расписания и наличие мест взяты из
          открытых источников и могут отличаться от действительных на дату поездки, время в пути указано примерно.
          Мы не туроператор: не продаём услуги, не бронируем и не принимаем оплату. Бронирование и покупка проходят
          на сайтах партнёров по их правилам и ценам. Перед поездкой уточняйте сведения у организаций.{' '}
          <a href="#/terms" className="text-white underline underline-offset-2">Подробнее в условиях</a>
        </p>
      </footer>

      {openId && <PlaceModal id={openId} onClose={() => setOpenId(null)} />}
    </div>
  )
}
