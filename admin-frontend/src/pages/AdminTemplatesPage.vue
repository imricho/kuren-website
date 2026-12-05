<script setup lang="ts">
/** Template usage, read only (no availability API). Ids map to catalog display names. */
import { computed } from 'vue'

import { adminApi, type Metric } from '@/api/admin'
import { useAppLocale } from '@/composables/useAppLocale'
import AdminPageHeader from '@/features/admin/components/AdminPageHeader.vue'
import LoadState from '@/features/admin/components/LoadState.vue'
import PeriodBar from '@/features/admin/components/PeriodBar.vue'
import StatusPill from '@/features/admin/components/StatusPill.vue'
import { categoryLabel, formatMetricValue, reasonText, templateName, variantName } from '@/features/admin/copy'
import { formatNumber } from '@/features/admin/format'
import { useAdminResource } from '@/features/admin/useAdminResource'
import { usePeriodQuery } from '@/features/admin/usePeriodQuery'

const { t, locale } = useAppLocale()
const { query } = usePeriodQuery()
const { data, state, error, refreshing, reload } = useAdminResource(() => adminApi.templates(query.value), () => query.value)
const rejected = computed(() => error.value?.status === 422)
const tz = computed(() => data.value?.period.timezone)

const hasValue = (m: Metric) => m.status !== 'unavailable' && typeof m.value === 'number'
/** When every row's period metrics are unavailable for the same reason, say it once above the table. */
const periodUnavailable = computed(() => {
  const items = data.value?.items ?? []
  const first = items[0]?.selected_in_period
  if (!first || first.status !== 'unavailable') return ''
  if (!items.every((i) => i.selected_in_period.status === 'unavailable' && i.published_in_period.status === 'unavailable')) return ''
  return reasonText(first.reason, first.since ?? data.value?.tracking_since, t, locale.value, tz.value)
})
const unavailableText = (m: Metric) => `${t('admUnavailable')}: ${reasonText(m.reason, m.since ?? data.value?.tracking_since, t, locale.value, tz.value)}`
</script>

<template>
  <AdminPageHeader :eyebrow="t('admGroupManagement')" :title="t('admNavTemplates')" :intro="t('admTemplatesIntro')" />
  <PeriodBar :period="data?.period ?? null" :generated-at="data?.generated_at ?? null" :refreshing="refreshing" :rejected="rejected" @refresh="reload" />
  <section class="adm-panel">
    <LoadState :state="state" :error="error" :blocks="1" @retry="reload">
      <template v-if="data">
        <p class="adm-hint" style="margin-bottom: 10px">{{ t('admSnapshotNote') }}</p>
        <p v-if="periodUnavailable" class="adm-hint" role="note" style="margin-bottom: 10px; color: var(--adm-lilac-ink)">
          {{ t('admPeriodUnavailableNote', { reason: periodUnavailable }) }}
        </p>
        <p v-if="!data.items.length" class="adm-muted">{{ t('admEmptyTemplates') }}</p>
        <div v-else class="adm-table-wrap">
          <table class="adm-table" data-testid="templates-table">
            <caption class="sr-only">{{ t('admNavTemplates') }}</caption>
            <thead>
              <tr>
                <th scope="col">{{ t('admColTemplate') }}</th>
                <th scope="col">{{ t('admColFamily') }}</th>
                <th scope="col">{{ t('admColSelectable') }}</th>
                <th scope="col">{{ t('admColCategories') }}</th>
                <th scope="col">{{ t('admColVariants') }}</th>
                <th scope="col" class="num">{{ t('admColSelectedNow') }}</th>
                <th scope="col" class="num">{{ t('admColPublishedNow') }}</th>
                <th scope="col" class="num">{{ t('admMetricSelectedInPeriod') }}</th>
                <th scope="col" class="num">{{ t('admMetricPublishedInPeriod') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in data.items" :key="item.id" :data-template="item.id">
                <th scope="row" style="font-weight: 600; color: inherit; font-size: 13px">
                  {{ templateName(item.id) }}
                  <div v-if="templateName(item.id) !== item.id" class="adm-small adm-muted" style="font-weight: 400">{{ item.id }}</div>
                </th>
                <td style="white-space: nowrap">{{ item.family === 'temuvibe' ? 'Temuvibe' : 'Catalog' }}</td>
                <td><StatusPill :tone="item.selectable ? 'ok' : 'planned'">{{ item.selectable ? t('admYes') : t('admNo') }}</StatusPill></td>
                <td>{{ item.categories.map((c) => categoryLabel(c, locale)).join(', ') || t('admDash') }}</td>
                <td>{{ item.variants === null ? t('admAllVariants') : item.variants.map((v) => variantName(v, locale)).join(', ') || t('admDash') }}</td>
                <td class="num">{{ formatNumber(item.selected_now, locale) }}</td>
                <td class="num">{{ formatNumber(item.published_now, locale) }}</td>
                <td v-for="m in [item.selected_in_period, item.published_in_period]" :key="m.key" class="num" :data-status="m.status">
                  <template v-if="hasValue(m)">
                    {{ formatMetricValue(m, locale) }}
                    <div v-if="m.status === 'partial'" class="adm-small adm-muted">{{ t('admObservationOpen') }}</div>
                  </template>
                  <span v-else-if="periodUnavailable" :title="unavailableText(m)">{{ t('admDash') }}<span class="sr-only"> {{ unavailableText(m) }}</span></span>
                  <span v-else class="adm-small" style="white-space: normal; color: var(--adm-lilac-ink)">{{ unavailableText(m) }}</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>
    </LoadState>
  </section>
</template>
