import { KeyRound, ShieldCheck } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { api, ApiError, type Me } from './api'
import { Button, Field, Input, Notice } from './ui'

export function Login({ onDone, expired }: { onDone: (m: Me) => void; expired: boolean }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [code, setCode] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const me = await api.login(username.trim().toLowerCase(), password, code)
      setPassword('')
      onDone(me)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Сервер недоступен')
      setCode('')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="grid min-h-screen place-items-center px-4">
      <form onSubmit={submit} className="w-full max-w-sm space-y-4 rounded-3xl border border-line bg-card p-6 shadow-sm">
        <div className="flex items-center gap-2 text-lg font-bold">
          <ShieldCheck className="size-6 text-volga" /> Вход для сотрудников
        </div>
        {expired && <Notice tone="info">Сессия завершена из-за бездействия. Войдите снова.</Notice>}
        {error && <Notice tone="error">{error}</Notice>}
        <Field label="Логин">
          <Input autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} required maxLength={32} autoFocus />
        </Field>
        <Field label="Пароль">
          <Input type="password" autoComplete="current-password" value={password}
            onChange={(e) => setPassword(e.target.value)} required maxLength={256} />
        </Field>
        <Field label="Код из приложения" hint="6 цифр из Яндекс Ключа или другого аутентификатора">
          <Input inputMode="numeric" autoComplete="one-time-code" pattern="\d{6}" maxLength={6} value={code}
            onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))} required className="tracking-[0.4em]" />
        </Field>
        <Button variant="primary" className="w-full" disabled={busy || code.length !== 6}>
          <KeyRound className="size-4" /> {busy ? 'Проверяем…' : 'Войти'}
        </Button>
        <p className="text-xs text-muted">
          Доступ только для сотрудников проекта. Все действия записываются в журнал.
        </p>
      </form>
    </div>
  )
}
