import { useMutation } from '@tanstack/react-query'
import {
  Accessibility, ArrowRight, Bus, Check, ChevronDown, Minus, PenLine, Plus, RotateCcw, Send, SlidersHorizontal,
  Sparkles, Timer,
} from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode, type Ref } from 'react'
import { api, ApiError } from '../api'
import { buildContext, MAX_QUESTIONS, MAX_TURNS, type Turn } from '../chat'
import { addDays, daysBetween, INTERESTS, NEEDS, PACES, plural, rub, toISO, TRANSPORTS } from '../format'
import { toRequest, useApp } from '../store'
import { budgetProblem, cleanBudgetInput, routeEnd, routeStart, timeProblem } from '../tripLimits'

function Chip({ active, onClick, children }: { active: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={`min-h-11 rounded-full border px-4 text-sm font-medium transition ${
        active
          ? 'border-navy bg-navy text-white shadow-sm'
          : 'border-slate-300 bg-white text-ink hover:border-volga hover:bg-volga-soft/50'
      }`}
    >
      {children}
    </button>
  )
}

function MiniStepper({ label, value, min, max, onChange }: {
  label: string; value: number; min: number; max: number; onChange: (v: number) => void
}) {
  return (
    <div className="flex items-center justify-between gap-2">
      <span className="text-sm font-semibold text-ink">{label}</span>
      <div className="flex items-center gap-1.5">
        <button type="button" aria-label={`Уменьшить: ${label}`} disabled={value <= min}
          onClick={() => onChange(value - 1)}
          className="grid size-8 place-items-center rounded-lg border border-slate-300 bg-white hover:border-volga disabled:opacity-40">
          <Minus className="size-4" />
        </button>
        <span className="w-5 text-center font-bold tabular-nums" aria-live="polite">{value}</span>
        <button type="button" aria-label={`Увеличить: ${label}`} disabled={value >= max}
          onClick={() => onChange(value + 1)}
          className="grid size-8 place-items-center rounded-lg border border-slate-300 bg-white hover:border-volga disabled:opacity-40">
          <Plus className="size-4" />
        </button>
      </div>
    </div>
  )
}

const spaced = (n: number) => n.toLocaleString('ru-RU').replace(/\u00a0|\u202f/g, ' ')

/** Поле бюджета: принимает любое целое число, пока поле в фокусе — только цифры, иначе с пробелами. */
function BudgetField({ value, onChange, problem, perDay }: {
  value: number; onChange: (v: number) => void; problem: string | null; perDay: number
}) {
  const [draft, setDraft] = useState<string | null>(null)
  const shown = draft ?? (value ? spaced(value) : '')
  return (
    <label className="col-span-2 flex min-w-0 flex-col gap-1 rounded-2xl bg-bg px-4 py-2.5 focus-within:ring-2 focus-within:ring-volga lg:col-span-1">
      <span className="text-xs font-semibold text-muted">Бюджет на месте</span>
      <span className="flex min-w-0 items-baseline gap-1.5">
        <input type="text" inputMode="numeric" autoComplete="off" value={shown} placeholder="20 000"
          aria-label="Бюджет в рублях" aria-invalid={!!problem} aria-describedby="budget-hint"
          onFocus={(e) => {
            // Убираем пробелы и выделяем сумму: новое число заменит старое, а не допишется к нему
            const el = e.currentTarget
            setDraft(value ? String(value) : '')
            requestAnimationFrame(() => el.select())
          }}
          onBlur={() => setDraft(null)}
          onChange={(e) => {
            const digits = cleanBudgetInput(e.target.value)
            setDraft(digits)
            onChange(digits ? Number(digits) : 0)
          }}
          className="w-full min-w-0 bg-transparent text-xl font-extrabold tabular-nums outline-none placeholder:text-slate-400" />
        <span className="shrink-0 text-lg text-muted">₽</span>
      </span>
      <span id="budget-hint" className={`truncate text-xs ${problem ? 'font-semibold text-red-700' : 'text-muted'}`}>
        {problem ?? `≈ ${rub(perDay)} в день на человека`}
      </span>
    </label>
  )
}

