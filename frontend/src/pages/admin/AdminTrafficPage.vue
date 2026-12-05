<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { adminApi } from '@/api/admin'
import { useAppLocale } from '@/composables/useAppLocale'
import AdminPageHeader from '@/features/admin/components/AdminPageHeader.vue'
import BreakdownList from '@/features/admin/components/BreakdownList.vue'
import LoadState from '@/features/admin/components/LoadState.vue'
import MetricGrid from '@/features/admin/components/MetricGrid.vue'
import PeriodBar from '@/features/admin/components/PeriodBar.vue'
import SeriesChart from '@/features/admin/components/SeriesChart.vue'
import { sourceLabel } from '@/features/admin/copy'
import { formatInstantDate } from '@/features/admin/format'
import { useAdminResource } from '@/features/admin/useAdminResource'
import { usePeriodQuery } from '@/features/admin/usePeriodQuery'

type Tab = 'website' | 'invitations'
const TABS: readonly Tab[] = ['website', 'invitations']

const { t, locale } = useAppLocale()
const route = useRoute()
const router = useRouter()
const { query } = usePeriodQuery()
const { data, state, error, refreshing, reload } = useAdminResource(() => adminApi.traffic(query.value), () => query.value)
const rejected = computed(() => error.value?.status === 422)

// The tab is in the URL (?tab=invitations) so it survives reloads and period changes.
const tab = computed<Tab>(() => (route.query.tab === 'invitations' ? 'invitations' : 'website'))
const tabButtons = ref<HTMLButtonElement[]>([])
function select(next: Tab, focus = false) {
  void router.replace({ query: { ...route.query, tab: next === 'website' ? undefined : next } })
  if (focus) void nextTick(() => tabButtons.value[TABS.indexOf(next)]?.focus())
}
function onKey(event: KeyboardEvent) {
  const i = TABS.indexOf(tab.value)
  let next: number | null = null
  if (event.key === 'ArrowRight') next = (i + 1) % TABS.length
  else if (event.key === 'ArrowLeft') next = (i - 1 + TABS.length) % TABS.length
  else if (event.key === 'Home') next = 0
  else if (event.key === 'End') next = TABS.length - 1
  if (next === null) return
  event.preventDefault()
  select(TABS[next]!, true)
}

const surface = computed(() => (data.value ? data.value[tab.value] : null))
const sources = computed(() => (surface.value?.sources ?? []).map((b) => ({ key: b.key, label: sourceLabel(b.key, t), value: b.value })))
const tz = computed(() => data.value?.period.timezone)
</script>

<template>
  <AdminPageHeader :eyebrow="t('admGroupInsights')" :title="t('admNavTraffic')" :intro="t('admTrafficIntro')" />
  <PeriodBar :period="data?.period ?? null" :generated-at="data?.generated_at ?? null" :refreshing="refreshing" :rejected="rejected" @refresh="reload" />
  <div class="adm-presets" role="tablist" :aria-label="t('admTrafficTabs')" @keydown="onKey">
    <button
      v-for="name in TABS"
      :id="`traffic-tab-${name}`"
      :key="name"
      ref="tabButtons"
      type="button"
      role="tab"
      class="adm-chip"
      :aria-selected="tab === name ? 'true' : 'false'"
      aria-controls="traffic-panel"
      :tabindex="tab === name ? 0 : -1"
      @click="select(name)"
    >
      {{ name === 'website' ? t('admTabWebsite') : t('admTabInvitations') }}
    </button>
  </div>
  <div id="traffic-panel" role="tabpanel" :aria-labelledby="`traffic-tab-${tab}`" style="display: flex; flex-direction: column; gap: 16px">
    <LoadState :state="state" :error="error" :blocks="3" @retry="reload">
      <template v-if="data && surface">
        <p class="adm-note">
          {{ data.tracking_since ? t('admTrackingSince', { date: formatInstantDate(data.tracking_since, locale, tz) }) : t('admTrackingNotStarted') }}
        </p>
        <MetricGrid :metrics="surface.metrics" :timezone="tz" :tracking-since="data.tracking_since" />
        <div class="adm-columns">
          <section class="adm-panel" aria-labelledby="traffic-series">
            <div class="adm-panel-title"><h2 id="traffic-series">{{ tab === 'website' ? t('admDailyWebsite') : t('admDailyInvitations') }}</h2></div>
            <SeriesChart :title="tab === 'website' ? t('admDailyWebsite') : t('admDailyInvitations')" :points="surface.series" />
          </section>
          <section class="adm-panel" aria-labelledby="traffic-sources">
            <div class="adm-panel-title"><h2 id="traffic-sources">{{ t('admSources') }}</h2><span class="adm-hint">{{ t('admSourcesHint') }}</span></div>
            <BreakdownList :rows="sources" :label="t('admSources')" />
          </section>
        </div>
      </template>
    </LoadState>
  </div>
</template>
