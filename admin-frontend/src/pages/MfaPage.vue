<script setup lang="ts">
/**
 * Two-factor check for this session (docs/admin/api-contract.md "Two-factor authentication").
 * GET /admin/mfa/status decides the screen:
 *  - not enrolled → setup: QR (as an image) + setup key, confirm a code, then the recovery
 *    codes once (must be acknowledged);
 *  - enrolled, not verified → verify with an authenticator code or a recovery code;
 *  - verified → continue to the redirect target.
 */
import { computed, nextTick, onMounted, ref, useId } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { adminApi, type MfaEnrollment } from '@/api/admin'
import { ApiError } from '@/api/http'
import { useAppLocale } from '@/composables/useAppLocale'
import RecoveryCodes from '@/features/admin/components/RecoveryCodes.vue'
import { copyText, codeErrorKey, groupSecret, normalizeRecoveryCode, normalizeTotp, qrImageSrc } from '@/features/admin/mfa'
import { afterAuthTarget } from '@/router/adminRoutes'
import { sessionStatusOf, useAdminStore } from '@/stores/admin'
import { useAuthStore } from '@/stores/auth'

type Screen = 'loading' | 'error' | 'setup' | 'codes' | 'verify'

const { t } = useAppLocale()
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const admin = useAdminStore()
const id = useId()

const target = computed(() => afterAuthTarget(route.query.redirect))
const screen = ref<Screen>('loading')
const heading = ref<HTMLElement | null>(null)

const enrollment = ref<MfaEnrollment | null>(null)
const recoveryCodes = ref<string[]>([])
const setupExpired = ref(false)

const mode = ref<'code' | 'recovery'>('code')
const code = ref('')
const recovery = ref('')
const busy = ref(false)
const fieldError = ref<string | null>(null)
const secretStatus = ref<{ tone: 'ok' | 'error'; text: string } | null>(null)

const email = computed(() => auth.user?.email ?? admin.me?.user.email ?? '')
const qrSrc = computed(() => (enrollment.value ? qrImageSrc(enrollment.value.qr_svg) : ''))
const groupedSecret = computed(() => (enrollment.value ? groupSecret(enrollment.value.secret) : ''))

async function show(next: Screen) {
  const changed = screen.value !== next && screen.value !== 'loading'
  screen.value = next
  fieldError.value = null
  // The heading changed: start keyboard and screen-reader users at the new step.
  if (changed) {
    await nextTick()
    heading.value?.focus()
  }
}

/** Leave for the matching screen when the session itself is not usable. Returns true if it did. */
function leaveOnSessionError(err: unknown): boolean {
  const status = sessionStatusOf(err)
  if (!status || status === 'mfa') return false
  admin.invalidate(status)
  if (status === 'reauth') void router.replace({ name: 'admin-reauth', query: { redirect: target.value } })
  else if (status === 'no_access') void router.replace({ name: 'admin-no-access' })
  else {
    auth.user = null
    admin.reset()
    void router.replace({ name: 'login', query: { redirect: target.value } })
  }
  return true
}

async function load() {
  screen.value = 'loading'
  try {
    const status = await adminApi.mfaStatus()
    if (status.verified) return finish()
    if (status.enrolled) return show('verify')
    await startEnroll()
  } catch (err) {
    if (leaveOnSessionError(err)) return
    screen.value = 'error'
  }
}

async function startEnroll() {
  setupExpired.value = false
  code.value = ''
  try {
    enrollment.value = await adminApi.mfaEnroll()
    await show('setup')
  } catch (err) {
    if (leaveOnSessionError(err)) return
    // 409: already enrolled meanwhile (another tab) → verify instead.
    if (err instanceof ApiError && err.status === 409) return show('verify')
    screen.value = 'error'
  }
}

