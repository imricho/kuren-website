import { enableAutoUnmount, flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, onTestFinished, vi } from 'vitest'

import { apiError, mountAdmin, stubFetch, type FakeCall } from '@/test/adminTestUtils'

import MfaPage from './MfaPage.vue'

enableAutoUnmount(afterEach)

const QR = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10"/></svg>'
const CODES = Array.from({ length: 10 }, (_, i) => `aaaa-bbbb-000${i}`)
type Reply = ReturnType<Parameters<typeof stubFetch>[0]>

function backend(status: { enrolled: boolean; verified: boolean }, overrides: (c: FakeCall) => Reply = () => undefined) {
  return stubFetch((c) => {
    const o = overrides(c)
    if (o) return o
    if (c.path === '/api/v1/admin/mfa/status') return { body: { ...status, recovery_codes_remaining: 10 } }
    if (c.path === '/api/v1/admin/mfa/enroll') return { body: { secret: 'JBSWY3DPEHPK3PXP', otpauth_uri: 'otpauth://totp/x', qr_svg: QR } }
    if (c.path === '/api/v1/admin/mfa/enroll/confirm') return { body: { recovery_codes: CODES } }
    if (c.path === '/api/v1/admin/mfa/verify') return { status: 204 }
    return undefined
  })
}

const mountMfa = (path = '/mfa?redirect=/traffic') => mountAdmin(path, { pages: { mfa: MfaPage } })

