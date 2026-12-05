import { enableAutoUnmount, flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { apiError, mountAdmin, stubFetch, type FakeCall } from '@/test/adminTestUtils'

import AdminSecurityPage from './AdminSecurityPage.vue'

enableAutoUnmount(afterEach)

function backend(remaining: number, overrides: (c: FakeCall) => ReturnType<Parameters<typeof stubFetch>[0]> = () => undefined) {
  return stubFetch((c) => {
    const o = overrides(c)
    if (o) return o
    if (c.path === '/api/v1/admin/mfa/status') return { body: { enrolled: true, verified: true, recovery_codes_remaining: remaining } }
    if (c.path === '/api/v1/admin/mfa/recovery-codes') return { body: { recovery_codes: ['new1-new1-new1', 'new2-new2-new2'] } }
    return undefined
  })
}

describe('Security (own two-factor settings)', () => {
  beforeEach(() => vi.restoreAllMocks())

  it('shows how many recovery codes are left and warns at 3 or fewer', async () => {
    backend(3)
    const { wrapper } = await mountAdmin('/security', { permissions: ['metrics:read'], pages: { security: AdminSecurityPage } })
    expect(wrapper.get('[data-testid="codes-remaining"]').text()).toBe('Recovery codes left: 3')
    expect(wrapper.get('[data-testid="codes-low"]').text()).toContain('Only 3 recovery codes left')
  })

  it('does not warn with plenty of codes', async () => {
    backend(8)
    const { wrapper } = await mountAdmin('/security', { pages: { security: AdminSecurityPage } })
    expect(wrapper.find('[data-testid="codes-low"]').exists()).toBe(false)
  })

  it('creates new recovery codes with a current code and shows them once', async () => {
    const { calls } = backend(2)
    const { wrapper } = await mountAdmin('/security', { pages: { security: AdminSecurityPage } })
    await wrapper.get('[data-action="open-regenerate"]').trigger('click')
    await wrapper.get('[data-testid="regenerate-form"] input[name="code"]').setValue('123456')
    await wrapper.get('[data-testid="regenerate-form"]').trigger('submit')
    await flushPromises()
    expect(calls.find((c) => c.path === '/api/v1/admin/mfa/recovery-codes')!.body).toEqual({ code: '123456' })
    const codes = wrapper.get('[data-testid="new-codes"]')
    expect(codes.text()).toContain('new2-new2-new2')
    await codes.get('input[name="saved"]').setValue(true)
    await codes.get('[data-action="continue"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="new-codes"]').exists()).toBe(false)
    expect(calls.filter((c) => c.path === '/api/v1/admin/mfa/status')).toHaveLength(2)
  })

  it('explains an invalid code', async () => {
    backend(5, (c) => (c.path === '/api/v1/admin/mfa/recovery-codes' ? apiError(422, 'invalid_code') : undefined))
    const { wrapper } = await mountAdmin('/security', { pages: { security: AdminSecurityPage } })
    await wrapper.get('[data-action="open-regenerate"]').trigger('click')
    await wrapper.get('input[name="code"]').setValue('999999')
    await wrapper.get('[data-testid="regenerate-form"]').trigger('submit')
    await flushPromises()
    expect(wrapper.text()).toContain('That code is not valid')
  })
})
