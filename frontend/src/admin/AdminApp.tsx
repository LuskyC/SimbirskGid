import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ChartColumn, ClipboardList, Database, LogOut, ShieldCheck, UserRound, Users } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api, setSession, setUnauthorizedHandler, type Me } from './api'
import { AuditView } from './AuditView'
import { CatalogList } from './CatalogList'
import { go } from './nav'
import { EntityEditor } from './EntityEditor'
import { Login } from './Login'
import { ProfileView } from './ProfileView'
import { UsersView } from './UsersView'
import { VisitorsView } from './VisitorsView'

// Маршруты: #/catalog, #/entity/<id>, #/new/<kind>, #/audit, #/users, #/profile
function useRoute() {
  const read = () => window.location.hash.replace(/^#\/?/, '') || 'catalog'
  const [route, setRoute] = useState(read)
  useEffect(() => {
    const on = () => setRoute(read())
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])
  return route
}



export function AdminApp() {
  const qc = useQueryClient()
  const [me, setMe] = useState<Me | null>(null)
  const [expired, setExpired] = useState(false)
  const meRef = useRef<Me | null>(null)
  useEffect(() => { meRef.current = me }, [me])
  const route = useRoute()

  const probe = useQuery({ queryKey: ['me'], queryFn: api.me, enabled: me === null && !expired })

  useEffect(() => {
    if (probe.data) { setSession(probe.data.csrf_token); setMe(probe.data) }
  }, [probe.data])

  useEffect(() => {
    setUnauthorizedHandler(() => {
      if (!meRef.current) return  // ещё не входили: просто показываем форму входа
      setSession('')
      setExpired(true)  // сервер закрыл сессию: бездействие или смена прав
      setMe(null)
      qc.clear()
    })
  }, [qc])

  if (!me) {
    if (probe.isLoading) return <div className="grid min-h-screen place-items-center text-muted">Загрузка…</div>
    return (
      <Login
        expired={expired}
        onDone={(m) => { setSession(m.csrf_token); setExpired(false); qc.clear(); setMe(m) }}
      />
    )
  }

  const logout = async () => {
    try { await api.logout() } finally { setSession(''); qc.clear(); setMe(null); setExpired(false); go('catalog') }
  }

  const [section, arg] = route.split('/')
  const tabs = [
    { key: 'catalog', label: 'Каталог', icon: Database },
    { key: 'audit', label: 'Журнал', icon: ClipboardList },
    ...(me.role === 'admin' ? [{ key: 'visitors', label: 'Посетители', icon: ChartColumn }] : []),
    ...(me.role === 'admin' ? [{ key: 'users', label: 'Сотрудники', icon: Users }] : []),
    { key: 'profile', label: 'Профиль', icon: UserRound },
  ]
  const activeTab = section === 'entity' || section === 'new' ? 'catalog' : section

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-20 border-b border-line bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-3 px-4 py-3">
          <div className="flex items-center gap-2 font-bold">
            <ShieldCheck className="size-5 text-volga" />
            <span>Симбирск Гид · админка</span>
          </div>
          <nav className="order-3 -mx-1 flex w-full gap-1 overflow-x-auto sm:order-none sm:w-auto">
            {tabs.map((t) => (
              <a
                key={t.key}
                href={`#/${t.key}`}
                className={`inline-flex shrink-0 items-center gap-1.5 rounded-xl px-3 py-1.5 text-sm font-medium ${
                  activeTab === t.key ? 'bg-volga-soft text-volga-dark' : 'text-muted hover:bg-bg'}`}
              >
                <t.icon className="size-4" /> {t.label}
              </a>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-3 text-sm">
            <span className="hidden text-muted sm:inline">
              {me.username} · {me.role === 'admin' ? 'администратор' : 'редактор'}
            </span>
            <button onClick={logout} className="inline-flex items-center gap-1 font-medium text-volga hover:underline">
              <LogOut className="size-4" /> Выйти
            </button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-4 py-6">
        {section === 'entity' && arg ? <EntityEditor key={arg} id={arg} me={me} />
          : section === 'new' && arg ? <EntityEditor key={`new-${arg}`} newKind={arg} me={me} />
          : section === 'audit' ? <AuditView me={me} />
          : section === 'visitors' && me.role === 'admin' ? <VisitorsView />
          : section === 'users' && me.role === 'admin' ? <UsersView me={me} />
          : section === 'profile' ? <ProfileView me={me} />
          : <CatalogList me={me} />}
      </main>
    </div>
  )
}