describe('MFA setup (not enrolled)', () => {
  beforeEach(() => vi.restoreAllMocks())

  it('renders the QR code as an image (never as injected markup) and the grouped setup key', async () => {
    const { calls } = backend({ enrolled: false, verified: false })
    const { wrapper } = await mountMfa()
    expect(calls.some((c) => c.method === 'POST' && c.path === '/api/v1/admin/mfa/enroll')).toBe(true)
    const img = wrapper.get('img[data-testid="mfa-qr"]')
    expect(img.attributes('src')).toBe(`data:image/svg+xml;utf8,${encodeURIComponent(QR)}`)
    expect(img.attributes('alt')).toContain('QR code')
    expect(wrapper.find('[data-testid="mfa-page"] svg rect').exists()).toBe(false)
    expect(wrapper.get('[data-testid="mfa-secret"]').text()).toBe('JBSW Y3DP EHPK 3PXP')
    const input = wrapper.get('[data-testid="mfa-setup-form"] input[name="code"]')
    expect(input.attributes('inputmode')).toBe('numeric')
    expect(input.attributes('autocomplete')).toBe('one-time-code')
  })

  it('copies the setup key without spaces', async () => {
    backend({ enrolled: false, verified: false })
    const writeText = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
    const { wrapper } = await mountMfa()
    await wrapper.get('[data-action="copy-secret"]').trigger('click')
    await flushPromises()
    expect(writeText).toHaveBeenCalledWith('JBSWY3DPEHPK3PXP')
    expect(wrapper.text()).toContain('Copied')
  })

  it('shows an inline error for an invalid code', async () => {
    backend({ enrolled: false, verified: false }, (c) => (c.path === '/api/v1/admin/mfa/enroll/confirm' ? apiError(422, 'invalid_code') : undefined))
    const { wrapper, router } = await mountMfa()
    await wrapper.get('input[name="code"]').setValue('123456')
    await wrapper.get('[data-testid="mfa-setup-form"]').trigger('submit')
    await flushPromises()
    expect(wrapper.get('[data-testid="mfa-field-error"]').text()).toContain('That code is not valid')
    expect(wrapper.get('input[name="code"]').attributes('aria-invalid')).toBe('true')
    expect(router.currentRoute.value.name).toBe('mfa')
  })

  it('shows the recovery codes once and requires the acknowledgement before continuing', async () => {
    const { calls } = backend({ enrolled: false, verified: false })
    const { wrapper, router } = await mountMfa()
    await wrapper.get('input[name="code"]').setValue('123 456')
    await wrapper.get('[data-testid="mfa-setup-form"]').trigger('submit')
    await flushPromises()
    expect(calls.find((c) => c.path === '/api/v1/admin/mfa/enroll/confirm')!.body).toEqual({ code: '123456' })

    const codes = wrapper.get('[data-testid="recovery-codes"]')
    expect(codes.findAll('li')).toHaveLength(10)
    expect(codes.text()).toContain('aaaa-bbbb-0009')
    expect(codes.find('[data-action="copy-codes"]').exists()).toBe(true)
    expect(codes.find('[data-action="download-codes"]').exists()).toBe(true)

    await codes.get('[data-action="continue"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.name).toBe('mfa')
    expect(wrapper.text()).toContain('Confirm that you saved the codes to continue.')

    await codes.get('input[name="saved"]').setValue(true)
    await codes.get('[data-action="continue"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.name).toBe('admin-traffic')
  })

  it('downloads the codes as a .txt file', async () => {
    backend({ enrolled: false, verified: false })
    const createObjectURL = vi.fn((_blob: Blob) => 'blob:codes')
    const revokeObjectURL = vi.fn()
    const original = { createObjectURL: URL.createObjectURL, revokeObjectURL: URL.revokeObjectURL }
    Object.assign(URL, { createObjectURL, revokeObjectURL })
    onTestFinished(() => void Object.assign(URL, original))
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    const { wrapper } = await mountMfa()
    await wrapper.get('input[name="code"]').setValue('123456')
    await wrapper.get('[data-testid="mfa-setup-form"]').trigger('submit')
    await flushPromises()
    await wrapper.get('[data-action="download-codes"]').trigger('click')
    expect(createObjectURL).toHaveBeenCalledTimes(1)
    const blob = createObjectURL.mock.calls[0]![0]
    const text = await new Promise<string>((resolve) => {
      const reader = new FileReader()
      reader.onload = () => resolve(String(reader.result))
      reader.readAsText(blob)
    })
    expect(text).toContain('aaaa-bbbb-0000')
    expect(text).toContain('ops@example.test')
    expect(click).toHaveBeenCalled()
    // The object URL is revoked on the next tick; wait for it so the stub is still in place.
    await new Promise((resolve) => setTimeout(resolve, 0))
    expect(revokeObjectURL).toHaveBeenCalledWith('blob:codes')
  })
})

describe('MFA verify (enrolled, not verified)', () => {
  beforeEach(() => vi.restoreAllMocks())

  it('verifies with an authenticator code and continues to the redirect target', async () => {
    const { calls } = backend({ enrolled: true, verified: false })
    const { wrapper, router } = await mountMfa('/mfa?redirect=/users%3Fq%3Dx')
    expect(calls.some((c) => c.path === '/api/v1/admin/mfa/enroll')).toBe(false)
    const input = wrapper.get('[data-testid="mfa-verify-form"] input[name="code"]')
    expect(input.attributes('inputmode')).toBe('numeric')
    expect(input.attributes('autocomplete')).toBe('one-time-code')
    await input.setValue('654321')
    await wrapper.get('[data-testid="mfa-verify-form"]').trigger('submit')
    await flushPromises()
    expect(calls.find((c) => c.path === '/api/v1/admin/mfa/verify')!.body).toEqual({ code: '654321' })
    expect(router.currentRoute.value.fullPath).toBe('/users?q=x')
  })

  it('verifies with a recovery code instead', async () => {
    const { calls } = backend({ enrolled: true, verified: false })
    const { wrapper, router } = await mountMfa()
    await wrapper.get('[data-action="toggle-recovery"]').trigger('click')
    await wrapper.get('input[name="recovery_code"]').setValue('  abcd-efgh-ijkl ')
    await wrapper.get('[data-testid="mfa-verify-form"]').trigger('submit')
    await flushPromises()
    expect(calls.find((c) => c.path === '/api/v1/admin/mfa/verify')!.body).toEqual({ recovery_code: 'abcd-efgh-ijkl' })
    expect(router.currentRoute.value.name).toBe('admin-traffic')
  })

  it('explains an invalid code inline', async () => {
    backend({ enrolled: true, verified: false }, (c) => (c.path === '/api/v1/admin/mfa/verify' ? apiError(422, 'invalid_code') : undefined))
    const { wrapper, router } = await mountMfa()
    await wrapper.get('input[name="code"]').setValue('000000')
    await wrapper.get('[data-testid="mfa-verify-form"]').trigger('submit')
    await flushPromises()
    expect(wrapper.get('[data-testid="mfa-field-error"]').text()).toContain('That code is not valid')
    expect(router.currentRoute.value.name).toBe('mfa')
  })

  it('explains an invalid recovery code inline', async () => {
    backend({ enrolled: true, verified: false }, (c) => (c.path === '/api/v1/admin/mfa/verify' ? apiError(422, 'invalid_code') : undefined))
    const { wrapper } = await mountMfa()
    await wrapper.get('[data-action="toggle-recovery"]').trigger('click')
    await wrapper.get('input[name="recovery_code"]').setValue('used-code')
    await wrapper.get('[data-testid="mfa-verify-form"]').trigger('submit')
    await flushPromises()
    expect(wrapper.get('[data-testid="mfa-field-error"]').text()).toContain('not valid or has already been used')
  })

  it('asks to wait after too many attempts (429)', async () => {
    backend({ enrolled: true, verified: false }, (c) => (c.path === '/api/v1/admin/mfa/verify' ? apiError(429, 'too_many_requests') : undefined))
    const { wrapper } = await mountMfa()
    await wrapper.get('input[name="code"]').setValue('111111')
    await wrapper.get('[data-testid="mfa-verify-form"]').trigger('submit')
    await flushPromises()
    expect(wrapper.get('[data-testid="mfa-field-error"]').text()).toBe('Too many attempts. Wait a few minutes and try again.')
  })

  it('rejects a malformed code without calling the API', async () => {
    const { calls } = backend({ enrolled: true, verified: false })
    const { wrapper } = await mountMfa()
    await wrapper.get('input[name="code"]').setValue('12ab')
    await wrapper.get('[data-testid="mfa-verify-form"]').trigger('submit')
    await flushPromises()
    expect(wrapper.get('[data-testid="mfa-field-error"]').text()).toContain('6 digits')
    expect(calls.some((c) => c.path === '/api/v1/admin/mfa/verify')).toBe(false)
  })
})

describe('MFA status', () => {
  beforeEach(() => vi.restoreAllMocks())

  it('continues straight away when the session is already verified', async () => {
    backend({ enrolled: true, verified: true })
    const { router } = await mountMfa('/mfa?redirect=/growth')
    await flushPromises()
    expect(router.currentRoute.value.name).toBe('admin-growth')
  })

  it('sends an account without an admin role to the no-access page', async () => {
    stubFetch((c) => (c.path === '/api/v1/admin/mfa/status' ? apiError(403, 'admin_required') : undefined))
    const { router } = await mountMfa()
    await flushPromises()
    expect(router.currentRoute.value.name).toBe('admin-no-access')
  })

  it('offers Retry when the status cannot be loaded', async () => {
    stubFetch(() => apiError(500, 'internal_error'))
    const { wrapper } = await mountMfa()
    expect(wrapper.find('[data-testid="mfa-error"]').exists()).toBe(true)
  })
})
