<script setup lang="ts">
import { computed } from 'vue'

import { adminApi } from '@/api/admin'
import { useAppLocale } from '@/composables/useAppLocale'
import AdminPageHeader from '@/features/admin/components/AdminPageHeader.vue'
import BreakdownList from '@/features/admin/components/BreakdownList.vue'
import LoadState from '@/features/admin/components/LoadState.vue'
import MetricGrid from '@/features/admin/components/MetricGrid.vue'
import PeriodBar from '@/features/admin/components/PeriodBar.vue'
import { categoryLabel, draftAgeLabel, variantName } from '@/features/admin/copy'
import { formatNumber } from '@/features/admin/format'
import { useAdminResource } from '@/features/admin/useAdminResource'
import { usePeriodQuery } from '@/features/admin/usePeriodQuery'

const { t, locale } = useAppLocale()
const { query } = usePeriodQuery()
const { data, state, error, refreshing, reload } = useAdminResource(() => adminApi.events(query.value), () => query.value)
const rejected = computed(() => error.value?.status === 422)

const byCategory = computed(() => (data.value?.created_by_category ?? []).map((b) => ({ key: b.key, label: categoryLabel(b.key, locale.value), value: b.value })))
const byVariant = computed(() => (data.value?.created_by_variant ?? []).map((b) => ({ key: b.key, label: variantName(b.key, locale.value), value: b.value })))
const AGE_ORDER = ['lt_7d', 'd7_30', 'd30_90', 'gt_90d']
const byAge = computed(() =>
  [...(data.value?.drafts_by_age ?? [])]
    .sort((a, b) => AGE_ORDER.indexOf(a.key) - AGE_ORDER.indexOf(b.key))
    .map((b) => ({ key: b.key, label: draftAgeLabel(b.key, t), value: b.value })),
)
</script>

<template>
  <AdminPageHeader :eyebrow="t('admGroupInsights')" :title="t('admNavEvents')" :intro="t('admEventsIntro')" />
  <PeriodBar :period="data?.period ?? null" :generated-at="data?.generated_at ?? null" :refreshing="refreshing" :rejected="rejected" @refresh="reload" />
  <LoadState :state="state" :error="error" @retry="reload">
    <template v-if="data">
      <MetricGrid :metrics="data.metrics" :timezone="data.period.timezone" />
      <div class="adm-columns">
        <section class="adm-panel" aria-labelledby="ev-cat">
          <div class="adm-panel-title"><h2 id="ev-cat">{{ t('admByCategory') }}</h2><span class="adm-hint">{{ t('admByCategoryHint') }}</span></div>
          <BreakdownList :rows="byCategory" :label="t('admByCategory')" />
        </section>
        <section class="adm-panel" aria-labelledby="ev-variant">
          <div class="adm-panel-title"><h2 id="ev-variant">{{ t('admByVariant') }}</h2><span class="adm-hint">{{ t('admByCategoryHint') }}</span></div>
          <BreakdownList :rows="byVariant" :label="t('admByVariant')" />
        </section>
        <section class="adm-panel" aria-labelledby="ev-age">
          <div class="adm-panel-title"><h2 id="ev-age">{{ t('admDraftsByAge') }}</h2><span class="adm-hint">{{ t('admDraftsByAgeHint') }}</span></div>
          <BreakdownList :rows="byAge" :label="t('admDraftsByAge')" />
          <p class="adm-hint" style="margin-top: 10px">{{ t('admDraftsNote') }}</p>
        </section>
        <section class="adm-panel" aria-labelledby="ev-tpl">
          <div class="adm-panel-title"><h2 id="ev-tpl">{{ t('admTemplatesInUse') }}</h2><span class="adm-hint">{{ t('admKindSnapshot') }}</span></div>
          <dl class="adm-dl">
            <dt>{{ t('admTemplatesSelectedNow') }}</dt><dd>{{ formatNumber(data.templates.selected_now, locale) }}</dd>
            <dt>{{ t('admTemplatesPublishedNow') }}</dt><dd>{{ formatNumber(data.templates.published_now, locale) }}</dd>
          </dl>
        </section>
      </div>
    </template>
  </LoadState>
</template>