function TimeField({ label, value, onChange, note }: {
  label: string; value: string; onChange: (v: string) => void; note: string
}) {
  return (
    <span className="mt-1 flex min-w-0 flex-col gap-1 border-t border-[#E4E4E4] pt-2">
      <span className="text-xs font-semibold text-muted">{label}</span>
      <input type="time" step={300} value={value} aria-label={label}
        onChange={(e) => onChange(e.target.value)}
        className="w-full min-w-0 rounded-lg border border-[#E4E4E4] bg-white px-2 py-1 text-[15px] font-bold tabular-nums outline-none focus-visible:ring-2 focus-visible:ring-volga" />
      <span className="truncate text-xs text-muted">{note}</span>
    </span>
  )
}

function Section({ icon, title, children }: { icon: ReactNode; title: string; children: ReactNode }) {
  return (
    <fieldset className="space-y-3">
      <legend className="mb-3 flex items-center gap-2 text-sm font-bold text-ink">
        <span className="text-volga">{icon}</span>
        {title}
      </legend>
      {children}
    </fieldset>
  )
}

function AskBox({ id, label, value, onChange, onSubmit, placeholder, button, hint, pending, maxLength, quiet,
  inputRef, className = '' }: {
  id: string; label: string; value: string; onChange: (v: string) => void; onSubmit: () => void
  placeholder: string; button: string; hint?: string; pending: boolean; maxLength: number; quiet?: boolean
  inputRef?: Ref<HTMLTextAreaElement>; className?: string
}) {
  return (
    <form className={className} onSubmit={(e) => { e.preventDefault(); onSubmit() }}>
      <label htmlFor={id} className={`mb-3 flex items-center gap-2.5 font-extrabold text-ink ${quiet ? 'text-sm' : 'text-lg'}`}>
        {!quiet && (
          <span className="grid size-8 place-items-center rounded-full bg-sun" aria-hidden>
            <PenLine className="size-4" />
          </span>
        )}
        {label}
      </label>
      <div className={`rounded-2xl p-3 ${quiet ? 'border-2 border-slate-300 bg-white focus-within:border-sun' : `ask-box ${value ? '' : 'ask-idle'}`}`}>
        <textarea
          id={id}
          ref={inputRef}
          value={value}
          rows={quiet ? 1 : 3}
          onChange={(e) => onChange(e.target.value.slice(0, maxLength))}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); onSubmit() }
          }}
          maxLength={maxLength}
          autoComplete="off"
          aria-describedby={hint ? `${id}-hint` : undefined}
          placeholder={placeholder}
          className={`w-full resize-none border-0 bg-transparent px-1 leading-snug text-ink outline-none placeholder:text-slate-500 focus-visible:outline-none ${
            quiet ? 'min-h-10 text-base' : 'min-h-[5.5rem] text-lg sm:text-[19px]'}`}
        />
        <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
          <span id={`${id}-hint`} className="px-1 text-[13px] text-muted">{hint}</span>
          <button type="submit" disabled={pending || !value.trim()}
            className={`inline-flex items-center justify-center gap-2 rounded-xl px-5 font-extrabold transition disabled:cursor-not-allowed disabled:opacity-60 max-sm:w-full ${
              quiet ? 'min-h-11 bg-volga text-white hover:bg-volga-dark'
                : 'min-h-[52px] bg-sun text-ink shadow-[0_6px_16px_rgb(242_184_62/0.4)] hover:bg-sun-dark'}`}>
            {pending ? 'Разбираю…' : button}
            {quiet ? <Send className="size-4" /> : <ArrowRight className="size-5" />}
          </button>
        </div>
      </div>
    </form>
  )
}

