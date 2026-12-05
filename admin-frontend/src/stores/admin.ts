/**
 * The caller's admin identity (GET /admin/me), resolved once per app session.
 * The server is the real enforcement; this only lets the UI reflect it.
 */
import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { adminApi, type AdminMe, type AdminPermission } from '@/api/admin'
import { ApiError } from '@/api/http'

export type AdminSessionStatus = 'idle' | 'loading' | 'ready' | 'no_access' | 'reauth' | 'mfa' | 'signed_out' | 'error'

/** Map an admin API failure to the session state it implies (null = an ordinary page error). */
export function sessionStatusOf(err: unknown): Exclude<AdminSessionStatus, 'idle' | 'loading' | 'ready'> | null {
  if (!(err instanceof ApiError)) return null
  if (err.status === 401 && err.code === 'reauth_required') return 'reauth'
  // This session has not passed the TOTP check yet (set up or verify on /mfa).
  if (err.status === 401 && err.code === 'mfa_required') return 'mfa'
  if (err.status === 401) return 'signed_out'
  if (err.status === 403 && err.code === 'admin_required') return 'no_access'
  return null
}

export const useAdminStore = defineStore('admin', () => {
  const me = ref<AdminMe | null>(null)
  const status = ref<AdminSessionStatus>('idle')
  let pending: Promise<void> | null = null

  const permissions = computed<readonly AdminPermission[]>(() => me.value?.permissions ?? [])
  const can = (permission: AdminPermission) => permissions.value.includes(permission)

  function load(): Promise<void> {
    pending ??= (async () => {
      status.value = 'loading'
      try {
        me.value = await adminApi.me()
        status.value = 'ready'
      } catch (err) {
        me.value = null
        status.value = sessionStatusOf(err) ?? 'error'
      } finally {
        pending = null
      }
    })()
    return pending
  }

  /** Resolve once; a failed or denied lookup is retried on the next admin navigation. */
  function ensureLoaded(): Promise<void> {
    if (status.value === 'ready') return Promise.resolve()
    return load()
  }

  /** An admin endpoint said the session changed (expired, re-auth, role removed). */
  function invalidate(next: Exclude<AdminSessionStatus, 'idle' | 'loading' | 'ready'>) {
    me.value = null
    status.value = next
  }

  function reset() {
    me.value = null
    status.value = 'idle'
  }

  return { me, status, permissions, can, load, ensureLoaded, invalidate, reset }
})
