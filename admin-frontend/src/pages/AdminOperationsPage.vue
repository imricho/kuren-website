<script setup lang="ts">
/**
 * Database / storage / API request health. Only measured values are shown: anything without a
 * monitor says "Not monitored". Server errors (5xx) and client errors (4xx) are separate;
 * p95 is a histogram bucket bound, so it reads "≤ N ms".
 */
import { computed } from 'vue'

import { adminApi, type CheckStatus } from '@/api/admin'
import { useAppLocale, type AppMessageKey } from '@/composables/useAppLocale'
import AdminPageHeader from '@/features/admin/components/AdminPageHeader.vue'
import LoadState from '@/features/admin/components/LoadState.vue'
import StatusPill from '@/features/admin/components/StatusPill.vue'
import { opsGroupLabel } from '@/features/admin/copy'
import { DEFAULT_ADMIN_TZ, formatBytes, formatInstant, formatNumber, humanizeKey } from '@/features/admin/format'
import { useAdminResource } from '@/features/admin/useAdminResource'

const { t, locale } = useAppLocale()
const { data, state, error, refreshing, reload } = useAdminResource(() => adminApi.operations())

const bytes = (v: number | null) => (v === null ? t('admNotReported') : formatBytes(v, locale.value))
const n = (v: number) => formatNumber(v, locale.value)
const when = (iso: string | null) => formatInstant(iso, locale.value, DEFAULT_ADMIN_TZ)

const CHECK: Record<CheckStatus, { tone: 'ok' | 'issue' | 'warning' | 'planned'; label: AppMessageKey }> = {
  ok: { tone: 'ok', label: 'admStatusOk' },
  failed: { tone: 'issue', label: 'admStatusFailed' },
  stale: { tone: 'warning', label: 'admStatusStale' },
  not_monitored: { tone: 'planned', label: 'admStatusNotMonitored' },
}
const checks = computed(() => {
  const d = data.value
  if (!d) return []
  return [
    { key: 'backup', title: t('admBackup'), check: d.backup, stale: t('admStaleBackupNote') },
    { key: 'restore_test', title: t('admRestoreTest'), check: d.restore_test, stale: t('admStaleRestoreNote') },
  ]
})
const windowLabel = (hours: number) => (hours % 24 === 0 && hours >= 48 ? t('admWindowDays', { days: hours / 24 }) : t('admWindowHours', { hours }))
const p95 = (g: { p95_ms_upper_bound: number | null; p95_over_max: boolean }) =>
  g.p95_ms_upper_bound === null ? t('admP95None') : g.p95_over_max ? t('admP95Over', { ms: n(g.p95_ms_upper_bound) }) : t('admP95Bound', { ms: n(g.p95_ms_upper_bound) })