async function confirmSetup() {
  fieldError.value = null
  const value = normalizeTotp(code.value)
  if (!value) {
    fieldError.value = t('admMfaCodeFormat')
    return
  }
  busy.value = true
  try {
    const result = await adminApi.mfaConfirm(value)
    recoveryCodes.value = result.recovery_codes
    enrollment.value = null
    await show('codes')
  } catch (err) {
    if (leaveOnSessionError(err)) return
    if (err instanceof ApiError && err.status === 409) setupExpired.value = true
    else fieldError.value = t(codeErrorKey(err))
  } finally {
    busy.value = false
  }
}

async function verify() {
  fieldError.value = null
  const body = mode.value === 'code' ? normalizeTotp(code.value) : normalizeRecoveryCode(recovery.value)
  if (!body) {
    fieldError.value = t(mode.value === 'code' ? 'admMfaCodeFormat' : 'admMfaRecoveryFormat')
    return
  }
  busy.value = true
  try {
    await adminApi.mfaVerify(mode.value === 'code' ? { code: body } : { recovery_code: body })
    await finish()
  } catch (err) {
    if (leaveOnSessionError(err)) return
    // 409 not_enrolled: the setup was reset (lost device) → enroll again.
    if (err instanceof ApiError && err.status === 409) return void startEnroll()
    fieldError.value = t(codeErrorKey(err, mode.value))
  } finally {
    busy.value = false
  }
}

function switchMode() {
  mode.value = mode.value === 'code' ? 'recovery' : 'code'
  fieldError.value = null
  void nextTick(() => document.getElementById(`${id}-input`)?.focus())
}

async function copySecret() {
  if (!enrollment.value) return
  const ok = await copyText(enrollment.value.secret.replace(/\s+/g, ''))
  secretStatus.value = ok ? { tone: 'ok', text: t('admMfaCopied') } : { tone: 'error', text: t('admMfaCopyFailed') }
}

async function finish() {
  // The admin identity is looked up again now that this session is verified.
  admin.reset()
  await router.replace(target.value)
}

const signingOut = ref(false)
async function signOut() {
  signingOut.value = true
  try {
    await auth.logout()
  } catch {
    // Already gone server-side; continue to the sign-in page.
  } finally {
    auth.user = null
    admin.reset()
    signingOut.value = false
    await router.push({ name: 'login' })
  }
}

onMounted(load)
</script>

