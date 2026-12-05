<script setup lang="ts">
/**
 * Signed in, but not usable as an admin: either no admin role (403 admin_required) or the
 * session is too old for admin APIs (401 reauth_required → sign in again).
 */
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { useAppLocale } from '@/composables/useAppLocale'
import { organizerUrl } from '@/features/admin/links'
import { safeRedirect } from '@/router/redirect'
import { useAdminStore } from '@/stores/admin'
import { useAuthStore } from '@/stores/auth'

defineProps<{ reason: 'no_access' | 'reauth' }>()
const { t } = useAppLocale()
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const admin = useAdminStore()
const busy = ref(false)

/** Re-auth: end the old session, then sign in and come back to the admin page. */
async function signInAgain() {
  busy.value = true
  const redirect = safeRedirect(route.query.redirect, '/')
  try {
    await auth.logout()
  } catch {
    // The session may already be gone server-side; continue to the sign-in form.
  } finally {
    auth.user = null
    admin.reset()
    busy.value = false
    await router.push({ name: 'login', query: { redirect } })
  }
}
</script>

<template>
  <div class="tv-admin">
    <main class="adm-issue" :data-testid="reason === 'reauth' ? 'admin-reauth' : 'admin-no-access'">
      <section class="adm-panel">
        <p class="adm-eyebrow">{{ t('admBadge') }}</p>
        <template v-if="reason === 'reauth'">
          <h1 class="adm-h1">{{ t('admReauthTitle') }}</h1>
          <p class="adm-intro">{{ t('admReauthBody') }}</p>
          <p>
            <button type="button" class="adm-btn adm-btn--primary" :disabled="busy" :aria-busy="busy ? 'true' : undefined" @click="signInAgain">
              {{ t('admReauthAction') }}
            </button>
          </p>
        </template>
        <template v-else>
          <h1 class="adm-h1">{{ t('admNoAccessTitle') }}</h1>
          <p class="adm-intro">{{ t('admNoAccessBody') }}</p>
        </template>
        <p><a :href="organizerUrl">{{ t('admBackToOrganizer') }}</a></p>
      </section>
    </main>
  </div>
</template>
