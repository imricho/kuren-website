<script setup lang="ts">
/** Labelled counts with a proportional bar (decorative; the number and share are text). */
import { computed } from 'vue'

import { useAppLocale } from '@/composables/useAppLocale'

import { formatNumber, formatPercentRatio } from '../format'

const props = defineProps<{ rows: readonly { key: string; label: string; value: number }[]; label?: string }>()
const { t, locale } = useAppLocale()
const total = computed(() => props.rows.reduce((sum, r) => sum + (r.value || 0), 0))
const max = computed(() => Math.max(0, ...props.rows.map((r) => r.value)))
</script>

<template>
  <p v-if="!rows.length || total === 0" class="adm-muted">{{ t('admNoData') }}</p>
  <ul v-else class="adm-break" :aria-label="label">
    <li v-for="row in rows" :key="row.key" :data-key="row.key">
      <span>{{ row.label }}</span>
      <span class="adm-break-bar" aria-hidden="true"><span :style="{ width: `${max ? (row.value / max) * 100 : 0}%` }" /></span>
      <span class="adm-break-value">
        {{ formatNumber(row.value, locale) }}
        <small>{{ t('admShare', { pct: formatPercentRatio(row.value / total, locale) }) }}</small>
      </span>
    </li>
  </ul>
</template>
