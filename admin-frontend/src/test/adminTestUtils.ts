/**
 * Helpers for admin specs: a routed fetch stub and a router with the real admin route
 * table (stub pages unless given), optionally with the app's global guard.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { defineComponent, h, type Component } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { vi } from 'vitest'

import type { AdminMe, AdminPermission } from '@/api/admin'
import { adminRoutes, appGuard, type AdminPages } from '@/router/adminRoutes'
import { useAdminStore } from '@/stores/admin'

export interface FakeCall {
  method: string
  url: string
  path: string
  query: URLSearchParams
  body: unknown
}

type Reply = { status?: number; body?: unknown } | undefined
type Handler = (call: FakeCall) => Reply | Promise<Reply>

/** Stub global fetch; `handler` maps each call to a reply (default 404). Records calls. */
export function stubFetch(handler: Handler) {
  const calls: FakeCall[] = []
  const spy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
    const raw = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url
    const url = new URL(raw, 'http://localhost')
    const call: FakeCall = {
      method: (init?.method ?? 'GET').toUpperCase(),
      url: raw,
      path: url.pathname,
      query: url.searchParams,
      body: typeof init?.body === 'string' ? JSON.parse(init.body) : undefined,
    }
    calls.push(call)
    const reply = (await handler(call)) ?? { status: 404, body: { error: { code: 'not_found', message: 'nope' } } }
    const status = reply.status ?? 200
    return new Response(status === 204 || reply.body === undefined ? null : JSON.stringify(reply.body), {
      status,
      headers: { 'Content-Type': 'application/json' },
    })
  })
  return { spy, calls }
}

export const apiError = (status: number, code: string) => ({ status, body: { error: { code, message: code, details: null } } })

export function fakeMe(permissions: AdminPermission[], roles: AdminMe['roles'] = ['super_admin']): AdminMe {
  return { user: { id: 'admin-1', email: 'ops@example.test', full_name: 'Ops Person' }, roles, permissions }
}

export const ALL_PERMISSIONS: AdminPermission[] = ['metrics:read', 'users:read', 'invitations:read', 'operations:read', 'access:read', 'access:manage']

const Stub = (name: string) => defineComponent({ name, render: () => h('div', { 'data-stub': name }) })
const Passthrough = defineComponent({ name: 'AdminShellStub', render: () => h(RouterView) })

export function createAdminTestRouter(pages: Partial<AdminPages> = {}, opts: { guard?: boolean } = {}) {
  const defaults: AdminPages = {
    layout: Passthrough,
    overview: Stub('overview'),
    traffic: Stub('traffic'),
    growth: Stub('growth'),
    events: Stub('events'),
    directory: Stub('directory'),
    user: Stub('user'),
    invitation: Stub('invitation'),
    templates: Stub('templates'),
    operations: Stub('operations'),
    planned: Stub('planned'),
    access: Stub('access'),
    security: Stub('security'),
    issue: Stub('issue'),
    login: Stub('login'),
    mfa: Stub('mfa'),
    notFound: Stub('not-found'),
  }
  const router = createRouter({ history: createMemoryHistory(), routes: adminRoutes({ ...defaults, ...pages }) })
  if (opts.guard) router.beforeEach(appGuard)
  return router
}

/** Mount the admin route table at `path` with an admin identity already resolved. */
export async function mountAdmin(path: string, opts: { permissions?: AdminPermission[]; pages?: Partial<AdminPages>; root?: Component } = {}) {
  const pinia = createPinia()
  setActivePinia(pinia)
  const admin = useAdminStore()
  admin.me = fakeMe(opts.permissions ?? ALL_PERMISSIONS)
  admin.status = 'ready'
  const router = createAdminTestRouter(opts.pages)
  await router.push(path)
  await router.isReady()
  const Root = opts.root ?? defineComponent({ render: () => h(RouterView) })
  const wrapper = mount(Root, { global: { plugins: [pinia, router] }, attachTo: document.body })
  await flushPromises()
  return { wrapper, router, pinia, admin }
}
