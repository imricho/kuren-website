<script setup lang="ts">
/**
 * Users & invitations: two server-side lists (search, filters, pagination), each in the URL
 * so links, reloads and Back keep the view. The search box is debounced.
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter, type LocationQueryRaw } from 'vue-router'

import { adminApi, type InvitationListQuery, type UserListQuery } from '@/api/admin'
import { useAppLocale } from '@/composables/useAppLocale'
import AdminPageHeader from '@/features/admin/components/AdminPageHeader.vue'
import LoadState from '@/features/admin/components/LoadState.vue'
import PaginationBar from '@/features/admin/components/PaginationBar.vue'
import StatusPill from '@/features/admin/components/StatusPill.vue'
import { categoryLabel, invitationStatusLabel, roleLabel, variantName } from '@/features/admin/copy'
import { formatDay, formatInstantDate, formatNumber, isIsoDay } from '@/features/admin/format'
import { useAdminResource } from '@/features/admin/useAdminResource'
import { CATEGORIES, VARIANTS } from '@/features/invitation/registry'
import { useAdminStore } from '@/stores/admin'

const props = defineProps<{ tab: 'users' | 'invitations' }>()
const SEARCH_DEBOUNCE_MS = 300
const PAGE_SIZE = 25

const { t, locale } = useAppLocale()
const route = useRoute()
const router = useRouter()
const admin = useAdminStore()

const str = (v: unknown) => (typeof v === 'string' ? v : '')
const pageParam = computed(() => {
  const n = Number.parseInt(str(route.query.page), 10)
  return Number.isFinite(n) && n > 0 ? n : 1
})

const params = computed<UserListQuery | InvitationListQuery>(() => {
  const q = str(route.query.q).trim() || undefined
  const status = str(route.query.status) || undefined
  if (props.tab === 'users') {
    return { q, status: status === 'active' || status === 'inactive' ? status : undefined, page: pageParam.value, page_size: PAGE_SIZE }
  }
  return {
    q,
    status: status === 'draft' || status === 'published' ? status : undefined,
    category: str(route.query.category) || undefined,
    variant: str(route.query.variant) || undefined,
    event_from: isIsoDay(route.query.event_from) ? route.query.event_from : undefined,
    event_to: isIsoDay(route.query.event_to) ? route.query.event_to : undefined,
    page: pageParam.value,
    page_size: PAGE_SIZE,
  }
})

const users = useAdminResource(
  () => (props.tab === 'users' ? adminApi.users(params.value as UserListQuery) : Promise.resolve(null)),
  () => (props.tab === 'users' ? params.value : null),
)
const invitations = useAdminResource(
  () => (props.tab === 'invitations' ? adminApi.invitations(params.value as InvitationListQuery) : Promise.resolve(null)),
  () => (props.tab === 'invitations' ? params.value : null),
)
const current = computed(() => (props.tab === 'users' ? users : invitations))

/** Replace query values (empty = removed); any filter change goes back to page 1. */
function setQuery(changes: Record<string, string | undefined>, resetPage = true) {
  const next: LocationQueryRaw = { ...route.query, ...changes }
  if (resetPage) delete next.page
  for (const [k, v] of Object.entries(next)) if (v === undefined || v === '') delete next[k]
  void router.replace({ query: next })
}

// Debounced search box, kept in sync when the URL changes (Back, tab switch).
const search = ref(str(route.query.q))
watch(() => route.query.q, (q) => {
  if (str(q) !== search.value) search.value = str(q)
})
let timer: ReturnType<typeof setTimeout> | undefined
function onSearchInput() {
  clearTimeout(timer)
  timer = setTimeout(() => setQuery({ q: search.value.trim() || undefined }), SEARCH_DEBOUNCE_MS)
}
function submitSearch() {
  clearTimeout(timer)
  setQuery({ q: search.value.trim() || undefined })
}
onBeforeUnmount(() => clearTimeout(timer))

const variantOptions = computed(() => {
  const cat = str(route.query.category)
  return VARIANTS.filter((v) => !cat || v.category === cat)
})
const hasFilters = computed(() => ['q', 'status', 'category', 'variant', 'event_from', 'event_to'].some((k) => str(route.query[k])))
function clearFilters() {
  search.value = ''
  void router.replace({ query: {} })
}

