import { enableAutoUnmount, flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { apiError, mountAdmin, stubFetch } from '@/test/adminTestUtils'

import LoginPage from './LoginPage.vue'

enableAutoUnmount(afterEach)

const USER = { id: 'admin-1', email: 'ops@example.test', full_name: 'Ops Person', created_at: '2026-01-01' }

async function fill(wrapper: Awaited<ReturnType<typeof mountAdmin>>['wrapper'], email: string, password: string) {
  await wrapper.get('input[name="email"]').setValue(email)
  await wrapper.get('input[name="password"]').setValue(password)
  await wrapper.get('[data-testid="login-form"]').trigger('submit')
  await flushPromises()
}

describe('Admin sign-in', () => {
  beforeEach(() => vi.restoreAllMocks())

  it('shows one generic message when the credentials are wrong and clears the password', async () => {
    stubFetch((c) => (c.path === '/api/v1/auth/login' ? apiError(401, 'invalid_credentials') : undefined))
    const { wrapper, router } = await mountAdmin('/login', { pages: { login: LoginPage } })
    await fill(wrapper, 'ops@example.test', 'wrong-password')
    expect(wrapper.get('[data-testid="login-error"]').text()).toBe('We could not sign you in with that email and password.')
    expect(wrapper.get('input[name="email"]').attributes('aria-invalid')).toBe('true')
    expect((wrapper.get('input[name="password"]').element as HTMLInputElement).value).toBe('')
    expect(router.currentRoute.value.name).toBe('login')
  })

  it('does not call the API with an empty form', async () => {
    const { calls } = stubFetch(() => undefined)
    const { wrapper } = await mountAdmin('/login', { pages: { login: LoginPage } })
    await fill(wrapper, '', '')
    expect(wrapper.get('[data-testid="login-error"]').text()).toBe('Enter your email and password.')
    expect(calls).toHaveLength(0)
  })

  it('signs in and continues to the two-factor step with the redirect target', async () => {
    const { calls } = stubFetch((c) => (c.path === '/api/v1/auth/login' ? { body: USER } : undefined))
    const { wrapper, router } = await mountAdmin('/login?redirect=/users%3Fq%3Ddewi', { pages: { login: LoginPage } })
    await fill(wrapper, ' ops@example.test ', 'correct horse')
    const login = calls.find((c) => c.path === '/api/v1/auth/login')!
    expect(login.method).toBe('POST')
    expect(login.body).toEqual({ email: 'ops@example.test', password: 'correct horse' })
    expect(router.currentRoute.value.name).toBe('mfa')
    expect(router.currentRoute.value.query.redirect).toBe('/users?q=dewi')
  })

  it('ignores an off-site redirect target', async () => {
    stubFetch((c) => (c.path === '/api/v1/auth/login' ? { body: USER } : undefined))
    const { wrapper, router } = await mountAdmin('/login?redirect=//evil.example', { pages: { login: LoginPage } })
    await fill(wrapper, 'ops@example.test', 'pw')
    expect(router.currentRoute.value.query.redirect).toBe('/')
  })
})
