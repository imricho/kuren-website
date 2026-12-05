import { enableAutoUnmount, flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { AdminUserRow, Page } from '@/api/admin'
import { apiError, mountAdmin, stubFetch, type FakeCall } from '@/test/adminTestUtils'

import AdminDirectoryPage from './AdminDirectoryPage.vue'

enableAutoUnmount(afterEach)

const user = (i: number): AdminUserRow => ({
  id: `u${i}`,
  email: `person${i}@example.test`,
  full_name: `Person ${i}`,
  is_active: true,
  created_at: '2026-11-01T03:00:00Z',
  last_seen_at: null,
  invitation_count: 2,
  published_count: 1,
  roles: [],
})
const page = (items: AdminUserRow[], p = 1, total = 60): Page<AdminUserRow> => ({ items, total, page: p, page_size: 25 })
const userCalls = (calls: FakeCall[]) => calls.filter((c) => c.path === '/api/v1/admin/users')

describe('Users & invitations list', () => {
  afterEach(() => {
    vi.restoreAllMocks()
    vi.useRealTimers()
  })
  beforeEach(() => vi.restoreAllMocks())

  it('requests the page from the URL and pages through results', async () => {
    const { calls } = stubFetch((c) => (c.path === '/api/v1/admin/users' ? { body: page([user(1), user(2)], Number(c.query.get('page'))) } : undefined))
    const { wrapper, router } = await mountAdmin('/admin/users?page=2', { pages: { directory: AdminDirectoryPage } })
    expect(userCalls(calls)[0]!.query.get('page')).toBe('2')
    expect(userCalls(calls)[0]!.query.get('page_size')).toBe('25')
    expect(wrapper.text()).toContain('Showing 26–50 of 60')
    expect(wrapper.findAll('[data-testid="users-table"] tbody tr')).toHaveLength(2)

    await wrapper.get('[data-action="next"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.query.page).toBe('3')
    expect(userCalls(calls).at(-1)!.query.get('page')).toBe('3')
    expect(wrapper.get('[data-action="next"]').attributes('disabled')).toBeDefined()
  })

  it('debounces the search box into the URL and the request, resetting to page 1', async () => {
    vi.useFakeTimers()
    const { calls } = stubFetch((c) => (c.path === '/api/v1/admin/users' ? { body: page([user(1)]) } : undefined))
    const { wrapper, router } = await mountAdmin('/admin/users?page=3&status=active', { pages: { directory: AdminDirectoryPage } })
    const before = userCalls(calls).length
    const input = wrapper.get('[data-testid="admin-search"]')
    await input.setValue('de')
    await input.setValue('dewi')
    vi.advanceTimersByTime(299)
    await flushPromises()
    expect(userCalls(calls)).toHaveLength(before)
    vi.advanceTimersByTime(1)
    await flushPromises()
    expect(router.currentRoute.value.query).toEqual({ q: 'dewi', status: 'active' })
    const last = userCalls(calls).at(-1)!
    expect(last.query.get('q')).toBe('dewi')
    expect(last.query.get('status')).toBe('active')
    expect(last.query.get('page')).toBe('1')
    expect(userCalls(calls)).toHaveLength(before + 1)
  })

  it('shows an empty state', async () => {
    stubFetch((c) => (c.path === '/api/v1/admin/users' ? { body: page([], 1, 0) } : undefined))
    const { wrapper } = await mountAdmin('/admin/users?q=nobody', { pages: { directory: AdminDirectoryPage } })
    expect(wrapper.get('[data-testid="admin-empty"]').text()).toContain('No accounts match')
  })

  it('shows an error with Retry that reloads', async () => {
    let fail = true
    const { calls } = stubFetch((c) => {
      if (c.path !== '/api/v1/admin/users') return undefined
      return fail ? apiError(500, 'internal_error') : { body: page([user(7)], 1, 1) }
    })
    const { wrapper } = await mountAdmin('/admin/users', { pages: { directory: AdminDirectoryPage } })
    expect(wrapper.find('[data-testid="adm-error"]').exists()).toBe(true)
    fail = false
    await wrapper.get('[data-action="retry"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="adm-error"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('Person 7')
    expect(userCalls(calls)).toHaveLength(2)
  })

  it('shows "your role does not include this" on permission_denied', async () => {
    stubFetch((c) => (c.path === '/api/v1/admin/users' ? apiError(403, 'permission_denied') : undefined))
    const { wrapper } = await mountAdmin('/admin/users', { pages: { directory: AdminDirectoryPage } })
    expect(wrapper.find('[data-testid="adm-denied"]').exists()).toBe(true)
  })

  it('sends invitation filters to the server', async () => {
    const { calls } = stubFetch((c) => (c.path === '/api/v1/admin/invitations' ? { body: { items: [], total: 0, page: 1, page_size: 25 } } : undefined))
    await mountAdmin('/admin/invitations?category=wedding&status=published&event_from=2026-12-01', { pages: { directory: AdminDirectoryPage } })
    const call = calls.find((c) => c.path === '/api/v1/admin/invitations')!
    expect(call.query.get('category')).toBe('wedding')
    expect(call.query.get('status')).toBe('published')
    expect(call.query.get('event_from')).toBe('2026-12-01')
    expect(calls.some((c) => c.path === '/api/v1/admin/users')).toBe(false)
  })
})
