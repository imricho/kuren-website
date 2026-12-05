/**
 * Load one admin endpoint with loading / error / permission-denied states, a Retry,
 * and stale-response protection. Session-level failures (re-auth, two-factor check needed,
 * no admin role, signed out) leave the page for the matching screen.
 */
import { ref, shallowRef, watch, type Ref, type ShallowRef } from 'vue'
import { useRoute, useRouter, type RouteLocationNormalizedLoaded, type Router } from 'vue-router'

import { ApiError } from '@/api/http'
import { sessionStatusOf, useAdminStore } from '@/stores/admin'
import { useAuthStore } from '@/stores/auth'

export type ResourceState = 'loading' | 'ready' | 'error' | 'denied'

/** True when an admin API said the caller's role lacks this permission. */
export const isPermissionDenied = (err: unknown) => err instanceof ApiError && err.status === 403 && err.code === 'permission_denied'

/**
 * If `err` means the admin session is not usable (re-auth needed, two-factor check needed,
 * admin role removed, signed out),
 * navigate to the matching screen and return true.
 */
export function handleAdminSessionError(err: unknown, router: Router, route: RouteLocationNormalizedLoaded): boolean {
  const status = sessionStatusOf(err)
  if (!status) return false
  const admin = useAdminStore()
  admin.invalidate(status)
  if (status === 'reauth') void router.replace({ name: 'admin-reauth', query: { redirect: route.fullPath } })
  else if (status === 'mfa') void router.replace({ name: 'mfa', query: { redirect: route.fullPath } })
  else if (status === 'no_access') void router.replace({ name: 'admin-no-access' })
  else {
    useAuthStore().user = null
    admin.reset()
    void router.replace({ name: 'login', query: { redirect: route.fullPath } })
  }
  return true
}

export interface AdminResource<T> {
  data: ShallowRef<T | null>
  state: Ref<ResourceState>
  error: Ref<ApiError | null>
  refreshing: Ref<boolean>
  reload: () => Promise<void>
}

/**
 * `params`: what the request depends on (e.g. the period query); the resource reloads when its
 * serialized value changes, so unrelated query changes (a tab) never refetch.
 */
export function useAdminResource<T>(fetcher: () => Promise<T>, params?: () => unknown): AdminResource<T> {
  const router = useRouter()
  const route = useRoute()
  const data = shallowRef<T | null>(null)
  const state = ref<ResourceState>('loading')
  const error = ref<ApiError | null>(null)
  const refreshing = ref(false)
  let seq = 0

  async function reload() {
    const id = ++seq
    if (data.value && state.value === 'ready') refreshing.value = true
    else state.value = 'loading'
    try {
      const result = await fetcher()
      if (id !== seq) return
      data.value = result
      error.value = null
      state.value = 'ready'
    } catch (err) {
      if (id !== seq) return
      if (handleAdminSessionError(err, router, route)) return
      data.value = null
      if (isPermissionDenied(err)) {
        state.value = 'denied'
        return
      }
      error.value = err instanceof ApiError ? err : new ApiError(0, 'unknown_error', String(err))
      state.value = 'error'
    } finally {
      if (id === seq) refreshing.value = false
    }
  }

  if (params) watch(() => JSON.stringify(params() ?? null), () => void reload(), { immediate: true })
  else void reload()

  return { data, state, error, refreshing, reload }
}
