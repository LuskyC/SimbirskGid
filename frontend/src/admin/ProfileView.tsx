import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { api, ApiError, type Me } from './api'
import { Button, Card, Field, Input, Notice } from './ui'

export function ProfileView({ me }: { me: Me }) {
  const [cur, setCur] = useState('')
  const [next, setNext] = useState('')
  const [again, setAgain] = useState('')
  const [msg, setMsg] = useState<{ tone: 'ok' | 'error'; text: string } | null>(null)
  const change = useMutation({
    mutationFn: () => api.changePassword(cur, next),
    onSuccess: () => { setCur(''); setNext(''); setAgain(''); setMsg({ tone: 'ok', text: 'Пароль изменён. На других устройствах выполнен выход.' }) },
    onError: (e) => setMsg({ tone: 'error', text: e instanceof ApiError ? e.message : 'Сервер недоступен' }),
  })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (next !== again) { setMsg({ tone: 'error', text: 'Новые пароли не совпадают' }); return }
    change.mutate()
  }
  return (
    <div className="max-w-xl space-y-4">
      <h1 className="text-2xl font-bold">Профиль</h1>
      <Card title="Сессия">
        <p className="text-sm text-muted">
          Вы вошли как <b className="text-ink">{me.username}</b>. Сессия завершается после {me.idle_minutes} минут
          бездействия и не позже чем через 8 часов после входа.
        </p>
      </Card>
      <Card title="Смена пароля">
        <form onSubmit={submit} className="space-y-3">
          {msg && <Notice tone={msg.tone}>{msg.text}</Notice>}
          <Field label="Текущий пароль">
            <Input type="password" autoComplete="current-password" value={cur} onChange={(e) => setCur(e.target.value)} required />
          </Field>
          <Field label="Новый пароль" hint="Не короче 12 символов, без логина внутри">
            <Input type="password" autoComplete="new-password" value={next} minLength={12} onChange={(e) => setNext(e.target.value)} required />
          </Field>
          <Field label="Новый пароль ещё раз">
            <Input type="password" autoComplete="new-password" value={again} onChange={(e) => setAgain(e.target.value)} required />
          </Field>
          <Button variant="primary" disabled={change.isPending}>Сменить пароль</Button>
        </form>
      </Card>
    </div>
  )
}
