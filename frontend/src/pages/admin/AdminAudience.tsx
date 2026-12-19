import { useCallback, useEffect, useMemo, useState } from 'react'
import { Icon } from '@/components/ui/Icon'
import { Skeleton } from '@/components/ui'
import { Bars, Kpi } from '@/pages/admin/AdminOverview'
import { adminApi, ApiError } from '@/api/client'
import { useAdminKey } from '@/lib/adminAuth'
import { cn } from '@/lib/utils'
import type { AudienceStats } from '@/api/types'

/** Adoption target for the project (unique visitors). */
const VISITOR_GOAL = 30
const PERIODS = [7, 30, 90] as const
const REPORT_TIMEZONE = 'Asia/Almaty'
const DAY_MS = 86_400_000

const EVENT_LABEL: Record<string, string> = {
  pageview: 'Просмотры страниц',
  search: 'Поиски',
  booking: 'Записи на приём',
  favorite: 'Добавления в избранное',
  subscribe: 'Подписки на цену',
  assistant: 'Вопросы ассистенту',
}

/** Last `days` calendar days (oldest first) as YYYY-MM-DD in the report timezone. */
function lastDays(days: number): string[] {
  const fmt = new Intl.DateTimeFormat('en-CA', { timeZone: REPORT_TIMEZONE })
  const now = Date.now()
  return Array.from({ length: days }, (_, i) => fmt.format(new Date(now - (days - 1 - i) * DAY_MS)))
}

function DailyChart({ stats }: { stats: AudienceStats }) {
  const series = useMemo(() => {
    const byDate = new Map(stats.daily.map((d) => [d.date, d]))
    return lastDays(stats.days).map((date) => ({
      date,
      visitors: byDate.get(date)?.visitors ?? 0,
      pageviews: byDate.get(date)?.pageviews ?? 0,
    }))
  }, [stats])
  const max = Math.max(1, ...series.map((d) => d.visitors))

  return (
    <div>
      <div className="flex items-end gap-[2px] h-40" role="img" aria-label="Уникальные посетители по дням">
        {series.map((d) => (
          <div
            key={d.date}
            title={`${d.date}: ${d.visitors} посетителей, ${d.pageviews} просмотров`}
            className="flex-1 h-full flex items-end bg-surface-container rounded-sm"
          >
            <div
              className="w-full rounded-sm bg-primary"
              style={{ height: `${(d.visitors / max) * 100}%` }}
            />
          </div>
        ))}
      </div>
      <div className="flex justify-between mt-2 font-mono text-[12px] text-text-subtle">
        <span>{series[0]?.date}</span>
        <span>макс. {max} / день</span>
        <span>{series[series.length - 1]?.date}</span>
      </div>
    </div>
  )
}

function GoalProgress({ current }: { current: number }) {
  const reached = current >= VISITOR_GOAL
  const percent = Math.min(100, Math.round((current / VISITOR_GOAL) * 100))
  return (
    <section className="bg-surface-container-lowest dark:bg-surface-container border border-outline-variant rounded-xl p-5">
      <div className="flex items-center justify-between gap-3 flex-wrap mb-3">
        <h2 className="font-headline-md text-headline-md flex items-center gap-2">
          <Icon
            name={reached ? 'emoji_events' : 'flag'}
            className={cn('text-[24px]', reached ? 'text-success-green' : 'text-primary')}
          />
          Цель: {VISITOR_GOAL} пользователей
        </h2>
        <span className="font-price-display text-headline-md text-on-surface">
          {current} / {VISITOR_GOAL}
        </span>
      </div>
      <div className="h-3 bg-surface-container rounded-full overflow-hidden">
        <div
          className={cn('h-3 rounded-full', reached ? 'bg-success-green' : 'bg-primary')}
          style={{ width: `${percent}%` }}
        />
      </div>
      <p className="mt-2 font-body-sm text-text-subtle">
        {reached
          ? 'Цель достигнута. Считаются уникальные браузеры реальных людей — боты и админка исключены.'
          : `Осталось ${VISITOR_GOAL - current}. Считаются уникальные браузеры реальных людей — боты и админка исключены.`}
      </p>
    </section>
  )
}

