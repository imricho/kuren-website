<script setup lang="ts">
/**
 * Admin sign-in (POST /api/v1/auth/login). The session cookie belongs to this origin only.
 * Failures show one generic message (no hint whether the email exists). After signing in,
 * the two-factor step (/mfa) decides whether to set up, verify or continue.
 */
import { ref, useId } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { ApiError } from '@/api/http'
import { useAppLocale, type AppMessageKey } from '@/composables/useAppLocale'
import { afterAuthTarget } from '@/router/adminRoutes'
import { useAdminStore } from '@/stores/admin'
import { useAuthStore } from '@/stores/auth'

const { t, locale, setLocale } = useAppLocale()
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const admin = useAdminStore()
const id = useId()

const email = ref('')
const password = ref('')
const busy = ref(false)
const error = ref<AppMessageKey | null>(null)

function errorKey(err: unknown): AppMessageKey {
  if (err instanceof ApiError) {
    if (err.isNetworkError) return 'admLoginNetwork'
    if (err.status === 429) return 'admLoginRateLimited'
  }
  return 'admLoginFailed'
}

async function submit() {
  error.value = null
  if (!email.value.trim() || !password.value) {
    error.value = 'admLoginRequired'
    return
  }
  busy.value = true
  try {
    await auth.login({ email: email.value.trim(), password: password.value })
    password.value = ''
    admin.reset()
    await router.replace({ name: 'mfa', query: { redirect: afterAuthTarget(route.query.redirect) } })
  } catch (err) {
    error.value = errorKey(err)
    password.value = ''
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="tv-admin">
    <main class="adm-issue" data-testid="login-page">
      <section class="adm-panel">
        <div class="adm-login-top">
          <p class="adm-eyebrow">{{ t('admBadge') }}</p>
          <div class="adm-lang adm-lang--light" role="group" :aria-label="t('language')">
            <button type="button" :aria-pressed="locale === 'en' ? 'true' : 'false'" :aria-label="`EN · ${t('english')}`" @click="setLocale('en')">EN</button>
            <button type="button" :aria-pressed="locale === 'id' ? 'true' : 'false'" :aria-label="`ID · ${t('bahasa')}`" @click="setLocale('id')">ID</button>
          </div>
        </div>
        <h1 class="adm-h1">{{ t('admLoginTitle') }}</h1>
        <p class="adm-intro">{{ t('admLoginIntro') }}</p>
        <form class="adm-stack" novalidate data-testid="login-form" @submit.prevent="submit">
          <label class="adm-field">
            {{ t('admLoginEmail') }}
            <input
              v-model="email"
              class="adm-input"
              type="email"
              name="email"
              autocomplete="username"
              required
              :aria-invalid="error ? 'true' : undefined"
              :aria-describedby="error ? `${id}-err` : undefined"
            />
          </label>
          <label class="adm-field">
            {{ t('admLoginPassword') }}
            <input
              v-model="password"
              class="adm-input"
              type="password"
              name="password"
              autocomplete="current-password"
              required
              :aria-invalid="error ? 'true' : undefined"
              :aria-describedby="error ? `${id}-err` : undefined"
            />
          </label>
          <p v-if="error" :id="`${id}-err`" class="adm-field-error" role="alert" data-testid="login-error">{{ t(error) }}</p>
          <button type="submit" class="adm-btn adm-btn--primary" :disabled="busy" :aria-busy="busy ? 'true' : undefined">
            {{ busy ? t('admLoginSubmitting') : t('admLoginSubmit') }}
          </button>
        </form>
      </section>
    </main>
  </div>
</template>
