<script setup lang="ts">
/**
 * Period picker shared by metric pages: last 7 / 30 / 90 days or a custom from–to range,
 * kept in the URL. Shows the period's time zone (from the response), when the data was
 * generated, and a Refresh button.
 */
import { computed, ref, useId, watch } from 'vue'

import type { Period } from '@/api/admin'
import { useAppLocale, type AppMessageKey } from '@/composables/useAppLocale'

import { DEFAULT_ADMIN_TZ, formatDay, formatInstant } from '../format'
import { PRESET_DAYS, presetRange, usePeriodQuery, validatePeriod, type PeriodError } from '../usePeriodQuery'

const props = withDefaults(defineProps<{ period: Period | null; generatedAt: string | null; refreshing?: boolean; rejected?: boolean }>(), {
  refreshing: false,
  rejected: false,
})
const emit = defineEmits<{ refresh: [] }>()
const { t, locale } = useAppLocale()
const { setPeriod } = usePeriodQuery()
const id = useId()

const tz = computed(() => props.period?.timezone ?? DEFAULT_ADMIN_TZ)
const PRESET_LABEL: Record<(typeof PRESET_DAYS)[number], AppMessageKey> = { 7: 'admLast7', 30: 'admLast30', 90: 'admLast90' }

const activePreset = computed(() => {
  const p = props.period
  if (!p) return null
  return PRESET_DAYS.find((days) => {
    const r = presetRange(days, tz.value)
    return r.from === p.from && r.to === p.to
  }) ?? null
})

const customOpen = ref(false)
const from = ref('')
const to = ref('')
const error = ref<PeriodError>(null)
watch(
  () => props.period,
  (p) => {
    if (p) {
      from.value = p.from
      to.value = p.to
    }
  },
  { immediate: true },
)
watch(activePreset, (preset) => {
  if (preset === null && props.period) customOpen.value = true
}, { immediate: true })

function choosePreset(days: number) {
  customOpen.value = false
  error.value = null
  const r = presetRange(days, tz.value)
  setPeriod(r.from, r.to)
}

function applyCustom() {
  error.value = validatePeriod(from.value, to.value)
  if (!error.value) setPeriod(from.value, to.value)
}

const ERROR_TEXT: Record<Exclude<PeriodError, null>, AppMessageKey> = {
  missing: 'admPeriodMissing',
  order: 'admPeriodInvalidOrder',
  too_long: 'admPeriodTooLong',
}
</script>

<template>
  <section class="adm-periodbar" :aria-label="t('admPeriod')">
    <fieldset class="adm-presets">
      <legend>{{ t('admPeriod') }}</legend>
      <button
        v-for="days in PRESET_DAYS"
        :key="days"
        type="button"
        class="adm-chip"
        :aria-pressed="activePreset === days && !customOpen ? 'true' : 'false'"
        @click="choosePreset(days)"
      >
        {{ t(PRESET_LABEL[days]) }}
      </button>
      <button
        type="button"
        class="adm-chip"
        :aria-pressed="customOpen ? 'true' : 'false'"
        :aria-expanded="customOpen ? 'true' : 'false'"
        :aria-controls="`${id}-custom`"
        @click="customOpen = !customOpen"
      >
        {{ t('admCustom') }}
      </button>
    </fieldset>

    <form v-show="customOpen" :id="`${id}-custom`" class="adm-custom" novalidate @submit.prevent="applyCustom">
      <label class="adm-field">
        {{ t('admFrom') }}
        <input v-model="from" class="adm-input" type="date" name="from" :aria-invalid="error ? 'true' : undefined" :aria-describedby="error ? `${id}-err` : undefined" />
      </label>
      <label class="adm-field">
        {{ t('admTo') }}
        <input v-model="to" class="adm-input" type="date" name="to" :aria-invalid="error ? 'true' : undefined" :aria-describedby="error ? `${id}-err` : undefined" />
      </label>
      <button type="submit" class="adm-btn adm-btn--primary">{{ t('admApply') }}</button>
      <p v-if="error" :id="`${id}-err`" class="adm-field-error" role="alert">{{ t(ERROR_TEXT[error]) }}</p>
    </form>
    <p v-if="rejected" class="adm-field-error" role="alert">{{ t('admPeriodRejected') }}</p>

    <div class="adm-period-meta">
      <span v-if="period" data-testid="period-range">{{ t('admPeriodRange', { from: formatDay(period.from, locale), to: formatDay(period.to, locale) }) }}</span>
      <span>{{ t('admTimezone', { tz }) }}</span>
      <span v-if="generatedAt">{{ t('admUpdated', { time: formatInstant(generatedAt, locale, tz) }) }}</span>
      <span class="sr-only" role="status">{{ refreshing ? t('admRefreshing') : '' }}</span>
      <button type="button" class="adm-btn adm-btn--small" :aria-busy="refreshing ? 'true' : undefined" data-action="refresh" @click="emit('refresh')">
        {{ refreshing ? t('admRefreshing') : t('admRefresh') }}
      </button>
    </div>
  </section>
</template>
