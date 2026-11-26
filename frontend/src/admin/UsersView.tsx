import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { KeyRound, Lock, UserPlus } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { api, ApiError, type Me, type Role, type TotpOut, type UserOut } from './api'
import { fmtDateTime } from './labels'
import { Badge, Button, Card, Field, Input, Notice, Select } from './ui'

export function UsersView({ me }: { me: Me }) {
  const qc = useQueryClient()
  const users = useQuery({ queryKey: ['users'], queryFn: api.users })
  const [secret, setSecret] = useState<TotpOut | null>(null)
  const [error, setError] = useState<string | null>(null)
  const refresh = () => qc.invalidateQueries({ queryKey: ['users'] })
  const fail = (e: unknown) => setError(e instanceof ApiError ? e.message : 'Сервер недоступен')

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold">Сотрудники</h1>
        <p className="text-sm text-muted">Редактор правит каталог. Администратор также архивирует записи и управляет доступом.</p>
      </div>
      {error && <Notice tone="error">{error}</Notice>}
      {secret && <SecretCard data={secret} onClose={() => setSecret(null)} />}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <Card title="Учётные записи">
          <ul className="divide-y divide-line">
            {users.data?.map((u) => (
              <UserRow key={u.id} u={u} self={u.username === me.username}
                onChanged={() => { setError(null); refresh() }} onSecret={setSecret} onError={fail} />
            ))}
          </ul>
        </Card>
        <CreateUser onCreated={(t) => { setSecret(t); setError(null); refresh() }} onError={fail} />
      </div>
    </div>
  )
}

function UserRow({ u, self, onChanged, onSecret, onError }: {
  u: UserOut; self: boolean; onChanged: () => void; onSecret: (t: TotpOut) => void; onError: (e: unknown) => void
}) {
  const [confirm2fa, setConfirm2fa] = useState(false)
  const patch = useMutation({ mutationFn: (p: { role?: Role; active?: boolean }) => api.patchUser(u.id, p), onSuccess: onChanged, onError })
  const unlock = useMutation({ mutationFn: () => api.unlock(u.id), onSuccess: onChanged, onError })
  const reset = useMutation({ mutationFn: () => api.reset2fa(u.id), onSuccess: (t) => { setConfirm2fa(false); onSecret(t); onChanged() }, onError })
  return (
    <li className="flex flex-wrap items-center gap-3 py-3">
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2 font-medium">
          {u.username} {self && <Badge tone="blue">это вы</Badge>}
          {!u.active && <Badge>отключён</Badge>}
          {u.locked && <Badge tone="red">вход заблокирован</Badge>}
        </div>
        <div className="text-xs text-muted">
          Последний вход: {u.last_login_at ? fmtDateTime(u.last_login_at) : 'не входил'}
        </div>
      </div>
      <Select value={u.role} disabled={self || patch.isPending} className="w-44"
        onChange={(e) => patch.mutate({ role: e.target.value as Role })} aria-label="Роль">
        <option value="editor">редактор</option>
        <option value="admin">администратор</option>
      </Select>
      {u.locked && <Button onClick={() => unlock.mutate()}><Lock className="size-4" /> Разблокировать</Button>}
      {!self && (
        <Button variant={u.active ? 'danger' : 'soft'} onClick={() => patch.mutate({ active: !u.active })}>
          {u.active ? 'Отключить' : 'Включить'}
        </Button>
      )}
      {confirm2fa ? (
        <span className="flex gap-1">
          <Button variant="danger" onClick={() => reset.mutate()}>Да, сбросить</Button>
          <Button onClick={() => setConfirm2fa(false)}>Отмена</Button>
        </span>
      ) : (
        <Button onClick={() => setConfirm2fa(true)} title="Выдать новый секрет, если телефон утерян"><KeyRound className="size-4" /> Сброс 2FA</Button>
      )}
    </li>
  )
}

function CreateUser({ onCreated, onError }: { onCreated: (t: TotpOut) => void; onError: (e: unknown) => void }) {
  const [username, setUsername] = useState('')
  const [role, setRole] = useState<Role>('editor')
  const [password, setPassword] = useState('')
  const create = useMutation({
    mutationFn: () => api.createUser(username, role, password),
    onSuccess: (t) => { setUsername(''); setPassword(''); onCreated(t) },
    onError,
  })
  const submit = (e: FormEvent) => { e.preventDefault(); create.mutate() }
  return (
    <Card title="Новый сотрудник">
      <form onSubmit={submit} className="space-y-3">
        <Field label="Логин" hint="Латиница, цифры, точка, дефис; 3–32 символа">
          <Input value={username} pattern="[a-z0-9._\-]{3,32}" required autoComplete="off"
            onChange={(e) => setUsername(e.target.value.toLowerCase())} />
        </Field>
        <Field label="Роль">
          <Select value={role} onChange={(e) => setRole(e.target.value as Role)}>
            <option value="editor">редактор</option>
            <option value="admin">администратор</option>
          </Select>
        </Field>
        <Field label="Временный пароль" hint="Не короче 12 символов. Сотрудник сменит его в профиле.">
          <Input type="password" value={password} minLength={12} required autoComplete="new-password"
            onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <Button variant="primary" disabled={create.isPending}><UserPlus className="size-4" /> Создать</Button>
      </form>
    </Card>
  )
}

function SecretCard({ data, onClose }: { data: TotpOut; onClose: () => void }) {
  const grouped = data.totp_secret.match(/.{1,4}/g)?.join(' ') ?? data.totp_secret
  return (
    <Card title={`Ключ двухфакторного входа для ${data.user.username}`} className="border-amber-300 bg-amber-50">
      <div className="space-y-3 text-sm">
        <p>
          Сотрудник сканирует QR-код в Яндекс Ключе (или другом аутентификаторе) со своего телефона. Если камеры нет,
          ключ можно ввести вручную: тип «по времени». Код и ключ показываются один раз; не пересылайте их
          в мессенджерах и почте.
        </p>
        <div className="flex flex-wrap items-center gap-4">
          {data.qr_svg.startsWith('data:image/svg+xml') && (
            <img src={data.qr_svg} alt="QR-код для приложения-аутентификатора" className="size-48 rounded-xl border border-amber-300 bg-white p-2" />
          )}
          <div className="min-w-0 flex-1 select-all break-all rounded-xl border border-amber-300 bg-white p-3 font-mono text-lg tracking-wider">{grouped}</div>
        </div>
        <details>
          <summary className="cursor-pointer text-muted">Ссылка otpauth для импорта</summary>
          <div className="mt-2 select-all break-all font-mono text-xs">{data.otpauth_uri}</div>
        </details>
        <Button onClick={onClose}>Готово, ключ передан</Button>
      </div>
    </Card>
  )
}
