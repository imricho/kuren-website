<script setup lang="ts">
/**
 * One metric from the API: label, kind (period total / snapshot / cohort), unit and a short
 * honest definition. `unavailable` never shows a number (never 0) — it states why.
 * `partial` shows the value with an "observation still open" note.
 */
import { computed } from 'vue'

import type { Metric } from '@/api/admin'
import { useAppLocale } from '@/composables/useAppLocale'

import { formatMetricValue, kindLabel, metricDefinition, metricLabel, reasonText, unitLabel } from '../copy'

const props = defineProps<{ metric: Metric; timezone?: string; trackingSince?: string | null }>()
const { t, locale } = useAppLocale()

const label = computed(() => metricLabel(props.metric.key, t))
const definition = computed(() => metricDefinition(props.metric.key, t))
const hasValue = computed(() => props.metric.status !== 'unavailable' && typeof props.metric.value === 'number')
const value = computed(() => (hasValue.value ? formatMetricValue(props.metric, locale.value) : ''))
/** Bytes/ms/percent carry their unit in the value; others show it beside the number. */
const showUnit = computed(() => !['bytes', 'ms', 'percent'].includes(props.metric.unit))
const reason = computed(() =>
  reasonText(props.metric.reason, props.metric.since ?? props.trackingSince, t, locale.value, props.timezone),
)
</script>

<template>
  <article class="adm-panel adm-metric" :data-metric="metric.key" :data-status="metric.status">
    <div class="adm-metric-top">
      <h3 class="adm-metric-label">{{ label }}</h3>
      <span class="adm-metric-kind">{{ kindLabel(metric.kind, t) }}</span>
    </div>
    <p v-if="hasValue" class="adm-metric-value" data-testid="metric-value">
      {{ value }}<span v-if="showUnit" class="adm-metric-unit">{{ unitLabel(metric.unit, t) }}</span>
    </p>
    <div v-else class="adm-metric-unavailable" data-testid="metric-unavailable">
      <strong>{{ t('admUnavailable') }}</strong>
      <span class="adm-metric-reason">{{ reason }}</span>
    </div>
    <p v-if="hasValue && metric.status === 'partial'" class="adm-metric-note" data-testid="metric-partial">{{ t('admObservationOpen') }}</p>
    <p v-if="definition" class="adm-metric-def">{{ definition }}</p>
  </article>
</template>
