<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { adminApi, type CohortStepKey, type GrowthQuery } from '@/api/admin'
import { useAppLocale, type AppMessageKey } from '@/composables/useAppLocale'
import AdminPageHeader from '@/features/admin/components/AdminPageHeader.vue'
import LoadState from '@/features/admin/components/LoadState.vue'
import MetricGrid from '@/features/admin/components/MetricGrid.vue'
import PeriodBar from '@/features/admin/components/PeriodBar.vue'
import StatusPill from '@/features/admin/components/StatusPill.vue'
import { reasonText } from '@/features/admin/copy'
import { formatDay, formatNumber, formatPercentRatio, isIsoDay } from '@/features/admin/format'
import { useAdminResource } from '@/features/admin/useAdminResource'
import { usePeriodQuery, validatePeriod, type PeriodError } from '@/features/admin/usePeriodQuery'

const { t, locale } = useAppLocale()
const route = useRoute()
const router = useRouter()
const { query: periodQuery } = usePeriodQuery()

const params = computed<GrowthQuery>(() => {
  const q: GrowthQuery = { ...periodQuery.value }
  const from = route.query.cohort_from
  const to = route.query.cohort_to
  if (isIsoDay(from) && isIsoDay(to) && from <= to) Object.assign(q, { cohort_from: from, cohort_to: to })
  return q
})
const { data, state, error, refreshing, reload } = useAdminResource(() => adminApi.growth(params.value), () => params.value)
const rejected = computed(() => error.value?.status === 422)
const cohort = computed(() => data.value?.cohort ?? null)
const tz = computed(() => data.value?.period.timezone)

// Cohort date inputs (registration dates), applied to the URL on submit.
const cohortFrom = ref('')
const cohortTo = ref('')
const cohortError = ref<PeriodError>(null)
watch(cohort, (c) => {
  if (c) {
    cohortFrom.value = c.from
    cohortTo.value = c.to
  }
}, { immediate: true })
function applyCohort() {
  cohortError.value = validatePeriod(cohortFrom.value, cohortTo.value)
  if (!cohortError.value) void router.push({ query: { ...route.query, cohort_from: cohortFrom.value, cohort_to: cohortTo.value } })
}
const COHORT_ERROR: Record<Exclude<PeriodError, null>, AppMessageKey> = { missing: 'admPeriodMissing', order: 'admPeriodInvalidOrder', too_long: 'admPeriodTooLong' }

const STEP: Record<CohortStepKey, AppMessageKey> = {
  registered: 'admStepRegistered',
  invitation_created: 'admStepInvitationCreated',
  template_selected: 'admStepTemplateSelected',
  first_published: 'admStepFirstPublished',
}
</script>

<template>
  <AdminPageHeader :eyebrow="t('admGroupInsights')" :title="t('admNavGrowth')" :intro="t('admGrowthIntro')" />
  <PeriodBar :period="data?.period ?? null" :generated-at="data?.generated_at ?? null" :refreshing="refreshing" :rejected="rejected" @refresh="reload" />
  <LoadState :state="state" :error="error" :blocks="2" @retry="reload">
    <template v-if="data && cohort">
      <section class="adm-panel" aria-labelledby="growth-cohort" data-testid="cohort">
        <div class="adm-panel-title">
          <h2 id="growth-cohort">{{ t('admCohortTitle') }}</h2>
          <StatusPill v-if="cohort.status === 'partial'" tone="warning">{{ t('admObservationOpen') }}</StatusPill>
        </div>
        <p>{{ t('admCohortExplain', { from: formatDay(cohort.from, locale), to: formatDay(cohort.to, locale), days: cohort.window_days }) }}</p>
        <p class="adm-hint">
          {{ cohort.registered !== null ? t('admCohortDenominator', { count: formatNumber(cohort.registered, locale) }) : t('admCohortDenominatorUnknown') }}
        </p>

        <form class="adm-custom" style="margin-top: 12px" novalidate @submit.prevent="applyCohort">
          <label class="adm-field">{{ t('admCohortFrom') }}<input v-model="cohortFrom" class="adm-input" type="date" name="cohort_from" :aria-invalid="cohortError ? 'true' : undefined" /></label>
          <label class="adm-field">{{ t('admCohortTo') }}<input v-model="cohortTo" class="adm-input" type="date" name="cohort_to" :aria-invalid="cohortError ? 'true' : undefined" /></label>
          <button type="submit" class="adm-btn">{{ t('admCohortApply') }}</button>
          <p v-if="cohortError" class="adm-field-error" role="alert">{{ t(COHORT_ERROR[cohortError]) }}</p>
        </form>

        <div v-if="cohort.status === 'unavailable'" class="adm-note" style="margin-top: 12px" data-testid="cohort-unavailable">
          <strong>{{ t('admUnavailable') }}.</strong> {{ reasonText(cohort.reason, data.tracking_since, t, locale, tz) }}
        </div>
        <template v-else>
          <ol class="adm-flow">
            <li v-for="step in cohort.steps" :key="step.key" :data-step="step.key">
              <strong>{{ step.users !== null ? formatNumber(step.users, locale) : t('admUnavailable') }}</strong>
              <span>{{ STEP[step.key] ? t(STEP[step.key]) : step.key }}</span>
              <span v-if="step.rate !== null && step.key !== 'registered'">{{ t('admCohortRate', { pct: formatPercentRatio(step.rate, locale) }) }}</span>
            </li>
          </ol>
          <dl class="adm-dl" style="margin-top: 14px">
            <dt>{{ t('admMedianDays') }}</dt>
            <dd>{{ cohort.median_days_to_first_publish !== null ? t('admMedianDaysValue', { days: formatNumber(cohort.median_days_to_first_publish, locale, 1) }) : t('admMedianDaysNone') }}</dd>
          </dl>
        </template>
      </section>

      <section aria-labelledby="growth-period" style="display: flex; flex-direction: column; gap: 10px">
        <h2 id="growth-period" style="font-size: 19px">{{ t('admPeriodMetrics') }}</h2>
        <MetricGrid :metrics="data.metrics" :timezone="tz" :tracking-since="data.tracking_since" />
      </section>
    </template>
  </LoadState>
</template>
