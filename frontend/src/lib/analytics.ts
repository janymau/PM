/**
 * Anonymous first-party usage tracking (audience analytics).
 *
 * A visitor is a random id kept in localStorage — no name, e-mail or IP is sent
 * or stored. The backend aggregates these into unique/returning visitor counts
 * shown in the admin "Аудитория" page. Called from: AppLayout (page views) and
 * the activity store (search / booking / favorite).
 */

const BASE = import.meta.env.VITE_API_BASE ?? ''
const VISITOR_KEY = 'msp.vid'
const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const MAX_LABEL_LENGTH = 120

export type TrackEventName = 'pageview' | 'search' | 'booking' | 'favorite' | 'subscribe' | 'assistant'

/** RFC 4122 v4. `crypto.randomUUID` only exists on HTTPS/localhost, so fall back. */
function generateUuid(): string {
  if (typeof crypto.randomUUID === 'function') return crypto.randomUUID()
  const b = crypto.getRandomValues(new Uint8Array(16))
  b[6] = (b[6] & 0x0f) | 0x40
  b[8] = (b[8] & 0x3f) | 0x80
  const hex = Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('')
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`
}

/** Stable per-browser id; null when storage is unavailable (private mode etc.). */
function getVisitorId(): string | null {
  try {
    const saved = localStorage.getItem(VISITOR_KEY)
    if (saved && UUID_RE.test(saved)) return saved
    const created = generateUuid()
    localStorage.setItem(VISITOR_KEY, created)
    return created
  } catch {
    return null
  }
}

export function track(event: TrackEventName, label?: string): void {
  if (typeof window === 'undefined' || navigator.webdriver) return
  const path = window.location.pathname
  if (path.startsWith('/admin')) return // staff activity is not audience
  const visitorId = getVisitorId()
  if (!visitorId) return

  const body = JSON.stringify({
    visitor_id: visitorId,
    event,
    path,
    label: label ? label.trim().slice(0, MAX_LABEL_LENGTH) : null,
  })
  // Deliberately fire-and-forget: analytics must never surface an error to the
  // user or block navigation, so a failed request is intentionally dropped.
  fetch(`${BASE}/api/track`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body,
    keepalive: true,
  }).catch(() => undefined)
}