<template>
  <div class="tv-admin">
    <main class="adm-issue" data-testid="mfa-page">
      <section class="adm-panel adm-panel--wide">
        <p class="adm-eyebrow">{{ t('admMfaEyebrow') }}</p>

        <div v-if="screen === 'loading'" role="status" class="adm-skeleton" data-testid="mfa-loading">
          <span class="sr-only">{{ t('admMfaLoading') }}</span>
          <div class="adm-skeleton-block" aria-hidden="true" />
        </div>

        <template v-else-if="screen === 'error'">
          <h1 ref="heading" class="adm-h1" tabindex="-1">{{ t('admTitleMfa').replace(/^Admin · /, '') }}</h1>
          <div class="adm-alert" role="alert" data-testid="mfa-error">
            <span>{{ t('admMfaLoadError') }}</span>
            <button type="button" class="adm-btn" data-action="retry" @click="load">{{ t('admRetry') }}</button>
          </div>
        </template>

        <!-- Setup: scan, confirm a code -->
        <template v-else-if="screen === 'setup' && enrollment">
          <h1 ref="heading" class="adm-h1" tabindex="-1">{{ t('admMfaSetupTitle') }}</h1>
          <p class="adm-intro">{{ t('admMfaSetupIntro') }}</p>
          <p><strong>{{ t('admMfaStepScan') }}</strong></p>
          <img class="adm-qr" :src="qrSrc" :alt="t('admMfaQrAlt')" width="200" height="200" data-testid="mfa-qr" />
          <p class="adm-small adm-muted">{{ t('admMfaManual') }}</p>
          <div class="adm-secret">
            <span class="adm-small adm-muted" :id="`${id}-secret-label`">{{ t('admMfaSecretLabel') }}</span>
            <code :aria-labelledby="`${id}-secret-label`" data-testid="mfa-secret">{{ groupedSecret }}</code>
            <button type="button" class="adm-btn adm-btn--small" data-action="copy-secret" @click="copySecret">{{ t('admMfaCopy') }}</button>
            <span role="status" aria-live="polite" class="adm-small" :class="secretStatus?.tone === 'error' ? 'adm-field-error' : 'adm-muted'">{{ secretStatus?.text ?? '' }}</span>
          </div>
          <p><strong>{{ t('admMfaStepConfirm') }}</strong></p>
          <div v-if="setupExpired" class="adm-alert" role="alert" data-testid="mfa-expired">
            <span>{{ t('admMfaSetupExpired') }}</span>
            <button type="button" class="adm-btn" data-action="restart" @click="startEnroll">{{ t('admMfaRestart') }}</button>
          </div>
          <form class="adm-filters" novalidate data-testid="mfa-setup-form" @submit.prevent="confirmSetup">
            <label class="adm-field">
              {{ t('admMfaCodeLabel') }}
              <input
                :id="`${id}-input`"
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
              {{ busy ? t('admMfaChecking') : t('admMfaConfirm') }}
            </button>
          </form>
          <p v-if="fieldError" :id="`${id}-err`" class="adm-field-error" role="alert" data-testid="mfa-field-error">{{ fieldError }}</p>
        </template>

        <!-- Recovery codes, shown once -->
        <template v-else-if="screen === 'codes'">
          <h1 ref="heading" class="adm-h1" tabindex="-1">{{ t('admMfaCodesTitle') }}</h1>
          <p class="adm-intro">{{ t('admMfaCodesIntro') }}</p>
          <RecoveryCodes :codes="recoveryCodes" :email="email" :continue-label="t('admMfaContinue')" @continue="finish" />
        </template>

        <!-- Verify this session -->
        <template v-else-if="screen === 'verify'">
          <h1 ref="heading" class="adm-h1" tabindex="-1">{{ t('admMfaVerifyTitle') }}</h1>
          <p class="adm-intro">{{ mode === 'code' ? t('admMfaVerifyIntro') : t('admMfaRecoveryHint') }}</p>
          <form class="adm-filters" novalidate data-testid="mfa-verify-form" @submit.prevent="verify">
            <label v-if="mode === 'code'" class="adm-field">
              {{ t('admMfaCodeLabel') }}
              <input
                :id="`${id}-input`"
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
            <label v-else class="adm-field">
              {{ t('admMfaRecoveryLabel') }}
              <input
                :id="`${id}-input`"
                v-model="recovery"
                class="adm-input"
                name="recovery_code"
                type="text"
                autocomplete="off"
                autocapitalize="off"
                spellcheck="false"
                required
                :aria-invalid="fieldError ? 'true' : undefined"
                :aria-describedby="fieldError ? `${id}-err` : undefined"
              />
            </label>
            <button type="submit" class="adm-btn adm-btn--primary" :disabled="busy" :aria-busy="busy ? 'true' : undefined">
              {{ busy ? t('admMfaChecking') : t('admMfaVerify') }}
            </button>
          </form>
          <p v-if="fieldError" :id="`${id}-err`" class="adm-field-error" role="alert" data-testid="mfa-field-error">{{ fieldError }}</p>
          <p>
            <button type="button" class="adm-linkbtn" data-action="toggle-recovery" @click="switchMode">
              {{ mode === 'code' ? t('admMfaUseRecovery') : t('admMfaUseCode') }}
            </button>
          </p>
          <p class="adm-small adm-muted">{{ t('admMfaLostDevice') }}</p>
        </template>

        <p class="adm-issue-foot">
          <span v-if="email" class="adm-small adm-muted">{{ t('admSignedInAs', { email }) }}</span>
          <button type="button" class="adm-btn adm-btn--small" :disabled="signingOut" :aria-busy="signingOut ? 'true' : undefined" @click="signOut">{{ t('admMfaSignOut') }}</button>
        </p>
      </section>
    </main>
  </div>
</template>
