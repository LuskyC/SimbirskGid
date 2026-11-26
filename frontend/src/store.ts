import { create } from 'zustand'
import type { Interest, Need, ParsedTrip, Pace, PlanningResult, Transport, TripRequest } from './api'
import { addDays, toISO } from './format'

function nextSaturday(): string {
  const d = new Date()
  const delta = (6 - d.getDay() + 7) % 7 || 7
  d.setDate(d.getDate() + delta)
  return toISO(d)
}

export interface FormState {
  budget: number
  dateFrom: string
  dateTo: string
  arrivalTime: string    // «ЧЧ:ММ», когда турист будет в городе в первый день
  departureTime: string  // «ЧЧ:ММ», когда уезжает в последний день
  adults: number
  children: number
  interests: Interest[]
  pace: Pace
  transport: Transport
  needs: Need[]
}

const sat = nextSaturday()

export const defaultForm: FormState = {
  budget: 20000,
  dateFrom: sat,
  dateTo: addDays(sat, 1),
  arrivalTime: '09:00',
  departureTime: '21:30',
  adults: 2,
  children: 0,
  interests: [],
  pace: 'calm',
  transport: 'public',
  needs: [],
}

interface AppState {
  form: FormState
  setForm: (patch: Partial<FormState>) => void
  applyParsed: (p: ParsedTrip) => void
  token: string | null
  result: PlanningResult | null
  setResult: (token: string, result: PlanningResult) => void
  selectedPlan: string | null
  selectPlan: (k: string) => void
  selectedDay: number
  selectDay: (n: number) => void
  reset: () => void
}

export const toRequest = (f: FormState): TripRequest => ({
  budget_rub: Math.round(f.budget),
  date_from: f.dateFrom,
  date_to: f.dateTo,
  arrival_time: f.arrivalTime || null,
  departure_time: f.departureTime || null,
  adults: f.adults,
  children: f.children,
  interests: f.interests,
  pace: f.pace,
  transport: f.transport,
  needs: f.needs,
})

export const useApp = create<AppState>((set) => ({
  form: defaultForm,
  setForm: (patch) => set((s) => ({ form: { ...s.form, ...patch } })),
  applyParsed: (p) =>
    set((s) => {
      const f = { ...s.form }
      if (p.budget_rub) f.budget = p.budget_rub
      if (p.date_from) f.dateFrom = p.date_from
      if (p.date_to) f.dateTo = p.date_to
      if (p.arrival_time) f.arrivalTime = p.arrival_time.slice(0, 5)
      if (p.departure_time) f.departureTime = p.departure_time.slice(0, 5)
      if (p.adults) f.adults = p.adults
      if (p.children != null) f.children = p.children
      if (p.interests?.length) f.interests = p.interests
      if (p.pace) f.pace = p.pace
      if (p.transport) f.transport = p.transport
      if (p.needs?.length) f.needs = p.needs
      return { form: f }
    }),
  token: null,
  result: null,
  setResult: (token, result) =>
    set((s) => ({
      token,
      result,
      selectedPlan:
        s.selectedPlan && result.plans.some((p) => p.plan_id === s.selectedPlan)
          ? s.selectedPlan
          : (result.plans.find((p) => p.plan_id === 'balanced') ?? result.plans[0])?.plan_id ?? null,
    })),
  selectedPlan: null,
  selectPlan: (k) => set({ selectedPlan: k, selectedDay: 1 }),
  selectedDay: 1,
  selectDay: (n) => set({ selectedDay: n }),
  reset: () => set({ token: null, result: null, selectedPlan: null, selectedDay: 1 }),
}))
