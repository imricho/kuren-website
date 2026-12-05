<script setup lang="ts">
/**
 * Admins and their roles, grant/revoke (access:manage) and the admin audit log (access:read).
 * Grants and revokes are audited server-side.
 */
import { computed, ref, useId } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { ADMIN_ROLES, adminApi, type AdminEntry, type AdminRole } from '@/api/admin'
import { ApiError } from '@/api/http'
import ConfirmDialog from '@/components/ui/ConfirmDialog.vue'
import { useAppLocale } from '@/composables/useAppLocale'
import AdminPageHeader from '@/features/admin/components/AdminPageHeader.vue'
import LoadState from '@/features/admin/components/LoadState.vue'
import PaginationBar from '@/features/admin/components/PaginationBar.vue'
import { roleLabel } from '@/features/admin/copy'
import { formatInstant, humanizeKey } from '@/features/admin/format'
import { handleAdminSessionError, isPermissionDenied, useAdminResource } from '@/features/admin/useAdminResource'
import { useAdminStore } from '@/stores/admin'

const { t, locale } = useAppLocale()
const admin = useAdminStore()
const route = useRoute()
const router = useRouter()
const id = useId()

const canManage = computed(() => admin.can('access:manage'))
const canRead = computed(() => admin.can('access:read'))

const admins = useAdminResource(() => adminApi.admins())
const auditPage = ref(1)
const AUDIT_PAGE_SIZE = 25
const audit = useAdminResource(
  () => (canRead.value ? adminApi.audit({ page: auditPage.value, page_size: AUDIT_PAGE_SIZE }) : Promise.resolve(null)),
  () => auditPage.value,
)

const when = (iso: string | null) => formatInstant(iso, locale.value)
const feedback = ref<{ tone: 'ok' | 'error'; text: string } | null>(null)

// --- Grant ------------------------------------------------------------------------------
const email = ref('')
const role = ref<AdminRole>('support')
const granting = ref(false)
const grantError = ref<string | null>(null)
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

async function grant() {
  feedback.value = null
  grantError.value = null
  const value = email.value.trim()
  if (!EMAIL_RE.test(value)) {
    grantError.value = t('admGrantInvalid')
    return
  }
  granting.value = true
  try {
    await adminApi.grant({ email: value, role: role.value })
    feedback.value = { tone: 'ok', text: t('admGranted', { role: roleLabel(role.value, t), email: value }) }
    email.value = ''
    void admins.reload()
    void audit.reload()
  } catch (err) {
    if (handleAdminSessionError(err, router, route)) return
    if (err instanceof ApiError && err.status === 404) grantError.value = t('admGrantNotFound')
    else if (err instanceof ApiError && err.status === 409) grantError.value = t('admGrantConflict')
    else if (err instanceof ApiError && err.status === 422) grantError.value = t('admGrantInvalid')
    else if (isPermissionDenied(err)) grantError.value = t('admDeniedTitle')
    else grantError.value = t('admGrantFailed')
  } finally {
    granting.value = false
  }
}

// --- Revoke -----------------------------------------------------------------------------
const pending = ref<{ entry: AdminEntry; role: AdminRole } | null>(null)
const revoking = ref(false)

async function confirmRevoke() {
  const target = pending.value
  if (!target || revoking.value) return
  revoking.value = true
  feedback.value = null
  const vars = { role: roleLabel(target.role, t), email: target.entry.email }
  try {
    await adminApi.revoke(target.entry.user_id, target.role)
    feedback.value = { tone: 'ok', text: t('admRevoked', vars) }
    pending.value = null
    // Revoking your own role changes what you may see.
    if (target.entry.user_id === admin.me?.user.id) {
      await admin.load()
      if (admin.status !== 'ready') {
        void router.replace({ name: 'admin-no-access' })
        return
      }
    }
    void admins.reload()
    void audit.reload()
  } catch (err) {
    pending.value = null
    if (handleAdminSessionError(err, router, route)) return
    const lastSuper = err instanceof ApiError && err.status === 409 && err.code === 'last_super_admin'
    feedback.value = { tone: 'error', text: lastSuper ? t('admRevokeLastSuper') : isPermissionDenied(err) ? t('admDeniedTitle') : t('admRevokeFailed') }
  } finally {
    revoking.value = false
  }
}

function describeDetails(details: unknown): string {
  if (details === null || details === undefined) return ''
  if (typeof details !== 'object') return String(details)
  return Object.entries(details as Record<string, unknown>)
    .map(([k, v]) => `${humanizeKey(k)}: ${typeof v === 'object' && v !== null ? JSON.stringify(v) : String(v)}`)
    .join(' · ')
}
</script>

