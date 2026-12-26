import { useState, type FormEvent } from 'react'
import { Navigate, useSearchParams } from 'react-router-dom'
import { useAuth } from '@/lib/auth'
import { useI18n } from '@/lib/i18n'

const COPY = {
  ru: { login: 'Вход в аккаунт', register: 'Регистрация', email: 'Электронная почта', password: 'Пароль', signIn: 'Войти', signUp: 'Создать аккаунт', switchIn: 'Уже есть аккаунт? Войти', switchUp: 'Нет аккаунта? Зарегистрироваться', hint: 'Не менее 10 символов', error: 'Не удалось войти. Проверьте данные или попробуйте позже.', exists: 'Аккаунт с такой почтой уже существует.', rate: 'Слишком много попыток. Подождите минуту.' },
  kk: { login: 'Аккаунтқа кіру', register: 'Тіркелу', email: 'Электрондық пошта', password: 'Құпиясөз', signIn: 'Кіру', signUp: 'Аккаунт ашу', switchIn: 'Аккаунтыңыз бар ма? Кіру', switchUp: 'Аккаунтыңыз жоқ па? Тіркелу', hint: 'Кемінде 10 таңба', error: 'Кіру мүмкін болмады. Деректерді тексеріңіз.', exists: 'Бұл поштамен аккаунт бар.', rate: 'Тым көп әрекет. Бір минут күтіңіз.' },
  en: { login: 'Sign in', register: 'Create an account', email: 'Email', password: 'Password', signIn: 'Sign in', signUp: 'Create account', switchIn: 'Already have an account? Sign in', switchUp: 'New here? Create an account', hint: 'At least 10 characters', error: 'Unable to sign in. Check your details or try again later.', exists: 'An account with this email already exists.', rate: 'Too many attempts. Wait one minute.' },
}

export function LoginPage() {
  const { user, loading, authenticate } = useAuth()
  const { lang } = useI18n()
  const c = COPY[lang]
  const [params] = useSearchParams()
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const next = params.get('next') ?? '/dashboard'
  const destination = next.startsWith('/') && !next.startsWith('//') && !next.includes('\\') && !next.startsWith('/login') ? next : '/dashboard'
  if (user) return <Navigate to={destination} replace />

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    setError(''); setBusy(true)
    try { await authenticate(mode, email, password) }
    catch (err) {
      const status = err instanceof Error ? err.message : ''
      setError(status === '409' ? c.exists : status === '429' ? c.rate : c.error)
    } finally { setBusy(false) }
  }

  const field = 'w-full rounded-lg border border-outline-variant bg-surface-container-lowest dark:bg-dark-surface-container px-4 py-3 text-on-surface dark:text-surface-variant focus:ring-2 focus:ring-primary'
  return <main className="min-h-[65vh] flex items-center justify-center px-4 py-12">
    <section className="w-full max-w-md rounded-2xl border border-outline-variant bg-surface-container-lowest dark:bg-dark-surface-container p-8 shadow-sm">
      <h1 className="text-2xl font-bold mb-6">{mode === 'login' ? c.login : c.register}</h1>
      <form className="space-y-5" onSubmit={submit}>
        <label className="block font-medium">{c.email}<input className={field + ' mt-2'} type="email" required maxLength={254} autoComplete="email" value={email} onChange={e => setEmail(e.target.value)} /></label>
        <label className="block font-medium">{c.password}<input className={field + ' mt-2'} type="password" required minLength={10} maxLength={128} autoComplete={mode === 'login' ? 'current-password' : 'new-password'} value={password} onChange={e => setPassword(e.target.value)} /><span className="text-sm opacity-70">{c.hint}</span></label>
        {error && <p className="text-red-600 text-sm" role="alert">{error}</p>}
        <button type="submit" disabled={busy || loading} className="w-full rounded-lg bg-primary text-on-primary px-4 py-3 font-bold disabled:opacity-50">{busy ? '…' : mode === 'login' ? c.signIn : c.signUp}</button>
      </form>
      <button type="button" disabled={busy} onClick={() => { setMode(mode === 'login' ? 'register' : 'login'); setError('') }} className="mt-6 text-primary dark:text-primary-fixed font-medium">{mode === 'login' ? c.switchUp : c.switchIn}</button>
    </section>
  </main>
}
