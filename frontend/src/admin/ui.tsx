import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes, TextareaHTMLAttributes } from 'react'

export const inputCls =
  'w-full min-w-0 rounded-xl border border-line bg-white px-3 py-2 text-sm outline-none focus:border-volga focus:ring-2 focus:ring-volga-soft disabled:bg-bg'

export function Field({ label, hint, error, children, className = '' }: {
  label: string; hint?: string; error?: string; children: ReactNode; className?: string
}) {
  return (
    <label className={`block min-w-0 space-y-1 ${className}`}>
      <span className="text-xs font-semibold uppercase tracking-wide text-muted">{label}</span>
      {children}
      {hint && !error && <span className="block text-xs text-muted">{hint}</span>}
      {error && <span className="block text-xs font-medium text-red-600">{error}</span>}
    </label>
  )
}

export const Input = (p: InputHTMLAttributes<HTMLInputElement>) => <input {...p} className={`${inputCls} ${p.className ?? ''}`} />
export const Select = (p: SelectHTMLAttributes<HTMLSelectElement>) => {
  // Своя ширина в className заменяет ширину по умолчанию
  const base = /(^|\s)w-/.test(p.className ?? '') ? inputCls.replace('w-full ', '') : inputCls
  return <select {...p} className={`${base} ${p.className ?? ''}`} />
}
export const Textarea = (p: TextareaHTMLAttributes<HTMLTextAreaElement>) => (
  <textarea {...p} className={`${inputCls} ${p.className ?? ''}`} />
)

type Variant = 'primary' | 'ghost' | 'danger' | 'soft'
const VARIANT: Record<Variant, string> = {
  primary: 'bg-volga text-white hover:bg-volga-dark',
  ghost: 'border border-line bg-white hover:bg-bg',
  danger: 'border border-red-200 bg-red-50 text-red-700 hover:bg-red-100',
  soft: 'bg-volga-soft text-volga-dark hover:bg-sky-100',
}

export function Button({ variant = 'ghost', className = '', ...p }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return (
    <button
      {...p}
      className={`inline-flex items-center justify-center gap-2 rounded-xl px-3.5 py-2 text-sm font-semibold transition disabled:cursor-not-allowed disabled:opacity-50 ${VARIANT[variant]} ${className}`}
    />
  )
}

export function Badge({ tone = 'gray', children }: { tone?: 'gray' | 'amber' | 'red' | 'green' | 'blue'; children: ReactNode }) {
  const cls = {
    gray: 'bg-slate-100 text-slate-700',
    amber: 'bg-amber-100 text-amber-800',
    red: 'bg-red-100 text-red-700',
    green: 'bg-emerald-100 text-emerald-800',
    blue: 'bg-volga-soft text-volga-dark',
  }[tone]
  return <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${cls}`}>{children}</span>
}

export function Card({ title, actions, children, className = '' }: {
  title?: string; actions?: ReactNode; children: ReactNode; className?: string
}) {
  return (
    <section className={`min-w-0 rounded-2xl border border-line bg-card p-4 sm:p-5 ${className}`}>
      {(title || actions) && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          {title && <h2 className="text-base font-semibold">{title}</h2>}
          {actions}
        </div>
      )}
      {children}
    </section>
  )
}

export function Notice({ tone, children }: { tone: 'error' | 'ok' | 'info'; children: ReactNode }) {
  const cls = { error: 'border-red-200 bg-red-50 text-red-800', ok: 'border-emerald-200 bg-emerald-50 text-emerald-800',
    info: 'border-sky-200 bg-volga-soft text-volga-dark' }[tone]
  return <div role={tone === 'error' ? 'alert' : 'status'} className={`rounded-xl border px-3 py-2 text-sm ${cls}`}>{children}</div>
}
