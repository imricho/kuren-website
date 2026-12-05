import { enableAutoUnmount, flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { AdminEntry } from '@/api/admin'
import { apiError, mountAdmin, stubFetch, type FakeCall } from '@/test/adminTestUtils'

import AdminAccessPage from './AdminAccessPage.vue'

enableAutoUnmount(afterEach)

const admins: AdminEntry[] = [
  { user_id: 'admin-1', email: 'ops@example.test', full_name: 'Ops Person', roles: [{ role: 'super_admin', granted_at: '2026-11-01T00:00:00Z', granted_by_email: null }] },
  { user_id: 'u2', email: 'helper@example.test', full_name: 'Helper', roles: [{ role: 'support', granted_at: '2026-11-02T00:00:00Z', granted_by_email: 'ops@example.test' }] },
]

function backend(overrides: (c: FakeCall) => ReturnType<Parameters<typeof stubFetch>[0]> | undefined = () => undefined) {
  return stubFetch((c) => {
    const o = overrides(c)
    if (o) return o
    if (c.path === '/api/v1/admin/access/admins') return { body: { items: admins } }
    if (c.path === '/api/v1/admin/access/audit') return { body: { items: [], total: 0, page: 1, page_size: 25 } }
    return undefined
  })
}

describe('Admin access', () => {
  beforeEach(() => vi.restoreAllMocks())

  it('grants a role by email and reloads the admins list', async () => {
    const { calls } = backend((c) => (c.method === 'POST' && c.path === '/api/v1/admin/access/grants' ? { status: 201, body: admins[1] } : undefined))
    const { wrapper } = await mountAdmin('/admin/access', { pages: { access: AdminAccessPage } })
    await wrapper.get('input[name="email"]').setValue(' new@example.test ')
    await wrapper.get('select[name="role"]').setValue('operations')
    await wrapper.get('[data-testid="grant-form"]').trigger('submit')
    await flushPromises()
    const post = calls.find((c) => c.method === 'POST')!
    expect(post.path).toBe('/api/v1/admin/access/grants')
    expect(post.body).toEqual({ email: 'new@example.test', role: 'operations' })
    expect(wrapper.get('[data-testid="access-feedback"]').text()).toContain('Operations granted to new@example.test')
    expect(calls.filter((c) => c.path === '/api/v1/admin/access/admins')).toHaveLength(2)
  })

  it('explains a grant for an unknown account', async () => {
    backend((c) => (c.method === 'POST' ? apiError(404, 'not_found') : undefined))
    const { wrapper } = await mountAdmin('/admin/access', { pages: { access: AdminAccessPage } })
    await wrapper.get('input[name="email"]').setValue('ghost@example.test')
    await wrapper.get('[data-testid="grant-form"]').trigger('submit')
    await flushPromises()
    expect(wrapper.text()).toContain('There is no active account with this email.')
  })

  it('revokes a role only after confirming in the dialog', async () => {
    const { calls } = backend((c) => (c.method === 'DELETE' ? { status: 204 } : undefined))
    const { wrapper } = await mountAdmin('/admin/access', { pages: { access: AdminAccessPage } })
    const revoke = wrapper.get('[data-user="u2"] [data-action="revoke"]')
    expect(revoke.attributes('aria-label')).toBe('Revoke Support from helper@example.test')
    await revoke.trigger('click')
    await flushPromises()
    expect(calls.some((c) => c.method === 'DELETE')).toBe(false)
    const dialog = wrapper.get('[data-testid="confirm-dialog"]')
    expect(dialog.text()).toContain('helper@example.test will lose the Support role')
    await dialog.get('[data-action="confirm"]').trigger('click')
    await flushPromises()
    const del = calls.find((c) => c.method === 'DELETE')!
    expect(del.path).toBe('/api/v1/admin/access/grants/u2/support')
    expect(wrapper.get('[data-testid="access-feedback"]').text()).toContain('Support revoked from helper@example.test')
  })

  it('reports the last-super-admin refusal', async () => {
    backend((c) => (c.method === 'DELETE' ? apiError(409, 'last_super_admin') : undefined))
    const { wrapper } = await mountAdmin('/admin/access', { pages: { access: AdminAccessPage } })
    await wrapper.get('[data-user="u2"] [data-action="revoke"]').trigger('click')
    await flushPromises()
    await wrapper.get('[data-testid="confirm-dialog"] [data-action="confirm"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="access-feedback"]').text()).toContain('no super admin')
  })

  it('is read-only without access:manage', async () => {
    const { calls } = backend()
    const { wrapper } = await mountAdmin('/admin/access', { permissions: ['metrics:read', 'access:read'], pages: { access: AdminAccessPage } })
    expect(wrapper.find('[data-testid="grant-form"]').exists()).toBe(false)
    expect(wrapper.find('[data-action="revoke"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="admins-table"]').exists()).toBe(true)
    expect(calls.some((c) => c.path === '/api/v1/admin/access/audit')).toBe(true)
  })
})
