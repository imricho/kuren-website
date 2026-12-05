import { enableAutoUnmount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { AdminPermission } from '@/api/admin'
import AdminLayout from '@/layouts/AdminLayout.vue'
import AdminOverviewPage from '@/pages/AdminOverviewPage.vue'
import { ALL_PERMISSIONS, apiError, createAdminTestRouter, fakeMe, mountAdmin, stubFetch, type FakeCall } from '@/test/adminTestUtils'

import { afterAuthTarget } from './adminRoutes'

enableAutoUnmount(afterEach)

const ME = { id: 'admin-1', email: 'ops@example.test', full_name: 'Ops Person', created_at: '2026-01-01' }

/** Backend stub: signed in (unless `signedIn` is false) + an /admin/me reply. */
function backend(adminMe: (c: FakeCall) => ReturnType<Parameters<typeof stubFetch>[0]>, signedIn = true) {
  return stubFetch((c) => {
    if (c.path === '/api/v1/users/me') return signedIn ? { body: ME } : apiError(401, 'not_authenticated')
    if (c.path === '/api/v1/admin/me') return adminMe(c)
    return undefined
  })
}

describe('admin route guard', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.restoreAllMocks()
  })

  it('serves the workspace at the app root (no /admin prefix)', () => {
    const router = createAdminTestRouter()
    expect(router.resolve('/').name).toBe('admin-overview')
    expect(router.resolve('/users/u1').name).toBe('admin-user')
    expect(router.resolve('/invitations/i1').name).toBe('admin-invitation')
    expect(router.resolve('/access').meta.admin).toBe(true)
    expect(router.resolve('/mfa').name).toBe('mfa')
    expect(router.resolve('/admin/users').name).toBe('not-found')
  })

  it('sends signed-out visitors to the sign-in page with the path as redirect', async () => {
    const { calls } = backend(() => undefined, false)
    const router = createAdminTestRouter({}, { guard: true })
    await router.push('/users?q=dewi')
    expect(router.currentRoute.value.name).toBe('login')
    expect(router.currentRoute.value.query.redirect).toBe('/users?q=dewi')
    expect(calls.some((c) => c.path === '/api/v1/admin/me')).toBe(false)
  })

  it('shows the no-access page to a signed-in account without an admin role', async () => {
    backend(() => apiError(403, 'admin_required'))
    const router = createAdminTestRouter({}, { guard: true })
    await router.push('/traffic')
    expect(router.currentRoute.value.name).toBe('admin-no-access')
  })

  it('asks for a fresh sign-in when admin APIs need re-authentication', async () => {
    backend(() => apiError(401, 'reauth_required'))
    const router = createAdminTestRouter({}, { guard: true })
    await router.push('/operations')
    expect(router.currentRoute.value.name).toBe('admin-reauth')
    expect(router.currentRoute.value.query.redirect).toBe('/operations')
  })

  it('routes to /mfa when the session has not passed the two-factor check', async () => {
    backend(() => ({ status: 401, body: { error: { code: 'mfa_required', message: 'x', details: { enrolled: true } } } }))
    const router = createAdminTestRouter({}, { guard: true })
    await router.push('/templates')
    expect(router.currentRoute.value.name).toBe('mfa')
    expect(router.currentRoute.value.query.redirect).toBe('/templates')
  })

  it('lets admins in and resolves the admin identity once', async () => {
    const { calls } = backend(() => ({ body: fakeMe(ALL_PERMISSIONS) }))
    const router = createAdminTestRouter({}, { guard: true })
    await router.push('/')
    expect(router.currentRoute.value.name).toBe('admin-overview')
    await router.push('/users/u1')
    expect(router.currentRoute.value.name).toBe('admin-user')
    expect(calls.filter((c) => c.path === '/api/v1/admin/me')).toHaveLength(1)
  })

  it('sends a signed-in visitor away from the sign-in page', async () => {
    backend(() => ({ body: fakeMe(ALL_PERMISSIONS) }))
    const router = createAdminTestRouter({}, { guard: true })
    await router.push('/login?redirect=/growth')
    expect(router.currentRoute.value.name).toBe('admin-growth')
  })

  it('never redirects after sign-in to another site or back to /login or /mfa', () => {
    expect(afterAuthTarget('/users?q=a')).toBe('/users?q=a')
    expect(afterAuthTarget('//evil.example')).toBe('/')
    expect(afterAuthTarget('https://evil.example')).toBe('/')
    expect(afterAuthTarget('/mfa?redirect=/x')).toBe('/')
    expect(afterAuthTarget('/login')).toBe('/')
  })
})

