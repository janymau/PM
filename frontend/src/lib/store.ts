/**
 * Account-owned activity; cached in memory and saved by the authenticated API.
 * Legacy shared browser activity is intentionally not imported into accounts.
 */

import { useSyncExternalStore } from 'react'
import type { Appointment, City, ServiceCategory } from '@/api/types'
import { track } from '@/lib/analytics'

export interface BookingDraft {
  id: string
  clinic_id: string
  clinic_name: string
  clinic_city: City
  service_id: string | null
  service_name: string
  category: ServiceCategory
  price_kzt: number
  datetime: string
  created_at: string
  status: Appointment['status']
}

export interface RecentSearch {
  q: string
  service_id?: string
  city?: City
  at: string
}

export interface Activity {
  favoriteClinicIds: string[]
  bookings: BookingDraft[]
  recentSearches: RecentSearch[]
}

const EMPTY: Activity = { favoriteClinicIds: [], bookings: [], recentSearches: [] }

const listeners = new Set<() => void>()
let snapshot: Activity = EMPTY
let accountId: string | null = null
let pending: Promise<void> = Promise.resolve()

export function setActivityAccount(id: string | null, activity?: Activity) {
  accountId = id
  snapshot = activity ?? EMPTY
  emit()
}

export function flushActivity() { return pending }

export function requireActivityAccount() {
  if (accountId) return true
  window.location.assign('/login?next=' + encodeURIComponent(window.location.pathname + window.location.search))
  return false
}

function emit() {
  for (const l of listeners) l()
}

function write(next: Activity) {
  if (!accountId) return
  const id = accountId
  snapshot = next
  emit()
  pending = pending.then(async () => {
    if (accountId !== id) return
    const response = await fetch('/api/account/activity', {
      method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ account_id: id, activity: next }),
    })
    if (response.status === 401) {
      setActivityAccount(null)
      requireActivityAccount()
    } else if (!response.ok) throw new Error('Save failed')
  }).catch(() => {
    if (accountId === id) window.alert('Не удалось сохранить изменения. / Changes could not be saved.')
  })
}

function subscribe(cb: () => void) {
  listeners.add(cb)
  return () => listeners.delete(cb)
}

function genId(): string {
  return Math.random().toString(36).slice(2) + Date.now().toString(36)
}

export const activityStore = {
  get: () => snapshot,

  toggleFavorite(clinicId: string) {
    if (!requireActivityAccount()) return
    const cur = snapshot.favoriteClinicIds
    const next = cur.includes(clinicId)
      ? cur.filter((id) => id !== clinicId)
      : [...cur, clinicId].slice(0, 200)
    if (!cur.includes(clinicId)) track('favorite')
    write({ ...snapshot, favoriteClinicIds: next })
  },

  isFavorite: (clinicId: string) => snapshot.favoriteClinicIds.includes(clinicId),

  addBooking(b: Omit<BookingDraft, 'id' | 'created_at' | 'status'>) {
    if (!requireActivityAccount()) return
    const booking: BookingDraft = {
      ...b,
      id: genId(),
      created_at: new Date().toISOString(),
      status: 'upcoming',
    }
    write({ ...snapshot, bookings: [booking, ...snapshot.bookings].slice(0, 100) })
    track('booking', b.service_name)
    return booking
  },

  cancelBooking(id: string) {
    write({
      ...snapshot,
      bookings: snapshot.bookings.map((b) =>
        b.id === id ? { ...b, status: 'cancelled' as const } : b,
      ),
    })
  },

  recordSearch(s: RecentSearch) {
    const latest = snapshot.recentSearches[0]
    if (latest?.q === s.q && latest.service_id === s.service_id) return // re-render
    track('search', s.q)
    const deduped = snapshot.recentSearches.filter((r) => r.q !== s.q)
    write({ ...snapshot, recentSearches: [s, ...deduped].slice(0, 10) })
  },
}

/** React binding. */
export function useActivity(): Activity {
  return useSyncExternalStore(subscribe, activityStore.get, () => EMPTY)
}
