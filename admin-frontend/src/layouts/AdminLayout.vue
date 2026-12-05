<script setup lang="ts">
/**
 * Platform admin workspace chrome: dark plum top bar + grouped sidebar (Insights /
 * Management). Nav items the caller lacks permission for are hidden; a page whose
 * permission is missing shows "your role does not include this". The server enforces
 * every permission — this only reflects GET /admin/me.
 */
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { BRAND_NAME } from '@/brand'
import { useAppLocale } from '@/composables/useAppLocale'
import PermissionDenied from '@/features/admin/components/PermissionDenied.vue'
import { roleLabel } from '@/features/admin/copy'
import { hasAny, visibleNav, type AdminNavItem } from '@/features/admin/nav'
import { organizerUrl } from '@/features/admin/links'
import { useAdminStore } from '@/stores/admin'
import { useAuthStore } from '@/stores/auth'

const admin = useAdminStore()
const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const { t, locale, setLocale } = useAppLocale()

const nav = computed(() => visibleNav(admin.permissions))
const groups = computed(() =>
  (['insights', 'management'] as const)
    .map((group) => ({ group, items: nav.value.filter((item) => item.group === group) }))
    .filter((g) => g.items.length),
)

/** "Users & invitations" opens whichever list the caller may see. */
function linkFor(item: AdminNavItem) {
  if (item.name === 'admin-users' && !admin.can('users:read')) return { name: 'admin-invitations' }
  return { name: item.name }
}
const isActive = (item: AdminNavItem) => route.name === item.name || (item.alsoActive ?? []).includes(String(route.name))

/** The current page's permission (child route meta). */
const allowed = computed(() => hasAny(admin.permissions, route.meta.adminAnyOf))
const roles = computed(() => (admin.me?.roles ?? []).map((r) => roleLabel(r, t)).join(', '))

const signingOut = ref(false)
async function signOut() {
  signingOut.value = true
  try {
    await auth.logout()
  } catch {
    // The session may already be gone server-side; the sign-in page is still the right place.
  } finally {
    auth.user = null
    admin.reset()
    signingOut.value = false
    await router.push({ name: 'login' })
  }
}
</script>

<template>
  <div class="tv-admin" data-testid="admin-layout">
    <a class="adm-skip" href="#admin-main">{{ t('admSkip') }}</a>
    <header class="adm-top">
      <RouterLink :to="{ name: 'admin-overview' }" class="adm-brand">{{ BRAND_NAME.toLowerCase() }}.</RouterLink>
      <span class="adm-badge">{{ t('admBadge') }}</span>
      <span class="adm-top-spacer" />
      <p v-if="admin.me" class="adm-top-user">
        <span>{{ t('admSignedInAs', { email: admin.me.user.email }) }}</span>
        <small v-if="roles">{{ t('admRoles', { roles }) }}</small>
      </p>
      <div class="adm-lang" role="group" :aria-label="t('language')">
        <button type="button" :aria-pressed="locale === 'en' ? 'true' : 'false'" :aria-label="`EN · ${t('english')}`" @click="setLocale('en')">EN</button>
        <button type="button" :aria-pressed="locale === 'id' ? 'true' : 'false'" :aria-label="`ID · ${t('bahasa')}`" @click="setLocale('id')">ID</button>
      </div>
      <RouterLink :to="{ name: 'admin-security' }" class="adm-top-link" data-testid="security-link" :aria-current="route.name === 'admin-security' ? 'page' : undefined">{{ t('admSecurity') }}</RouterLink>
      <a :href="organizerUrl" class="adm-top-link">{{ t('admOrganizerApp') }}</a>
      <button type="button" class="adm-top-button" :aria-busy="signingOut ? 'true' : undefined" :disabled="signingOut" @click="signOut">{{ t('admSignOut') }}</button>
    </header>

    <div class="adm-shell">
      <nav class="adm-side" :aria-label="t('admNavLabel')" data-testid="admin-nav">
        <div v-for="g in groups" :key="g.group" class="adm-side-group" role="group" :aria-labelledby="`adm-group-${g.group}`">
          <p :id="`adm-group-${g.group}`" class="adm-side-heading">{{ g.group === 'insights' ? t('admGroupInsights') : t('admGroupManagement') }}</p>
          <RouterLink
            v-for="item in g.items"
            :key="item.name"
            :to="linkFor(item)"
            class="adm-nav-link"
            :data-nav="item.name"
            :aria-current="isActive(item) ? 'page' : undefined"
          >
            <svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path :d="item.icon" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" /></svg>
            <span>{{ t(item.label) }}</span>
          </RouterLink>
        </div>
      </nav>

      <main id="admin-main" class="adm-main" tabindex="-1">
        <div class="adm-main-inner">
          <div v-if="admin.status === 'loading' && !admin.me" class="adm-skeleton" role="status">
            <span class="sr-only">{{ t('admLoadingWorkspace') }}</span>
            <div class="adm-skeleton-block" aria-hidden="true" />
          </div>
          <section v-else-if="admin.status === 'error'" class="adm-panel" data-testid="admin-me-error" aria-labelledby="adm-me-error">
            <h1 id="adm-me-error" class="adm-h1">{{ t('admMeErrorTitle') }}</h1>
            <p class="adm-intro">{{ t('admMeErrorBody') }}</p>
            <p style="margin-top: 12px"><button type="button" class="adm-btn adm-btn--primary" @click="admin.load()">{{ t('admRetry') }}</button></p>
          </section>
          <template v-else-if="admin.me">
            <RouterView v-if="allowed" />
            <template v-else>
              <h1 class="adm-h1">{{ route.meta.titleKey ? t(route.meta.titleKey).replace(/^Admin · /, '') : t('admDeniedTitle') }}</h1>
              <PermissionDenied />
            </template>
          </template>
        </div>
      </main>
    </div>
  </div>
</template>
