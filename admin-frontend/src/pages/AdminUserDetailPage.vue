<script setup lang="ts">
/** Limited account detail. Opening it is audited server-side (`user.viewed`). */
import { adminApi } from '@/api/admin'
import { useAppLocale } from '@/composables/useAppLocale'
import AdminPageHeader from '@/features/admin/components/AdminPageHeader.vue'
import LoadState from '@/features/admin/components/LoadState.vue'
import StatusPill from '@/features/admin/components/StatusPill.vue'
import { categoryLabel, invitationStatusLabel, roleLabel, variantName } from '@/features/admin/copy'
import { formatInstant, formatInstantDate, formatNumber } from '@/features/admin/format'
import { useAdminResource } from '@/features/admin/useAdminResource'
import { useAdminStore } from '@/stores/admin'

const props = defineProps<{ id: string }>()
const { t, locale } = useAppLocale()
const admin = useAdminStore()
const { data, state, error, reload } = useAdminResource(() => adminApi.user(props.id), () => props.id)
</script>

<template>
  <AdminPageHeader :eyebrow="t('admAccount')" :title="data?.full_name || data?.email || t('admAccount')">
    <template #before><RouterLink :to="{ name: 'admin-users' }" class="adm-back">← {{ t('admBack') }}</RouterLink></template>
  </AdminPageHeader>
  <p class="adm-note" data-testid="audit-note">{{ t('admAuditNote') }}</p>
  <LoadState :state="state" :error="error" :blocks="1" @retry="reload">
    <template v-if="data">
      <section class="adm-panel" aria-labelledby="user-account">
        <div class="adm-panel-title"><h2 id="user-account">{{ t('admAccount') }}</h2></div>
        <dl class="adm-dl">
          <dt>{{ t('admColEmail') }}</dt><dd>{{ data.email }}</dd>
          <dt>{{ t('admColName') }}</dt><dd>{{ data.full_name || t('admDash') }}</dd>
          <dt>{{ t('admColStatus') }}</dt>
          <dd><StatusPill :tone="data.is_active ? 'ok' : 'planned'">{{ data.is_active ? t('admActive') : t('admInactive') }}</StatusPill></dd>
          <dt>{{ t('admColCreated') }}</dt><dd>{{ formatInstant(data.created_at, locale) }}</dd>
          <dt>{{ t('admColLastSeen') }}</dt><dd>{{ data.last_seen_at ? formatInstant(data.last_seen_at, locale) : t('admNever') }}</dd>
          <dt>{{ t('admActiveSessions') }}</dt><dd>{{ formatNumber(data.active_sessions, locale) }}</dd>
          <dt>{{ t('admColRoles') }}</dt><dd>{{ data.roles.length ? data.roles.map((r) => roleLabel(r, t)).join(', ') : t('admDash') }}</dd>
        </dl>
      </section>
      <section class="adm-panel" aria-labelledby="user-invitations">
        <div class="adm-panel-title"><h2 id="user-invitations">{{ t('admUserInvitations') }}</h2></div>
        <p v-if="!data.invitations.length" class="adm-muted">{{ t('admNoInvitations') }}</p>
        <div v-else class="adm-table-wrap">
          <table class="adm-table">
            <caption class="sr-only">{{ t('admUserInvitations') }}</caption>
            <thead>
              <tr>
                <th scope="col">{{ t('admColTitle') }}</th>
                <th scope="col">{{ t('admColType') }}</th>
                <th scope="col">{{ t('admColStatus') }}</th>
                <th scope="col">{{ t('admColCreated') }}</th>
                <th scope="col">{{ t('admColPublished') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="inv in data.invitations" :key="inv.id">
                <td>
                  <RouterLink v-if="admin.can('invitations:read')" :to="{ name: 'admin-invitation', params: { id: inv.id } }">{{ inv.title || t('admUntitled') }}</RouterLink>
                  <span v-else>{{ inv.title || t('admUntitled') }}</span>
                </td>
                <td>{{ categoryLabel(inv.category, locale) }} · {{ variantName(inv.variant, locale) }}</td>
                <td><StatusPill :tone="inv.status === 'published' ? 'ok' : 'planned'">{{ invitationStatusLabel(inv.status, t) }}</StatusPill></td>
                <td>{{ formatInstantDate(inv.created_at, locale) }}</td>
                <td>{{ inv.published_at ? formatInstantDate(inv.published_at, locale) : t('admDash') }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>
  </LoadState>
</template>
