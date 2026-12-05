/**
 * Locale-aware formatting for the admin workspace (Intl only; no libraries).
 */
import type { AppLocale } from '@/composables/useAppLocale'

export const DEFAULT_ADMIN_TZ = 'Asia/Jakarta'

const intlLocale = (locale: AppLocale) => (locale === 'id' ? 'id-ID' : 'en-GB')

export function formatNumber(value: number, locale: AppLocale, maxFractionDigits = 0): string {
  return new Intl.NumberFormat(intlLocale(locale), { maximumFractionDigits: maxFractionDigits }).format(value)
}

/** `ratio` is 0..1. */
export function formatPercentRatio(ratio: number, locale: AppLocale): string {
  return new Intl.NumberFormat(intlLocale(locale), { style: 'percent', maximumFractionDigits: 1 }).format(ratio)
}

const BYTE_UNITS = ['byte', 'kilobyte', 'megabyte', 'gigabyte', 'terabyte'] as const

/** Human-readable size with SI units (1 kB = 1000 bytes), e.g. "1.5 GB". */
export function formatBytes(bytes: number, locale: AppLocale): string {
  let value = Math.max(0, bytes)
  let i = 0
  while (value >= 1000 && i < BYTE_UNITS.length - 1) {
    value /= 1000
    i++
  }
  return new Intl.NumberFormat(intlLocale(locale), {
    style: 'unit',
    unit: BYTE_UNITS[i],
    unitDisplay: i === 0 ? 'long' : 'short',
    maximumFractionDigits: i === 0 ? 0 : 1,
  }).format(value)
}

/** A calendar date 'YYYY-MM-DD' (already in the right time zone) → "5 Dec 2026". */
export function formatDay(day: string, locale: AppLocale): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(day)
  if (!m) return day
  const date = new Date(Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]), 12))
  return new Intl.DateTimeFormat(intlLocale(locale), { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' }).format(date)
}

/** Short axis label "5 Dec". */
export function formatDayShort(day: string, locale: AppLocale): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(day)
  if (!m) return day
  const date = new Date(Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]), 12))
  return new Intl.DateTimeFormat(intlLocale(locale), { day: 'numeric', month: 'short', timeZone: 'UTC' }).format(date)
}

function safeZone(tz: string | undefined): string {
  if (!tz) return DEFAULT_ADMIN_TZ
  try {
    new Intl.DateTimeFormat('en', { timeZone: tz })
    return tz
  } catch {
    return DEFAULT_ADMIN_TZ
  }
}

/** ISO instant → date in `tz`, e.g. "5 Dec 2026". */
export function formatInstantDate(iso: string | null | undefined, locale: AppLocale, tz?: string): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return new Intl.DateTimeFormat(intlLocale(locale), { day: 'numeric', month: 'short', year: 'numeric', timeZone: safeZone(tz) }).format(d)
}

/** ISO instant → date + time in `tz`, e.g. "5 Dec 2026, 14:03". */
export function formatInstant(iso: string | null | undefined, locale: AppLocale, tz?: string): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return new Intl.DateTimeFormat(intlLocale(locale), {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    timeZone: safeZone(tz),
  }).format(d)
}

/** Today's calendar date in `tz` as 'YYYY-MM-DD'. */
export function todayIn(tz: string = DEFAULT_ADMIN_TZ, now: Date = new Date()): string {
  // en-CA formats as YYYY-MM-DD.
  return new Intl.DateTimeFormat('en-CA', { year: 'numeric', month: '2-digit', day: '2-digit', timeZone: safeZone(tz) }).format(now)
}

/** Add whole days to a 'YYYY-MM-DD' date. */
export function addDays(day: string, days: number): string {
  const [y, m, d] = day.split('-').map(Number)
  const date = new Date(Date.UTC(y!, m! - 1, d! + days))
  return date.toISOString().slice(0, 10)
}

/** Inclusive number of days between two 'YYYY-MM-DD' dates. */
export function spanDays(from: string, to: string): number {
  const a = Date.parse(`${from}T00:00:00Z`)
  const b = Date.parse(`${to}T00:00:00Z`)
  return Math.round((b - a) / 86_400_000) + 1
}

export const isIsoDay = (value: unknown): value is string => typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value) && !Number.isNaN(Date.parse(`${value}T00:00:00Z`))

/** "rsvp_submit_server_errors" → "Rsvp submit server errors" (fallback label for unknown keys). */
export function humanizeKey(key: string): string {
  const s = key.replace(/[_:-]+/g, ' ').trim()
  return s ? s[0]!.toUpperCase() + s.slice(1) : key
}