export function TripComposer({ onPlanned, example }: {
  onPlanned: (token: string) => void
  example?: { text: string; nonce: number } | null
}) {
  const { form, setForm, applyParsed, setResult, reset } = useApp()
  const [text, setText] = useState('')
  const [turns, setTurns] = useState<Turn[]>([])
  const [moreOpen, setMoreOpen] = useState(false)
  const answerRef = useRef<HTMLTextAreaElement>(null)
  const askRef = useRef<HTMLElement>(null)

  const parse = useMutation({ mutationFn: api.parse })

  const plan = useMutation({
    mutationFn: () => api.createPlans(toRequest(form)),
    onSuccess: ({ token, result }) => {
      reset()
      setResult(token, result)
      onPlanned(token)
    },
  })

  const last = turns[turns.length - 1]
  const waitingAnswer = !!last && last.role === 'assistant' && !!last.question

  useEffect(() => {
    if (waitingAnswer) answerRef.current?.focus({ preventScroll: true })
  }, [waitingAnswer, turns.length])

  const send = (raw: string, fresh = false) => {
    const t = raw.trim()
    if (!t || parse.isPending) return
    const history: Turn[] = [...(fresh ? [] : turns), { role: 'user', text: t }]
    const asked = history.filter((x) => x.role === 'assistant' && x.question).length
    setTurns(history)
    setText('')
    parse.mutate(buildContext(history), {
      onSuccess: (p) => {
        applyParsed(p)
        const got: string[] = []
        if (p.budget_rub) got.push(`бюджет ${rub(p.budget_rub)}`)
        if (p.date_from && p.date_to) {
          const d = daysBetween(p.date_from, p.date_to) + 1
          got.push(`${d} ${plural(d, 'день', 'дня', 'дней')}`)
        }
        if (p.adults) got.push(`${p.adults} ${plural(p.adults, 'взрослый', 'взрослых', 'взрослых')}`)
        if (p.children) got.push(`${p.children} ${plural(p.children, 'ребёнок', 'ребёнка', 'детей')}`)
        const head = got.length ? `Понял: ${got.join(', ')}.` : ''
        const q = asked < MAX_QUESTIONS ? p.clarifying_question?.trim() : ''
        setTurns((cur) => [...cur, q
          ? { role: 'assistant', text: [head, q].filter(Boolean).join(' '), question: q }
          : { role: 'assistant', text: `${head || 'Я заполнил параметры.'} Проверьте их выше или сразу посмотрите варианты.` }])
      },
      onError: (e) => setTurns((cur) => [...cur, {
        role: 'assistant',
        text: e instanceof ApiError ? e.message : 'Не удалось разобрать запрос. Попробуйте ещё раз или заполните параметры выше.',
      }]),
    })
  }

  // Идея поездки снизу страницы: подставляем запрос и поднимаемся к помощнику
  useEffect(() => {
    if (!example) return
    askRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    send(example.text, true)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [example?.nonce])

  const restart = () => { setTurns([]); setText(''); parse.reset() }

  const nights = Math.max(0, daysBetween(form.dateFrom, form.dateTo))
  const days = nights + 1
  const people = form.adults + form.children
  const perDay = Math.round(form.budget / days / people)
  const budgetIssue = budgetProblem(form.budget)
  const timeIssue = timeProblem(form)
  const blocked = !!(budgetIssue || timeIssue)
  const start = routeStart(form.arrivalTime)
  const end = routeEnd(form.departureTime)
  const today = toISO(new Date())
  const toggle = <T,>(list: T[], v: T) => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v])
  const extrasCount = form.interests.length + form.needs.length

  const planError = plan.isError && (
    <p role="alert" className="rounded-xl bg-red-50 px-4 py-3 text-sm text-red-700">
      {plan.error instanceof ApiError ? plan.error.message : 'Не удалось рассчитать варианты.'}
    </p>
  )

  return (
    <>
      {/* Первый экран: фото Волги и лозунг */}
      <section className="hero-photo px-4 pt-14 pb-28 sm:pt-24 sm:pb-36">
        <div className="mx-auto max-w-6xl">
          <div className="mx-auto flex min-w-0 max-w-3xl flex-col items-center gap-5 text-center text-white">
            <span className="inline-flex items-center gap-2 rounded-full border border-white/30 bg-white/15 px-3.5 py-1.5 text-sm font-semibold">
              <Sparkles className="size-4 text-sun" /> ИИ-помощник туриста
            </span>
            <h1 className="text-[40px] font-extrabold leading-[1.03] tracking-tight text-balance sm:text-6xl">
              Ульяновск<br />под ваш <span className="text-sun">бюджет</span>
            </h1>
            <p className="max-w-xl text-base leading-relaxed text-[#EDEDED] sm:text-lg">
              Опишите поездку своими словами: помощник соберёт три варианта с жильём, едой, музеями и экскурсиями
              и не выйдет за вашу сумму ни на рубль.
            </p>
            <ul className="flex flex-wrap justify-center gap-x-6 gap-y-2 text-sm font-medium text-[#EDEDED]">
              {['Без регистрации', 'Не собираем имя и телефон', 'Карты Яндекса'].map((t) => (
                <li key={t} className="flex items-center gap-2"><Check className="size-4 text-sun" strokeWidth={2.6} />{t}</li>
              ))}
            </ul>
          </div>
        </div>
      </section>

      {/* Быстрые параметры поверх нижнего края фото */}
      <section className="relative z-10 -mt-14 px-4" aria-label="Параметры поездки">
        <form id="trip-params" onSubmit={(e) => { e.preventDefault(); plan.mutate() }}
          className="mx-auto max-w-6xl scroll-mt-24 rounded-[22px] bg-white p-3 shadow-[0_14px_40px_rgb(20_20_20/0.14)] sm:p-4">
          <div className="grid grid-cols-2 gap-2.5 lg:grid-cols-[1.1fr_1fr_1fr_1.25fr_auto]">
            <BudgetField value={form.budget} onChange={(v) => setForm({ budget: v })} problem={budgetIssue} perDay={perDay} />
            <div className="flex min-w-0 flex-col gap-1 rounded-2xl bg-bg px-4 py-2.5 focus-within:ring-2 focus-within:ring-volga">
              <span className="text-xs font-semibold text-muted">Приезд</span>
              <input type="date" required min={today} value={form.dateFrom}
                onChange={(e) => {
                  const v = e.target.value
                  setForm({ dateFrom: v, dateTo: form.dateTo < v ? v : form.dateTo })
                }}
                aria-label="Дата приезда"
                className="w-full min-w-0 bg-transparent text-[15px] font-bold outline-none sm:text-base" />
              <span className="text-xs text-muted">{days} {plural(days, 'день', 'дня', 'дней')}</span>
              <TimeField label="Время приезда" value={form.arrivalTime}
                onChange={(v) => setForm({ arrivalTime: v })}
                note={form.arrivalTime ? `маршрут с ${start}` : 'маршрут с 10:00'} />
            </div>
            <div className="flex min-w-0 flex-col gap-1 rounded-2xl bg-bg px-4 py-2.5 focus-within:ring-2 focus-within:ring-volga">
              <span className="text-xs font-semibold text-muted">Отъезд</span>
              <input type="date" required min={form.dateFrom} max={addDays(form.dateFrom, 13)} value={form.dateTo}
                onChange={(e) => setForm({ dateTo: e.target.value })}
                aria-label="Дата отъезда"
                className="w-full min-w-0 bg-transparent text-[15px] font-bold outline-none sm:text-base" />
              <span className="text-xs text-muted">
                {nights > 0 ? `${nights} ${plural(nights, 'ночь', 'ночи', 'ночей')}` : 'без ночёвки'}
              </span>
              <TimeField label="Время отъезда" value={form.departureTime}
                onChange={(v) => setForm({ departureTime: v })}
                note={end ? `маршрут до ${end}` : 'маршрут до вечера'} />
            </div>
            <fieldset className="col-span-2 flex flex-col justify-center gap-1.5 rounded-2xl bg-bg px-4 py-2.5 lg:col-span-1">
              <legend className="sr-only">Кто едет</legend>
              <MiniStepper label="Взрослые" value={form.adults} min={1} max={10} onChange={(v) => setForm({ adults: v })} />
              <MiniStepper label="Дети" value={form.children} min={0} max={10} onChange={(v) => setForm({ children: v })} />
            </fieldset>
            <button type="submit" disabled={plan.isPending || blocked}
              className="min-h-16 rounded-2xl bg-volga px-6 text-base font-extrabold text-white transition hover:bg-volga-dark disabled:opacity-60 col-span-2 lg:col-span-1">
              {plan.isPending ? 'Считаю…' : 'Рассчитать варианты'}
            </button>
          </div>

          <div className="mt-2 flex justify-center">
            <button type="button" onClick={() => setMoreOpen((v) => !v)} aria-expanded={moreOpen} aria-controls="more-params"
              className="inline-flex min-h-11 items-center gap-2 rounded-xl px-3 text-sm font-semibold text-volga hover:bg-volga-soft/60">
              <SlidersHorizontal className="size-4" />
              Все фильтры{extrasCount ? ` · выбрано ${extrasCount}` : ''}
              <ChevronDown className={`size-4 transition ${moreOpen ? 'rotate-180' : ''}`} />
            </button>
          </div>

          {moreOpen && (
            <div id="more-params" className="mt-2 space-y-6 border-t border-line px-2 pt-5 pb-2 sm:px-3">
              <Section icon={<Sparkles className="size-4" />} title="Что интересно">
                <div className="flex flex-wrap gap-2">
                  {INTERESTS.map((i) => (
                    <Chip key={i.key} active={form.interests.includes(i.key)}
                      onClick={() => setForm({ interests: toggle(form.interests, i.key) })}>
                      {i.label}
                    </Chip>
                  ))}
                </div>
              </Section>
              <div className="grid gap-6 md:grid-cols-2">
                <Section icon={<Timer className="size-4" />} title="Темп">
                  <div className="flex flex-wrap gap-2">
                    {PACES.map((p) => (
                      <Chip key={p.key} active={form.pace === p.key} onClick={() => setForm({ pace: p.key })}>
                        {p.label} <span className="opacity-70">· {p.hint}</span>
                      </Chip>
                    ))}
                  </div>
                </Section>
                <Section icon={<Bus className="size-4" />} title="Как передвигаться">
                  <div className="flex flex-wrap gap-2">
                    {TRANSPORTS.map((t) => (
                      <Chip key={t.key} active={form.transport === t.key} onClick={() => setForm({ transport: t.key })}>
                        {t.label}
                      </Chip>
                    ))}
                  </div>
                </Section>
              </div>
              <Section icon={<Accessibility className="size-4" />} title="Особые пожелания">
                <div className="flex flex-wrap gap-2">
                  {NEEDS.map((n) => (
                    <Chip key={n.key} active={form.needs.includes(n.key)}
                      onClick={() => setForm({ needs: toggle(form.needs, n.key) })}>
                      {n.label}
                    </Chip>
                  ))}
                </div>
                <p className="text-xs text-muted">
                  «Без лестниц» — для тех, кто на инвалидной или детской коляске или кому трудно подниматься
                  по ступенькам: в план попадут места с пандусом, лифтом или входом без ступенек.
                </p>
              </Section>
              <p className="text-xs text-muted">
                Дорога до Ульяновска в бюджет не входит. Первый день начинается через час после приезда (не раньше 10:00),
                последний заканчивается за полтора часа до отъезда.
              </p>
            </div>
          )}
          {timeIssue && <p role="alert" className="mt-2 px-2 text-sm font-semibold text-red-700">{timeIssue}</p>}
          {(turns.length === 0 || waitingAnswer || parse.isPending) && planError && <div className="mt-3">{planError}</div>}
        </form>
      </section>

      {/* ИИ-помощник под фильтрами */}
      <section ref={askRef} aria-label="ИИ-помощник" className="scroll-mt-24 px-4 pt-6">
        <div className="mx-auto max-w-6xl rounded-3xl bg-white p-5 shadow-[0_14px_40px_rgb(20_20_20/0.10)] sm:p-6">
          {turns.length === 0 ? (
            <>
              <AskBox id="trip-text" value={text} onChange={setText} onSubmit={() => send(text)}
                label="Напишите, какую поездку хотите" pending={parse.isPending} button="Собрать поездку"
                hint="Сколько вас, на сколько дней, бюджет и что любите" maxLength={1000}
                placeholder="Например: мы вдвоём на выходные, есть 20 тысяч, любим историю и Волгу" />
            </>
          ) : (
            <div className="space-y-3">
              <ol className="space-y-3" aria-label="Переписка с помощником" aria-live="polite">
                {turns.map((t, i) => t.role === 'user' ? (
                  <li key={i} className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-md bg-volga-soft px-4 py-2.5 text-[15px] leading-relaxed text-navy">
                    <span className="sr-only">Вы: </span>{t.text}
                  </li>
                ) : (
                  <li key={i} className="flex max-w-[94%] gap-2.5">
                    <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-full bg-sun text-ink" aria-hidden>
                      <Sparkles className="size-4" />
                    </span>
                    <p className="rounded-2xl rounded-tl-md bg-bg px-4 py-2.5 text-[15px] leading-relaxed text-ink">
                      <span className="sr-only">Помощник: </span>{t.text}
                    </p>
                  </li>
                ))}
                {parse.isPending && (
                  <li className="flex items-center gap-2.5 text-sm text-muted">
                    <span className="grid size-8 place-items-center rounded-full bg-sun text-ink" aria-hidden>
                      <Sparkles className="size-4 motion-safe:animate-pulse" />
                    </span>
                    Помощник думает…
                  </li>
                )}
              </ol>

              {waitingAnswer ? (
                <AskBox id="trip-answer" inputRef={answerRef} className="pt-2" value={text} onChange={setText}
                  onSubmit={() => send(text)} label="Ответьте помощнику здесь" pending={parse.isPending}
                  button="Ответить" maxLength={300} placeholder="Ваш ответ, например: 15 тысяч, на 2 дня"
                  hint="Можно пропустить и выбрать параметры выше" />
              ) : !parse.isPending && (
                <div className="space-y-4 pt-1">
                  <button type="button" onClick={() => plan.mutate()} disabled={plan.isPending || blocked}
                    className="flex min-h-14 w-full items-center justify-center gap-2 rounded-2xl bg-sun text-lg font-extrabold text-ink shadow-[0_6px_16px_rgb(242_184_62/0.4)] transition hover:bg-sun-dark disabled:opacity-60">
                    {plan.isPending ? 'Считаю варианты…' : <>Показать варианты поездки <ArrowRight className="size-5" /></>}
                  </button>
                  {blocked && (
                    <p className="text-sm font-semibold text-red-700">
                      {budgetIssue ?? timeIssue} — поправьте в параметрах выше.
                    </p>
                  )}
                  {planError}
                  {turns.length < MAX_TURNS && (
                    <AskBox id="trip-more" value={text} onChange={setText} onSubmit={() => send(text)} quiet
                      label="Хотите что-то добавить или исправить?" pending={parse.isPending}
                      button="Уточнить" maxLength={300} placeholder="Например: ещё возьмём ребёнка, без музеев" />
                  )}
                </div>
              )}

              <button type="button" onClick={restart}
                className="inline-flex min-h-10 items-center gap-1.5 text-sm font-semibold text-volga hover:text-navy">
                <RotateCcw className="size-3.5" /> Начать заново
              </button>
            </div>
          )}
        </div>
      </section>
    </>
  )
}
