/**
 * The metric period lives in the URL (`?from=YYYY-MM-DD&to=YYYY-MM-DD`), so links and
 * reloads keep it. Missing/invalid values mean "server default" (last 30 days).
 */
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import type { PeriodQuery } from '@/api/admin'

import { addDays, isIsoDay, spanDays, todayIn } from './format'

export const MAX_PERIOD_DAYS = 366
export const PRESET_DAYS = [7, 30, 90] as const

export type PeriodError = 'missing' | 'order' | 'too_long' | null

export function validatePeriod(from: string, to: string): PeriodError {
  if (!isIsoDay(from) || !isIsoDay(to)) return 'missing'
  if (from > to) return 'order'
  if (spanDays(from, to) > MAX_PERIOD_DAYS) return 'too_long'
  return null
}

/** The last `days` days ending today in `tz` (inclusive). */
export function presetRange(days: number, tz?: string, now?: Date): { from: string; to: string } {
  const to = todayIn(tz, now)
  return { from: addDays(to, -(days - 1)), to }
}

export function usePeriodQuery() {
  const route = useRoute()
  const router = useRouter()

  /** Params for the API (only valid, explicit values). */
  const query = computed<PeriodQuery>(() => {
    const from = route.query.from
    const to = route.query.to
    if (isIsoDay(from) && isIsoDay(to) && validatePeriod(from, to) === null) return { from, to }
    return {}
  })

  function setPeriod(from: string, to: string) {
    void router.push({ query: { ...route.query, from, to } })
  }

  return { query, setPeriod }
}
