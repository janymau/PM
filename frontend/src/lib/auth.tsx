import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { flushActivity, setActivityAccount, type Activity } from '@/lib/store'

interface User { id: string; email: string; activity: Activity }
interface Auth {
  user: User | null
  loading: boolean
  authenticate: (mode: 'login' | 'register', email: string, password: string) => Promise<void>
  logout: () => Promise<void>
}
const Context = createContext<Auth | null>(null)

async function accountRequest(path: string, body?: object) {
  const response = await fetch('/api/account/' + path, {
    credentials: 'same-origin', cache: 'no-store',
    ...(body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {}),
  })
  if (!response.ok) throw new Error(String(response.status))
  return response.json()
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)
  function accept(next: User | null) {
    setActivityAccount(next?.id ?? null, next?.activity)
    setUser(next)
  }
  useEffect(() => {
    let active = true
    accountRequest('me').then((data: User) => { if (active) accept(data) })
      .catch(() => { if (active) accept(null) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [])
  async function authenticate(mode: 'login' | 'register', email: string, password: string) {
    accept(await accountRequest(mode, { email, password }))
  }
  async function logout() {
    await flushActivity()
    await accountRequest('logout', {})
    accept(null)
  }
  return <Context.Provider value={{ user, loading, authenticate, logout }}>{children}</Context.Provider>
}

export function useAuth() {
  const auth = useContext(Context)
  if (!auth) throw new Error('AuthProvider missing')
  return auth
}

export function RequireAuth() {
  const { user, loading } = useAuth()
  const location = useLocation()
  if (loading) return <main className="p-10 text-center" aria-busy="true">Загрузка…</main>
  if (!user) return <Navigate to={'/login?next=' + encodeURIComponent(location.pathname + location.search)} replace />
  return <Outlet />
}