describe('a 401 mfa_required from any admin API', () => {
  beforeEach(() => vi.restoreAllMocks())

  it('routes the page to /mfa, keeping where the admin was', async () => {
    stubFetch((c) =>
      c.path === '/api/v1/admin/metrics/overview'
        ? { status: 401, body: { error: { code: 'mfa_required', message: 'x', details: { enrolled: false } } } }
        : undefined,
    )
    const { router, admin } = await mountAdmin('/?from=2026-11-01&to=2026-11-30', { pages: { overview: AdminOverviewPage } })
    await flushPromises()
    expect(router.currentRoute.value.name).toBe('mfa')
    expect(router.currentRoute.value.query.redirect).toBe('/?from=2026-11-01&to=2026-11-30')
    expect(admin.status).toBe('mfa')
  })
})

describe('admin navigation reflects permissions', () => {
  const navOf = async (permissions: AdminPermission[], path = '/support') => {
    const { wrapper } = await mountAdmin(path, { permissions, pages: { layout: AdminLayout } })
    return { wrapper, names: wrapper.findAll('[data-nav]').map((a) => a.attributes('data-nav')) }
  }

  it('shows every item to a super admin', async () => {
    const { names } = await navOf(ALL_PERMISSIONS)
    expect(names).toEqual([
      'admin-overview', 'admin-traffic', 'admin-growth', 'admin-events',
      'admin-users', 'admin-templates', 'admin-operations', 'admin-support', 'admin-revenue', 'admin-access',
    ])
  })

  it('hides items a content admin may not use', async () => {
    const { names } = await navOf(['metrics:read'])
    expect(names).not.toContain('admin-users')
    expect(names).not.toContain('admin-operations')
    expect(names).not.toContain('admin-access')
    expect(names).toContain('admin-templates')
  })

  it('marks the current page and links support staff to the list they may see', async () => {
    const { wrapper } = await navOf(['metrics:read', 'invitations:read'], '/invitations')
    const users = wrapper.get('[data-nav="admin-users"]')
    expect(users.attributes('href')).toBe('/invitations')
    expect(users.attributes('aria-current')).toBe('page')
    expect(wrapper.findAll('[data-nav][aria-current="page"]')).toHaveLength(1)
  })

  it('shows "your role does not include this" on a page the role lacks', async () => {
    const { wrapper } = await navOf(['metrics:read'], '/operations')
    expect(wrapper.find('[data-testid="adm-denied"]').exists()).toBe(true)
    expect(wrapper.find('[data-stub="operations"]').exists()).toBe(false)
  })

  it('links every admin to Security and to the organizer app on its own origin', async () => {
    const { wrapper } = await navOf(['metrics:read'])
    expect(wrapper.get('[data-testid="security-link"]').attributes('href')).toBe('/security')
    const organizer = wrapper.findAll('a').find((a) => a.text() === 'Organizer app')!
    expect(organizer.attributes('href')).toBe('http://localhost:5173')
  })

  it('signs out through the API and returns to the sign-in page', async () => {
    const { calls } = stubFetch((c) => (c.path === '/api/v1/auth/logout' ? { status: 204 } : undefined))
    const { wrapper, router } = await mountAdmin('/support', { pages: { layout: AdminLayout } })
    const button = wrapper.findAll('button').find((b) => b.text() === 'Sign out')!
    await button.trigger('click')
    await flushPromises()
    expect(calls.some((c) => c.method === 'POST' && c.path === '/api/v1/auth/logout')).toBe(true)
    expect(router.currentRoute.value.name).toBe('login')
  })
})
