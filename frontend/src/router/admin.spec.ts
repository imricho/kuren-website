import { enableAutoUnmount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { AdminPermission } from '@/api/admin'
import AdminLayout from '@/layouts/AdminLayout.vue'
import { ALL_PERMISSIONS, apiError, fakeMe, mountAdmin, stubFetch } from '@/test/adminTestUtils'

const session = vi.hoisted(() => ({
  isAuthenticated: false,
  user: null as null | { id: string; email: string; full_name: string; created_at: string },
  ensureLoaded: vi.fn().mockResolvedValue(undefined),
  logout: vi.fn().mockResolvedValue(undefined),
}))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => session }))

import { isAdminHost } from './adminRoutes'
import router from './index'

enableAutoUnmount(afterEach)
vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
for (const record of router.getRoutes()) {
  if (record.components) record.components.default = { render: () => null }
}

function signIn() {
  session.isAuthenticated = true
  session.user = { id: 'admin-1', email: 'ops@example.test', full_name: 'Ops Person', created_at: '2026-01-01' }
}

describe('admin route guard', () => {
  beforeEach(async () => {
    setActivePinia(createPinia())
    session.isAuthenticated = false
    session.user = null
    vi.restoreAllMocks()
    vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
    await router.push('/login')
  })

  it('sends signed-out visitors to the existing login with the admin path as redirect', async () => {
    const { calls } = stubFetch(() => undefined)
    await router.push('/admin/users?q=dewi')
    expect(router.currentRoute.value.name).toBe('login')
    expect(router.currentRoute.value.query.redirect).toBe('/admin/users?q=dewi')
    expect(calls.some((c) => c.path === '/api/v1/admin/me')).toBe(false)
  })

  it('shows the no-access page to a signed-in account without an admin role', async () => {
    signIn()
    stubFetch((c) => (c.path === '/api/v1/admin/me' ? apiError(403, 'admin_required') : undefined))
    await router.push('/admin/traffic')
    expect(router.currentRoute.value.name).toBe('admin-no-access')
  })

  it('asks for a fresh sign-in when admin APIs need re-authentication', async () => {
    signIn()
    stubFetch((c) => (c.path === '/api/v1/admin/me' ? apiError(401, 'reauth_required') : undefined))
    await router.push('/admin/operations')
    expect(router.currentRoute.value.name).toBe('admin-reauth')
    expect(router.currentRoute.value.query.redirect).toBe('/admin/operations')
  })

  it('lets admins in and resolves the admin identity once', async () => {
    signIn()
    const { calls } = stubFetch((c) => (c.path === '/api/v1/admin/me' ? { body: fakeMe(ALL_PERMISSIONS) } : undefined))
    await router.push('/admin')
    expect(router.currentRoute.value.name).toBe('admin-overview')
    await router.push('/admin/users/u1')
    expect(router.currentRoute.value.name).toBe('admin-user')
    expect(calls.filter((c) => c.path === '/api/v1/admin/me')).toHaveLength(1)
  })

  it('keeps the organizer app and public pages working', async () => {
    signIn()
    stubFetch(() => ({ body: { items: [] } }))
    await router.push('/')
    expect(router.currentRoute.value.name).toBe('home')
    expect(router.resolve('/i/abc').meta.publicPage).toBe(true)
    expect(router.resolve('/admin/templates').meta.admin).toBe(true)
  })

  it('treats only admin.* hosts as the admin host', () => {
    expect(isAdminHost('admin.temuvibe.com')).toBe(true)
    expect(isAdminHost('temuvibe.com')).toBe(false)
    expect(isAdminHost('localhost')).toBe(false)
  })
})

describe('admin navigation reflects permissions', () => {
  const navOf = async (permissions: AdminPermission[], path = '/admin/support') => {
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
    const { wrapper } = await navOf(['metrics:read', 'invitations:read'], '/admin/invitations')
    const users = wrapper.get('[data-nav="admin-users"]')
    expect(users.attributes('href')).toBe('/admin/invitations')
    expect(users.attributes('aria-current')).toBe('page')
    expect(wrapper.findAll('[aria-current="page"]')).toHaveLength(1)
  })

  it('shows "your role does not include this" on a page the role lacks', async () => {
    const { wrapper } = await navOf(['metrics:read'], '/admin/operations')
    expect(wrapper.find('[data-testid="adm-denied"]').exists()).toBe(true)
    expect(wrapper.find('[data-stub="operations"]').exists()).toBe(false)
  })
})