<template>
  <AdminPageHeader :eyebrow="t('admGroupManagement')" :title="t('admNavAccess')" :intro="t('admAccessIntro')" />
  <p v-if="!canManage" class="adm-note">{{ t('admReadOnlyAccess') }}</p>
  <div role="status" aria-live="polite">
    <p v-if="feedback" :class="feedback.tone === 'ok' ? 'adm-success' : 'adm-alert'" data-testid="access-feedback">{{ feedback.text }}</p>
  </div>

  <section v-if="canManage" class="adm-panel" aria-labelledby="grant-title">
    <div class="adm-panel-title"><h2 id="grant-title">{{ t('admGrantTitle') }}</h2><span class="adm-hint">{{ t('admGrantHint') }}</span></div>
    <form class="adm-filters" novalidate data-testid="grant-form" @submit.prevent="grant">
      <label class="adm-field adm-field--grow">
        {{ t('admGrantEmail') }}
        <input
          v-model="email"
          class="adm-input"
          type="email"
          name="email"
          autocomplete="off"
          required
          :aria-invalid="grantError ? 'true' : undefined"
          :aria-describedby="grantError ? `${id}-grant-err` : undefined"
        />
      </label>
      <label class="adm-field">
        {{ t('admGrantRole') }}
        <select v-model="role" class="adm-select" name="role">
          <option v-for="r in ADMIN_ROLES" :key="r" :value="r">{{ roleLabel(r, t) }}</option>
        </select>
      </label>
      <button type="submit" class="adm-btn adm-btn--primary" :disabled="granting" :aria-busy="granting ? 'true' : undefined">
        {{ granting ? t('admGranting') : t('admGrantSubmit') }}
      </button>
    </form>
    <p v-if="grantError" :id="`${id}-grant-err`" class="adm-field-error" role="alert" style="margin-top: 8px">{{ grantError }}</p>
  </section>

  <section class="adm-panel" aria-labelledby="admins-title">
    <div class="adm-panel-title"><h2 id="admins-title">{{ t('admAdmins') }}</h2></div>
    <LoadState :state="admins.state.value" :error="admins.error.value" :blocks="1" @retry="admins.reload">
      <template v-if="admins.data.value">
        <p v-if="!admins.data.value.items.length" class="adm-muted">{{ t('admNoAdmins') }}</p>
        <div v-else class="adm-table-wrap">
          <table class="adm-table" data-testid="admins-table">
            <caption class="sr-only">{{ t('admAdmins') }}</caption>
            <thead>
              <tr><th scope="col">{{ t('admColName') }}</th><th scope="col">{{ t('admColRoles') }}</th></tr>
            </thead>
            <tbody>
              <tr v-for="entry in admins.data.value.items" :key="entry.user_id" :data-user="entry.user_id">
                <td>
                  <strong>{{ entry.full_name || entry.email }}</strong>
                  <div class="adm-small adm-muted">{{ entry.email }}</div>
                </td>
                <td>
                  <ul class="adm-rows">
                    <li v-for="r in entry.roles" :key="r.role" :data-role="r.role">
                      <span>
                        <strong>{{ roleLabel(r.role, t) }}</strong>
                        <span class="adm-small adm-muted" style="display: block">
                          {{ r.granted_by_email ? t('admGrantedBy', { time: when(r.granted_at), email: r.granted_by_email }) : t('admGrantedAt', { time: when(r.granted_at) }) }}
                        </span>
                      </span>
                      <button
                        v-if="canManage"
                        type="button"
                        class="adm-btn adm-btn--small adm-btn--danger"
                        data-action="revoke"
                        :aria-label="t('admRevokeLabel', { role: roleLabel(r.role, t), email: entry.email })"
                        @click="pending = { entry, role: r.role }"
                      >
                        {{ t('admRevoke') }}
                      </button>
                    </li>
                  </ul>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>
    </LoadState>
  </section>

  <section v-if="canRead" class="adm-panel" aria-labelledby="audit-title">
    <div class="adm-panel-title"><h2 id="audit-title">{{ t('admAuditLog') }}</h2></div>
    <LoadState :state="audit.state.value" :error="audit.error.value" :blocks="1" @retry="audit.reload">
      <template v-if="audit.data.value">
        <p v-if="!audit.data.value.items.length" class="adm-muted">{{ t('admAuditEmpty') }}</p>
        <template v-else>
          <div class="adm-table-wrap">
            <table class="adm-table" data-testid="audit-table">
              <caption class="sr-only">{{ t('admAuditLog') }}</caption>
              <thead>
                <tr>
                  <th scope="col">{{ t('admColWhen') }}</th>
                  <th scope="col">{{ t('admColActor') }}</th>
                  <th scope="col">{{ t('admColAction') }}</th>
                  <th scope="col">{{ t('admColTarget') }}</th>
                  <th scope="col">{{ t('admColDetails') }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in audit.data.value.items" :key="row.id">
                  <td style="white-space: nowrap">{{ when(row.occurred_at) }}</td>
                  <td>{{ row.actor_email ?? row.actor_label }}</td>
                  <td><code>{{ row.action }}</code></td>
                  <td>{{ humanizeKey(row.target_type) }} <span class="adm-small adm-muted">{{ row.target_id }}</span></td>
                  <td class="adm-small">{{ describeDetails(row.details) || t('admDash') }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <PaginationBar :page="audit.data.value.page" :page-size="audit.data.value.page_size" :total="audit.data.value.total" @change="(p) => (auditPage = p)" />
        </template>
      </template>
    </LoadState>
  </section>

  <ConfirmDialog
    :open="pending !== null"
    :title="t('admRevokeTitle')"
    :message="pending ? t('admRevokeBody', { email: pending.entry.email, role: roleLabel(pending.role, t) }) : undefined"
    :confirm-label="t('admRevokeConfirm')"
    :cancel-label="t('admCancel')"
    tone="danger"
    @confirm="confirmRevoke"
    @cancel="pending = null"
  />
</template>
