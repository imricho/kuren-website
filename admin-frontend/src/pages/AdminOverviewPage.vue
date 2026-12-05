<script setup lang="ts">
import { computed } from 'vue'

import { adminApi, type AttentionItem } from '@/api/admin'
import { useAppLocale, type AppMessageKey } from '@/composables/useAppLocale'
import AdminPageHeader from '@/features/admin/components/AdminPageHeader.vue'
import BreakdownList from '@/features/admin/components/BreakdownList.vue'
import LoadState from '@/features/admin/components/LoadState.vue'
import MetricGrid from '@/features/admin/components/MetricGrid.vue'
import PeriodBar from '@/features/admin/components/PeriodBar.vue'
import StatusPill from '@/features/admin/components/StatusPill.vue'
import { attentionLabel, categoryLabel, invitationStatusLabel } from '@/features/admin/copy'
import { formatNumber } from '@/features/admin/format'
import { useAdminResource } from '@/features/admin/useAdminResource'
import { usePeriodQuery } from '@/features/admin/usePeriodQuery'
import { useAdminStore } from '@/stores/admin'

const { t, locale } = useAppLocale()
const admin = useAdminStore()
const { query } = usePeriodQuery()
const { data, state, error, refreshing, reload } = useAdminResource(() => adminApi.overview(query.value), () => query.value)
const rejected = computed(() => error.value?.status === 422)

const categories = computed(() =>
  (data.value?.invitations_by_category ?? []).map((b) => ({ key: b.key, label: categoryLabel(b.key, locale.value), value: b.value })),
)
const statuses = computed(() =>
  (data.value?.status_snapshot ?? []).map((b) => ({ key: b.key, label: invitationStatusLabel(b.key, t), value: b.value })),
)

const SEVERITY: Record<AttentionItem['severity'], { tone: 'issue' | 'planned' | 'ok'; label: AppMessageKey }> = {
  issue: { tone: 'issue', label: 'admSeverityIssue' },
  unmonitored: { tone: 'planned', label: 'admSeverityUnmonitored' },
  ok: { tone: 'ok', label: 'admSeverityOk' },
}
function attentionValue(item: AttentionItem): string {
  if (item.value === null) return ''
  const value = formatNumber(item.value, locale.value)
  return item.window_hours ? t('admAttentionValue', { value, hours: item.window_hours }) : t('admAttentionValueNoWindow', { value })
}
</script>

<template>
  <AdminPageHeader :eyebrow="t('admOverviewEyebrow')" :title="t('admOverviewTitle')" :intro="t('admOverviewIntro')" />
  <PeriodBar :period="data?.period ?? null" :generated-at="data?.generated_at ?? null" :refreshing="refreshing" :rejected="rejected" @refresh="reload" />
  <LoadState :state="state" :error="error" @retry="reload">
    <template v-if="data">
      <MetricGrid :metrics="data.metrics" :timezone="data.period.timezone" />
      <div class="adm-columns">
        <section class="adm-panel" aria-labelledby="ov-cat">
          <div class="adm-panel-title"><h2 id="ov-cat">{{ t('admByCategory') }}</h2><span class="adm-hint">{{ t('admByCategoryHint') }}</span></div>
          <BreakdownList :rows="categories" :label="t('admByCategory')" />
        </section>
        <section class="adm-panel" aria-labelledby="ov-status">
          <div class="adm-panel-title"><h2 id="ov-status">{{ t('admStatusSnapshot') }}</h2><span class="adm-hint">{{ t('admStatusSnapshotHint') }}</span></div>
          <BreakdownList :rows="statuses" :label="t('admStatusSnapshot')" />
          <p class="adm-hint" style="margin-top: 10px">{{ t('admDraftsNote') }}</p>
        </section>
      </div>
      <section class="adm-panel" aria-labelledby="ov-attention" data-testid="needs-attention">
        <div class="adm-panel-title">
          <h2 id="ov-attention">{{ t('admNeedsAttention') }}</h2>
          <RouterLink v-if="data.needs_attention && admin.can('operations:read')" :to="{ name: 'admin-operations' }" class="adm-btn adm-btn--small">{{ t('admOpenOperations') }}</RouterLink>
        </div>
        <p v-if="data.needs_attention === null" class="adm-muted">{{ t('admNeedsAttentionHidden') }}</p>
        <p v-else-if="!data.needs_attention.length" class="adm-muted">{{ t('admNeedsAttentionEmpty') }}</p>
        <ul v-else class="adm-rows">
          <li v-for="item in data.needs_attention" :key="item.key" :data-key="item.key">
            <div>
              <strong>{{ attentionLabel(item.key, t) }}</strong>
              <p v-if="attentionValue(item)" class="adm-hint">{{ attentionValue(item) }}</p>
            </div>
            <StatusPill :tone="SEVERITY[item.severity]?.tone ?? 'planned'">{{ SEVERITY[item.severity] ? t(SEVERITY[item.severity].label) : item.severity }}</StatusPill>
          </li>
        </ul>
      </section>
    </template>
  </LoadState>
</template>