const tabs = computed(() =>
  [
    admin.can('users:read') ? { name: 'admin-users', label: t('admTabUsers'), tab: 'users' } : null,
    admin.can('invitations:read') ? { name: 'admin-invitations', label: t('admTabInvitationsList'), tab: 'invitations' } : null,
  ].filter((x): x is NonNullable<typeof x> => x !== null),
)
const date = (iso: string | null) => (iso ? formatInstantDate(iso, locale.value) : t('admDash'))
</script>

<template>
  <AdminPageHeader :eyebrow="t('admGroupManagement')" :title="t('admNavUsers')" :intro="t('admDirectoryIntro')" />
  <nav v-if="tabs.length > 1" class="adm-presets" :aria-label="t('admNavUsers')">
    <RouterLink v-for="item in tabs" :key="item.name" :to="{ name: item.name }" class="adm-chip" :aria-current="tab === item.tab ? 'page' : undefined">
      {{ item.label }}
    </RouterLink>
  </nav>

  <section class="adm-panel" :aria-label="tab === 'users' ? t('admTabUsers') : t('admTabInvitationsList')">
    <form class="adm-filters" role="search" @submit.prevent="submitSearch">
      <label class="adm-field adm-field--grow">
        {{ t('admSearch') }}
        <input
          v-model="search"
          class="adm-input"
          type="search"
          name="q"
          autocomplete="off"
          :placeholder="tab === 'users' ? t('admSearchUsersPlaceholder') : t('admSearchInvitationsPlaceholder')"
          data-testid="admin-search"
          @input="onSearchInput"
        />
      </label>
      <label class="adm-field">
        {{ t('admFilterStatus') }}
        <select class="adm-select" name="status" :value="str(route.query.status)" @change="setQuery({ status: ($event.target as HTMLSelectElement).value })">
          <option value="">{{ t('admFilterAll') }}</option>
          <template v-if="tab === 'users'">
            <option value="active">{{ t('admActive') }}</option>
            <option value="inactive">{{ t('admInactive') }}</option>
          </template>
          <template v-else>
            <option value="draft">{{ t('admStatusDraft') }}</option>
            <option value="published">{{ t('admStatusPublished') }}</option>
          </template>
        </select>
      </label>
      <template v-if="tab === 'invitations'">
        <label class="adm-field">
          {{ t('admFilterCategory') }}
          <select class="adm-select" name="category" :value="str(route.query.category)" @change="setQuery({ category: ($event.target as HTMLSelectElement).value, variant: undefined })">
            <option value="">{{ t('admFilterAll') }}</option>
            <option v-for="c in CATEGORIES" :key="c.id" :value="c.id">{{ c.label[locale] }}</option>
          </select>
        </label>
        <label class="adm-field">
          {{ t('admFilterVariant') }}
          <select class="adm-select" name="variant" :value="str(route.query.variant)" @change="setQuery({ variant: ($event.target as HTMLSelectElement).value })">
            <option value="">{{ t('admFilterAll') }}</option>
            <option v-for="v in variantOptions" :key="v.id" :value="v.id">{{ v.label[locale] }}</option>
          </select>
        </label>
        <label class="adm-field">
          {{ t('admEventFrom') }}
          <input class="adm-input" type="date" name="event_from" :value="str(route.query.event_from)" @change="setQuery({ event_from: ($event.target as HTMLInputElement).value })" />
        </label>
        <label class="adm-field">
          {{ t('admEventTo') }}
          <input class="adm-input" type="date" name="event_to" :value="str(route.query.event_to)" @change="setQuery({ event_to: ($event.target as HTMLInputElement).value })" />
        </label>
      </template>
      <button type="submit" class="adm-btn">{{ t('admSearch') }}</button>
      <button v-if="hasFilters" type="button" class="adm-btn" data-action="clear-filters" @click="clearFilters">{{ t('admClearFilters') }}</button>
    </form>
  </section>

  <section class="adm-panel">
    <LoadState :state="current.state.value" :error="current.error.value" :blocks="1" @retry="current.reload">
      <template v-if="tab === 'users' && users.data.value">
        <p v-if="!users.data.value.items.length" class="adm-muted" role="status" data-testid="admin-empty">{{ t('admEmptyUsers') }}</p>
        <template v-else>
          <div class="adm-table-wrap">
            <table class="adm-table" data-testid="users-table">
              <caption class="sr-only">{{ t('admTabUsers') }}</caption>
              <thead>
                <tr>
                  <th scope="col">{{ t('admColName') }}</th>
                  <th scope="col">{{ t('admColStatus') }}</th>
                  <th scope="col">{{ t('admColCreated') }}</th>
                  <th scope="col">{{ t('admColLastSeen') }}</th>
                  <th scope="col" class="num">{{ t('admColInvitations') }}</th>
                  <th scope="col" class="num">{{ t('admColPublished') }}</th>
                  <th scope="col">{{ t('admColRoles') }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="u in users.data.value.items" :key="u.id">
                  <td>
                    <RouterLink :to="{ name: 'admin-user', params: { id: u.id } }" :aria-label="t('admViewDetails', { name: u.full_name || u.email })">{{ u.full_name || u.email }}</RouterLink>
                    <div class="adm-small adm-muted">{{ u.email }}</div>
                  </td>
                  <td><StatusPill :tone="u.is_active ? 'ok' : 'planned'">{{ u.is_active ? t('admActive') : t('admInactive') }}</StatusPill></td>
                  <td>{{ date(u.created_at) }}</td>
                  <td>{{ u.last_seen_at ? date(u.last_seen_at) : t('admNever') }}</td>
                  <td class="num">{{ formatNumber(u.invitation_count, locale) }}</td>
                  <td class="num">{{ formatNumber(u.published_count, locale) }}</td>
                  <td>{{ u.roles.length ? u.roles.map((r) => roleLabel(r, t)).join(', ') : t('admDash') }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <PaginationBar :page="users.data.value.page" :page-size="users.data.value.page_size" :total="users.data.value.total" @change="(p) => setQuery({ page: String(p) }, false)" />
        </template>
      </template>

      <template v-if="tab === 'invitations' && invitations.data.value">
        <p v-if="!invitations.data.value.items.length" class="adm-muted" role="status" data-testid="admin-empty">{{ t('admEmptyInvitations') }}</p>
        <template v-else>
          <div class="adm-table-wrap">
            <table class="adm-table" data-testid="invitations-table">
              <caption class="sr-only">{{ t('admTabInvitationsList') }}</caption>
              <thead>
                <tr>
                  <th scope="col">{{ t('admColTitle') }}</th>
                  <th scope="col">{{ t('admColOwner') }}</th>
                  <th scope="col">{{ t('admColType') }}</th>
                  <th scope="col">{{ t('admColStatus') }}</th>
                  <th scope="col">{{ t('admColUpdated') }}</th>
                  <th scope="col">{{ t('admColFirstEvent') }}</th>
                  <th scope="col" class="num">{{ t('admColResponses') }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="inv in invitations.data.value.items" :key="inv.id">
                  <td>
                    <RouterLink :to="{ name: 'admin-invitation', params: { id: inv.id } }" :aria-label="t('admViewDetails', { name: inv.title || t('admUntitled') })">{{ inv.title || t('admUntitled') }}</RouterLink>
                    <div v-if="inv.slug" class="adm-small adm-muted">/i/{{ inv.slug }}</div>
                  </td>
                  <td>{{ inv.owner.email }}</td>
                  <td>{{ categoryLabel(inv.category, locale) }} · {{ variantName(inv.variant, locale) }}</td>
                  <td><StatusPill :tone="inv.status === 'published' ? 'ok' : 'planned'">{{ invitationStatusLabel(inv.status, t) }}</StatusPill></td>
                  <td>{{ date(inv.updated_at) }}</td>
                  <td>{{ inv.first_event_date ? formatDay(inv.first_event_date, locale) : t('admDash') }}</td>
                  <td class="num">{{ formatNumber(inv.rsvp_responses, locale) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <PaginationBar :page="invitations.data.value.page" :page-size="invitations.data.value.page_size" :total="invitations.data.value.total" @change="(p) => setQuery({ page: String(p) }, false)" />
        </template>
      </template>
    </LoadState>
  </section>
</template>