export function AdminAudience() {
  const apiKey = useAdminKey()
  const [days, setDays] = useState<number>(30)
  const [stats, setStats] = useState<AudienceStats | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      setStats(await adminApi.analytics(apiKey, days))
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Не удалось загрузить статистику.')
    } finally {
      setLoading(false)
    }
  }, [apiKey, days])

  useEffect(() => {
    load()
  }, [load])

  const pages = useMemo(
    () => Object.fromEntries((stats?.top_pages ?? []).map((p) => [p.path, p.views])),
    [stats],
  )
  const searches = useMemo(
    () => Object.fromEntries((stats?.top_searches ?? []).map((s) => [s.label, s.count])),
    [stats],
  )
  const events = useMemo(
    () =>
      Object.fromEntries(
        Object.entries(stats?.events ?? {}).map(([k, v]) => [EVENT_LABEL[k] ?? k, v]),
      ),
    [stats],
  )

  return (
    <div className="space-y-8">
      <header className="flex items-center justify-between gap-3 flex-wrap">
        <h1 className="font-headline-lg text-headline-lg text-text-main dark:text-on-surface">Аудитория</h1>
        <div className="flex items-center gap-2">
          {PERIODS.map((p) => (
            <button
              key={p}
              onClick={() => setDays(p)}
              aria-pressed={days === p}
              className={cn(
                'px-3 py-1.5 rounded-lg font-label-bold text-[13px] border transition-colors',
                days === p
                  ? 'bg-primary text-on-primary border-primary'
                  : 'border-outline-variant text-on-surface-variant hover:bg-surface-container',
              )}
            >
              {p} дн.
            </button>
          ))}
          <button
            onClick={load}
            className="ml-2 text-primary font-label-bold text-[14px] flex items-center gap-1 hover:underline"
          >
            <Icon name="refresh" className="text-[18px]" /> Обновить
          </button>
        </div>
      </header>

      {error && (
        <div role="alert" className="border border-error/40 bg-error/5 text-error rounded-xl p-4 font-body-sm">
          {error}
        </div>
      )}

      {loading && !stats && (
        <div className="grid sm:grid-cols-3 lg:grid-cols-5 gap-4">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-24 w-full rounded-xl" />
          ))}
        </div>
      )}

      {stats && (
        <>
          <GoalProgress current={stats.total_visitors} />

          <section className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
            <Kpi icon="group" label="Всего посетителей" value={stats.total_visitors} />
            <Kpi icon="today" label="Сегодня" value={stats.visitors_today} />
            <Kpi icon="date_range" label="За 7 дней" value={stats.visitors_7d} />
            <Kpi icon="repeat" label="Вернулись повторно" value={stats.returning_visitors} tone="text-success-green" />
            <Kpi icon="visibility" label="Просмотров страниц" value={stats.pageviews} />
          </section>

          <section className="bg-surface-container-lowest dark:bg-surface-container border border-outline-variant rounded-xl p-5">
            <h2 className="font-headline-md text-headline-md mb-4">
              Уникальные посетители по дням ({stats.days} дн.)
            </h2>
            <DailyChart stats={stats} />
          </section>

          <div className="grid lg:grid-cols-2 gap-5">
            <section className="bg-surface-container-lowest dark:bg-surface-container border border-outline-variant rounded-xl p-5">
              <h2 className="font-headline-md text-headline-md mb-4">Популярные страницы</h2>
              <Bars data={pages} />
            </section>
            <section className="bg-surface-container-lowest dark:bg-surface-container border border-outline-variant rounded-xl p-5">
              <h2 className="font-headline-md text-headline-md mb-4">Что ищут</h2>
              <Bars data={searches} />
            </section>
          </div>

          <section className="bg-surface-container-lowest dark:bg-surface-container border border-outline-variant rounded-xl p-5">
            <h2 className="font-headline-md text-headline-md mb-4">Действия пользователей</h2>
            <Bars data={events} />
          </section>
        </>
      )}
    </div>
  )
}