/** Only http(s) links from the server are rendered. */
const safeLinks = computed(() => (data.value?.links ?? []).filter((l) => /^https?:\/\//i.test(l.url)))
</script>

<template>
  <AdminPageHeader :eyebrow="t('admGroupManagement')" :title="t('admNavOperations')" :intro="t('admOpsIntro')">
    <div class="adm-period-meta">
      <span v-if="data">{{ t('admUpdated', { time: when(data.generated_at) }) }}</span>
      <span>{{ t('admTimezone', { tz: DEFAULT_ADMIN_TZ }) }}</span>
      <span class="sr-only" role="status">{{ refreshing ? t('admRefreshing') : '' }}</span>
      <button type="button" class="adm-btn adm-btn--small" data-action="refresh" @click="reload">{{ refreshing ? t('admRefreshing') : t('admRefresh') }}</button>
    </div>
  </AdminPageHeader>
  <LoadState :state="state" :error="error" :blocks="3" @retry="reload">
    <template v-if="data">
      <div class="adm-columns">
        <section class="adm-panel" aria-labelledby="ops-db">
          <div class="adm-panel-title">
            <h2 id="ops-db">{{ t('admDatabase') }}</h2>
            <StatusPill :tone="data.database.status === 'ok' ? 'ok' : 'issue'">{{ data.database.status === 'ok' ? t('admStatusOk') : t('admDatabaseUnavailable') }}</StatusPill>
          </div>
          <dl class="adm-dl">
            <dt>{{ t('admDbSize') }}</dt><dd>{{ bytes(data.database.size_bytes) }}</dd>
            <dt>{{ t('admCapacity') }}</dt><dd>{{ bytes(data.database.capacity_bytes) }}</dd>
          </dl>
        </section>
        <section class="adm-panel" aria-labelledby="ops-media">
          <div class="adm-panel-title"><h2 id="ops-media">{{ t('admMedia') }}</h2></div>
          <dl class="adm-dl">
            <dt>{{ t('admAssetBytes') }}</dt><dd>{{ bytes(data.media.asset_bytes) }}</dd>
            <dt>{{ t('admVolumeUsed') }}</dt><dd>{{ bytes(data.media.volume_used_bytes) }}</dd>
            <dt>{{ t('admVolumeTotal') }}</dt><dd>{{ bytes(data.media.volume_total_bytes) }}</dd>
          </dl>
        </section>
      </div>

      <section class="adm-panel" aria-labelledby="ops-req" data-testid="ops-requests">
        <div class="adm-panel-title">
          <h2 id="ops-req">{{ t('admRequests') }}</h2>
          <span class="adm-hint">
            {{ data.request_metrics_since ? t('admRequestsSince', { date: when(data.request_metrics_since) }) : t('admRequestsNotStarted') }}
          </span>
        </div>
        <p v-if="!data.groups.length" class="adm-muted">{{ t('admNoData') }}</p>
        <div v-else class="adm-table-wrap">
          <table class="adm-table">
            <caption class="sr-only">{{ t('admRequests') }}</caption>
            <thead>
              <tr>
                <th scope="col">{{ t('admColGroup') }}</th>
                <th scope="col">{{ t('admColWindow') }}</th>
                <th scope="col" class="num">{{ t('admColRequests') }}</th>
                <th scope="col" class="num">{{ t('admColServerErrors') }}</th>
                <th scope="col" class="num">{{ t('admColClientErrors') }}</th>
                <th scope="col" class="num">{{ t('admColP95') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="g in data.groups" :key="`${g.key}-${g.window_hours}`" :data-group="g.key">
                <th scope="row" style="font-weight: 600; color: inherit; font-size: 13px">{{ opsGroupLabel(g.key, t) }}</th>
                <td>{{ windowLabel(g.window_hours) }}</td>
                <td class="num">{{ n(g.requests) }}</td>
                <td class="num">
                  <StatusPill v-if="g.server_errors > 0" tone="issue">{{ n(g.server_errors) }}</StatusPill>
                  <span v-else>{{ n(0) }}</span>
                </td>
                <td class="num">{{ n(g.client_errors) }}</td>
                <td class="num" data-testid="p95">{{ p95(g) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="adm-hint" style="margin-top: 10px">{{ t('admClientErrorsNote') }}</p>
        <p class="adm-hint">{{ t('admP95Note') }} {{ t('admRequestsWindowNote') }}</p>
      </section>

      <div class="adm-columns">
        <section class="adm-panel" aria-labelledby="ops-avail">
          <div class="adm-panel-title">
            <h2 id="ops-avail">{{ t('admAvailability') }}</h2>
            <StatusPill :tone="data.availability.status === 'not_monitored' ? 'planned' : 'ok'">
              {{ data.availability.status === 'not_monitored' ? t('admStatusNotMonitored') : humanizeKey(data.availability.status) }}
            </StatusPill>
          </div>
          <p v-if="data.availability.status === 'not_monitored'" class="adm-hint">{{ t('admAvailabilityNote') }}</p>
        </section>
        <section v-for="c in checks" :key="c.key" class="adm-panel" :aria-labelledby="`ops-${c.key}`" :data-check="c.key">
          <div class="adm-panel-title">
            <h2 :id="`ops-${c.key}`">{{ c.title }}</h2>
            <StatusPill :tone="CHECK[c.check.status]?.tone ?? 'planned'">{{ CHECK[c.check.status] ? t(CHECK[c.check.status].label) : humanizeKey(c.check.status) }}</StatusPill>
          </div>
          <p v-if="c.check.status === 'stale'" class="adm-hint">{{ c.stale }}</p>
          <p v-if="c.check.last_success_at" class="adm-hint">{{ t('admLastSuccess', { time: when(c.check.last_success_at) }) }}</p>
          <p v-if="c.check.last_failure_at" class="adm-hint">{{ t('admLastFailure', { time: when(c.check.last_failure_at) }) }}</p>
        </section>
      </div>

      <section class="adm-panel" aria-labelledby="ops-links">
        <div class="adm-panel-title"><h2 id="ops-links">{{ t('admOpsLinks') }}</h2></div>
        <p v-if="!safeLinks.length" class="adm-muted">{{ t('admOpsLinksNone') }}</p>
        <ul v-else class="adm-rows">
          <li v-for="link in safeLinks" :key="link.key">
            <a :href="link.url" target="_blank" rel="noopener noreferrer">{{ humanizeKey(link.key) }} <span class="sr-only">{{ t('admOpensNewTab') }}</span></a>
          </li>
        </ul>
      </section>
    </template>
  </LoadState>
</template>
