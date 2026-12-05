<script setup lang="ts">
/**
 * The signed-in admin's own two-factor settings: recovery codes left (warns at ≤ 3) and
 * "Create new recovery codes" (needs a current authenticator code; the new codes are shown once).
 */
import { computed, nextTick, ref, useId } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { adminApi } from '@/api/admin'
import { useAppLocale } from '@/composables/useAppLocale'
import AdminPageHeader from '@/features/admin/components/AdminPageHeader.vue'
import LoadState from '@/features/admin/components/LoadState.vue'
import RecoveryCodes from '@/features/admin/components/RecoveryCodes.vue'
import StatusPill from '@/features/admin/components/StatusPill.vue'
import { codeErrorKey, normalizeTotp } from '@/features/admin/mfa'
import { handleAdminSessionError, useAdminResource } from '@/features/admin/useAdminResource'
import { useAdminStore } from '@/stores/admin'

const LOW_RECOVERY_CODES = 3

const { t } = useAppLocale()
const admin = useAdminStore()
const route = useRoute()
const router = useRouter()
const id = useId()

const status = useAdminResource(() => adminApi.mfaStatus())
const email = computed(() => admin.me?.user.email ?? '')
const remaining = computed(() => status.data.value?.recovery_codes_remaining ?? 0)
const low = computed(() => remaining.value <= LOW_RECOVERY_CODES)

const formOpen = ref(false)
const code = ref('')
const busy = ref(false)
const fieldError = ref<string | null>(null)
const newCodes = ref<string[] | null>(null)
const codesHeading = ref<HTMLElement | null>(null)

function openForm() {
  formOpen.value = true
  fieldError.value = null
  code.value = ''
  void nextTick(() => document.getElementById(`${id}-code`)?.focus())
}

async function regenerate() {
  fieldError.value = null
  const value = normalizeTotp(code.value)
  if (!value) {
    fieldError.value = t('admMfaCodeFormat')
    return
  }
  busy.value = true
  try {
    const result = await adminApi.mfaRecoveryCodes(value)
    newCodes.value = result.recovery_codes
    formOpen.value = false
    code.value = ''
    await nextTick()
    codesHeading.value?.focus()
  } catch (err) {
    if (handleAdminSessionError(err, router, route)) return
    fieldError.value = t(codeErrorKey(err))
  } finally {
    busy.value = false
  }
}

function done() {
  newCodes.value = null
  void status.reload()
}
</script>

<template>
  <AdminPageHeader :eyebrow="t('admSecurity')" :title="t('admSecurityTitle')" :intro="t('admSecurityIntro')" />

  <section v-if="newCodes" class="adm-panel" aria-labelledby="new-codes-title" data-testid="new-codes">
    <div class="adm-panel-title"><h2 id="new-codes-title" ref="codesHeading" tabindex="-1">{{ t('admSecurityNewCodes') }}</h2></div>
    <p class="adm-intro" style="margin-bottom: 12px">{{ t('admSecurityNewCodesIntro') }}</p>
    <RecoveryCodes :codes="newCodes" :email="email" :continue-label="t('admSecurityDone')" @continue="done" />
  </section>

  <section v-else class="adm-panel" aria-labelledby="mfa-status-title">
    <div class="adm-panel-title">
      <h2 id="mfa-status-title">{{ t('admSecurityTitle') }}</h2>
      <StatusPill v-if="status.data.value?.enrolled" tone="ok">{{ t('admSecurityOn', { email }) }}</StatusPill>
    </div>
    <LoadState :state="status.state.value" :error="status.error.value" :blocks="1" @retry="status.reload">
      <template v-if="status.data.value">
        <p data-testid="codes-remaining">{{ t('admSecurityRemaining', { count: remaining }) }}</p>
        <p v-if="low" class="adm-alert" role="status" data-testid="codes-low" style="margin-top: 8px">{{ t('admSecurityLow', { count: remaining }) }}</p>
        <p v-if="!formOpen" style="margin-top: 12px">
          <button type="button" class="adm-btn" data-action="open-regenerate" @click="openForm">{{ t('admSecurityRegenerate') }}</button>
        </p>
        <template v-else>
          <p class="adm-hint" style="margin: 12px 0 8px">{{ t('admSecurityRegenerateHint') }}</p>
          <form class="adm-filters" novalidate data-testid="regenerate-form" @submit.prevent="regenerate">
            <label class="adm-field">
              {{ t('admMfaCodeLabel') }}
              <input
                :id="`${id}-code`"
                v-model="code"
                class="adm-input adm-input--code"
                name="code"
                type="text"
                inputmode="numeric"
                autocomplete="one-time-code"
                maxlength="7"
                required
                :aria-invalid="fieldError ? 'true' : undefined"
                :aria-describedby="fieldError ? `${id}-err` : undefined"
              />
            </label>
            <button type="submit" class="adm-btn adm-btn--primary" :disabled="busy" :aria-busy="busy ? 'true' : undefined">
              {{ busy ? t('admSecurityRegenerating') : t('admSecurityRegenerate') }}
            </button>
            <button type="button" class="adm-btn" @click="formOpen = false">{{ t('admCancel') }}</button>
          </form>
          <p v-if="fieldError" :id="`${id}-err`" class="adm-field-error" role="alert" style="margin-top: 8px">{{ fieldError }}</p>
        </template>
      </template>
    </LoadState>
  </section>
</template>
