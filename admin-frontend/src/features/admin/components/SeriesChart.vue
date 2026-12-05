<script setup lang="ts">
/**
 * Daily bars, hand-rolled. The bars are one image with a text summary (role="img" +
 * aria-label); the exact values are in a real <table> behind a toggle.
 */
import { computed, ref, useId } from 'vue'

import type { SeriesPoint } from '@/api/admin'
import { useAppLocale } from '@/composables/useAppLocale'

import { formatDay, formatDayShort, formatNumber } from '../format'

const props = defineProps<{ title: string; points: readonly SeriesPoint[] }>()
const { t, locale } = useAppLocale()
const id = useId()
const showTable = ref(false)

const max = computed(() => Math.max(0, ...props.points.map((p) => p.value)))
const total = computed(() => props.points.reduce((s, p) => s + p.value, 0))
const summary = computed(() => {
  const pts = props.points
  if (!pts.length) return t('admChartSummaryEmpty', { title: props.title })
  const top = pts.reduce((a, b) => (b.value > a.value ? b : a))
  return t('admChartSummary', {
    title: props.title,
    days: pts.length,
    from: formatDay(pts[0]!.date, locale.value),
    to: formatDay(pts[pts.length - 1]!.date, locale.value),
    total: formatNumber(total.value, locale.value),
    max: formatNumber(top.value, locale.value),
    maxDate: formatDay(top.date, locale.value),
  })
})
</script>

<template>
  <div>
    <p v-if="!points.length" class="adm-muted">{{ t('admNoData') }}</p>
    <template v-else>
      <div class="adm-chart" role="img" :aria-label="summary" data-testid="series-chart">
        <span
          v-for="p in points"
          :key="p.date"
          :class="{ 'is-zero': p.value === 0 }"
          :style="{ height: `${max ? Math.max((p.value / max) * 100, p.value ? 2 : 0) : 0}%` }"
        />
      </div>
      <div class="adm-axis" aria-hidden="true">
        <span>{{ formatDayShort(points[0]!.date, locale) }}</span>
        <span>{{ formatDayShort(points[points.length - 1]!.date, locale) }}</span>
      </div>
    </template>
    <button
      v-if="points.length"
      type="button"
      class="adm-btn adm-btn--small"
      style="margin-top: 10px"
      :aria-expanded="showTable ? 'true' : 'false'"
      :aria-controls="`${id}-table`"
      @click="showTable = !showTable"
    >
      {{ showTable ? t('admHideTable') : t('admShowTable') }}
    </button>
    <div v-show="showTable" :id="`${id}-table`" class="adm-chart-table">
      <table class="adm-table">
        <caption>{{ title }}</caption>
        <thead>
          <tr><th scope="col">{{ t('admDate') }}</th><th scope="col" class="num">{{ t('admValue') }}</th></tr>
        </thead>
        <tbody>
          <tr v-for="p in points" :key="p.date">
            <th scope="row" style="font-weight: 400; color: inherit">{{ formatDay(p.date, locale) }}</th>
            <td class="num">{{ formatNumber(p.value, locale) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
