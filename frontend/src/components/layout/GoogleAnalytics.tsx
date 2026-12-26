import { useEffect, useRef, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { useI18n } from '@/lib/i18n'

const CONSENT = 'msp.ga4.consent'
const CLIENT = 'msp.ga4.client'
const SESSION = 'msp.ga4.session'
const PAGES = new Set(['/', '/search', '/doctors', '/map'])
type Choice = 'allow' | 'deny' | null

function getChoice(): Choice {
  try {
    const value = localStorage.getItem(CONSENT)
    return value === 'allow' || value === 'deny' ? value : null
  } catch { return null }
}

function send(page: string, event: 'page_view' | 'user_engagement', engagementMs?: number) {
  if (!PAGES.has(page) || navigator.webdriver || getChoice() !== 'allow' || !import.meta.env.PROD) return
  try {
    const now = Date.now()
    let clientId = localStorage.getItem(CLIENT)
    if (!clientId || !/^\d{1,10}\.\d{1,10}$/.test(clientId)) {
      clientId = `${crypto.getRandomValues(new Uint32Array(1))[0] || 1}.${Math.floor(now / 1000)}`
      localStorage.setItem(CLIENT, clientId)
    }
    let session: { id: number; last: number } = JSON.parse(localStorage.getItem(SESSION) || 'null') || { id: 0, last: 0 }
    if (!Number.isSafeInteger(session.id) || session.id < 1 || now - session.last > 1800000) {
      session = { id: Math.floor(now / 1000), last: now }
    }
    session.last = now
    localStorage.setItem(SESSION, JSON.stringify(session))
    void fetch('/api/ga4', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ clientId, sessionId: session.id, page, event, engagementMs }),
      credentials: 'omit', referrerPolicy: 'no-referrer', keepalive: true,
    }).catch(() => undefined)
  } catch { /* Analytics is optional and never blocks navigation. */ }
}

export function GoogleAnalytics() {
  const { pathname } = useLocation()
  const { lang } = useI18n()
  const [choice, setChoice] = useState<Choice>(getChoice)
  const [editing, setEditing] = useState(false)
  const last = useRef<string | null>(null)
  const publicPage = PAGES.has(pathname)
  const copy = {
    ru: { notice: 'Разрешить Google Analytics? Передаются только технический случайный ID и общие просмотры публичных страниц, без запросов, медицинских и личных данных.', allow: 'Разрешить', deny: 'Отклонить', settings: 'Настройки аналитики' },
    kk: { notice: 'Google Analytics қызметіне рұқсат беру керек пе? Тек кездейсоқ техникалық ID мен ашық беттердің жалпы қаралымдары жіберіледі. Сұраулар, медициналық және жеке деректер жіберілмейді.', allow: 'Рұқсат беру', deny: 'Бас тарту', settings: 'Аналитика баптаулары' },
    en: { notice: 'Allow Google Analytics? Only a random technical ID and general public-page views are sent, never searches, medical or personal details.', allow: 'Allow', deny: 'Decline', settings: 'Analytics settings' },
  }[lang]

  function choose(value: 'allow' | 'deny') {
    try {
      localStorage.setItem(CONSENT, value)
      if (value === 'deny') { localStorage.removeItem(CLIENT); localStorage.removeItem(SESSION) }
    } catch { /* No persistent storage means no analytics. */ }
    setChoice(value)
    setEditing(false)
  }

  useEffect(() => {
    if (choice !== 'allow' || !publicPage) { last.current = null; return }
    if (last.current !== pathname) {
      last.current = pathname
      send(pathname, 'page_view')
    }
    // Report real visible engagement only, never time spent on private pages.
    let timer: number | undefined
    const start = () => {
      window.clearTimeout(timer)
      if (document.visibilityState !== 'visible') return
      const started = performance.now()
      timer = window.setTimeout(() => {
        if (document.visibilityState === 'visible') {
          const elapsed = Math.round(performance.now() - started)
          if (elapsed >= 1000 && elapsed <= 15000) send(pathname, 'user_engagement', elapsed)
        }
      }, 10000)
    }
    start()
    document.addEventListener('visibilitychange', start)
    return () => { window.clearTimeout(timer); document.removeEventListener('visibilitychange', start) }
  }, [pathname, choice, publicPage])

  if (!import.meta.env.PROD) return null
  return (
    <>
      <div className="px-4 py-2 text-center text-sm bg-surface-container-low dark:bg-dark-surface-container">
        <button type="button" className="underline text-primary" onClick={() => setEditing(true)}>{copy.settings}</button>
      </div>
      {((publicPage && choice === null) || editing) && (
        <aside aria-label={copy.settings} className="fixed bottom-4 left-4 z-50 max-w-sm rounded-xl border border-outline-variant bg-white p-4 text-slate-800 shadow-lg">
          <p className="mb-3 text-sm">{copy.notice}</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={() => choose('allow')} className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium">{copy.allow}</button>
            <button type="button" onClick={() => choose('deny')} className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium">{copy.deny}</button>
          </div>
        </aside>
      )}
    </>
  )
}
