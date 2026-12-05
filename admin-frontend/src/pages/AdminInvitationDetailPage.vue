<script setup lang="ts">
/**
 * Limited invitation detail: aggregates only, never guest names, contacts, messages or
 * answers (the API does not return them). Opening it is audited (`invitation.viewed`).
 */
import { adminApi } from '@/api/admin'
import { useAppLocale } from '@/composables/useAppLocale'
import AdminPageHeader from '@/features/admin/components/AdminPageHeader.vue'
import LoadState from '@/features/admin/components/LoadState.vue'
import StatusPill from '@/features/admin/components/StatusPill.vue'
import { categoryLabel, invitationStatusLabel, templateName, variantName } from '@/features/admin/copy'
import { formatBytes, formatDay, formatInstant, formatNumber, humanizeKey } from '@/features/admin/format'
import { useAdminResource } from '@/features/admin/useAdminResource'
import { useAdminStore } from '@/stores/admin'

const props = defineProps<{ id: string }>()
const { t, locale } = useAppLocale()
const admin = useAdminStore()
const { data, state, error, reload } = useAdminResource(() => adminApi.invitation(props.id), () => props.id)
const n = (v: number) => formatNumber(v, locale.value)
const when = (iso: string | null) => (iso ? formatInstant(iso, locale.value, data.value?.timezone) : t('admDash'))
</script>

<template>
  <AdminPageHeader :eyebrow="t('admInvitation')" :title="data ? data.title || t('admUntitled') : t('admInvitation')">
    <template #before><RouterLink :to="{ name: 'admin-invitations' }" class="adm-back">← {{ t('admBack') }}</RouterLink></template>
  </AdminPageHeader>
  <p class="adm-note" data-testid="audit-note">{{ t('admAuditNote') }}</p>
  <LoadState :state="state" :error="error" :blocks="1" @retry="reload">
    <template v-if="data">
      <div class="adm-columns">
        <section class="adm-panel" aria-labelledby="inv-main">
          <div class="adm-panel-title">
            <h2 id="inv-main">{{ t('admInvitation') }}</h2>
            <StatusPill :tone="data.status === 'published' ? 'ok' : 'planned'">{{ invitationStatusLabel(data.status, t) }}</StatusPill>
          </div>
          <dl class="adm-dl">
            <dt>{{ t('admColType') }}</dt><dd>{{ categoryLabel(data.category, locale) }} · {{ variantName(data.variant, locale) }}</dd>
            <dt>{{ t('admColOwner') }}</dt>
            <dd>
              <RouterLink v-if="admin.can('users:read')" :to="{ name: 'admin-user', params: { id: data.owner.id } }">{{ data.owner.full_name || data.owner.email }}</RouterLink>
              <span v-else>{{ data.owner.full_name || data.owner.email }}</span>
              <div class="adm-small adm-muted">{{ data.owner.email }}</div>
            </dd>
            <dt>{{ t('admSlug') }}</dt><dd>{{ data.slug ? `/i/${data.slug}` : t('admDash') }}</dd>
            <dt>{{ t('admTemplate') }}</dt><dd>{{ data.theme_id ? templateName(data.theme_id) : t('admDash') }}</dd>
            <dt>{{ t('admLocale') }}</dt><dd>{{ data.locale }}</dd>
            <dt>{{ t('admTimezoneLabel') }}</dt><dd>{{ data.timezone }}</dd>
            <dt>{{ t('admColCreated') }}</dt><dd>{{ when(data.created_at) }}</dd>
            <dt>{{ t('admColUpdated') }}</dt><dd>{{ when(data.updated_at) }}</dd>
            <dt>{{ t('admColPublished') }}</dt><dd>{{ when(data.published_at) }}</dd>
            <dt>{{ t('admRevision') }}</dt><dd>{{ n(data.revision) }}</dd>
            <dt>{{ t('admPublishedRevision') }}</dt><dd>{{ data.published_revision !== null ? n(data.published_revision) : t('admDash') }}</dd>
            <dt>{{ t('admUnpublishedChanges') }}</dt><dd>{{ data.has_unpublished_changes ? t('admYes') : t('admNo') }}</dd>
          </dl>
        </section>
        <div style="display: flex; flex-direction: column; gap: 12px">
          <section class="adm-panel" aria-labelledby="inv-rsvp">
            <div class="adm-panel-title"><h2 id="inv-rsvp">{{ t('admRsvpAggregates') }}</h2></div>
            <dl class="adm-dl">
              <dt>{{ t('admMetricRsvpResponses') }}</dt><dd>{{ n(data.rsvp.responses) }}</dd>
              <dt>{{ t('admAttending') }}</dt><dd>{{ n(data.rsvp.attending) }}</dd>
              <dt>{{ t('admDeclined') }}</dt><dd>{{ n(data.rsvp.declined) }}</dd>
              <dt>{{ t('admMetricExpectedPeople') }}</dt><dd>{{ n(data.rsvp.expected_people) }}</dd>
              <dt>{{ t('admMetricCheckedInPeople') }}</dt><dd data-testid="checked-in">{{ data.rsvp.checked_in_people === null ? t('admDash') : n(data.rsvp.checked_in_people) }}</dd>
            </dl>
            <p class="adm-hint" style="margin-top: 10px">{{ t('admDefInvitationRsvp') }}</p>
            <p class="adm-hint" style="margin-top: 6px">{{ t('admNoGuestData') }}</p>
          </section>
          <section class="adm-panel" aria-labelledby="inv-assets">
            <div class="adm-panel-title"><h2 id="inv-assets">{{ t('admAssets') }}</h2></div>
            <p>{{ t('admAssetsValue', { count: n(data.assets.count), size: formatBytes(data.assets.bytes, locale) }) }}</p>
          </section>
        </div>
      </div>
      <section class="adm-panel" aria-labelledby="inv-sessions">
        <div class="adm-panel-title"><h2 id="inv-sessions">{{ t('admSessions') }}</h2></div>
        <p v-if="!data.sessions.length" class="adm-muted">{{ t('admNone') }}</p>
        <ul v-else class="adm-rows">
          <li v-for="(s, i) in data.sessions" :key="i">
            <span><strong>{{ s.title || humanizeKey(s.type) }}</strong> <span class="adm-muted adm-small">{{ humanizeKey(s.type) }}</span></span>
            <span>{{ s.date ? formatDay(s.date, locale) : t('admSessionNoDate') }}<template v-if="s.start_time"> · {{ s.start_time.slice(0, 5) }}<template v-if="s.end_time">–{{ s.end_time.slice(0, 5) }}</template></template></span>
          </li>
        </ul>
      </section>
    </template>
  </LoadState>
</template>
