import { afterEach, describe, expect, it } from 'vitest'

import { adminEn } from '@/locales/en/admin'
import { adminId } from '@/locales/id/admin'

import { useAppLocale } from './useAppLocale'

describe('useAppLocale', () => {
  const { t, setLocale, locale } = useAppLocale()
  afterEach(() => setLocale('en'))

  it('has the same keys in English and Indonesian', () => {
    expect(Object.keys(adminId).sort()).toEqual(Object.keys(adminEn).sort())
  })

  it('switches language, fills placeholders and remembers the choice', () => {
    expect(t('admSignedInAs', { email: 'a@example.test' })).toBe('Signed in as a@example.test')
    setLocale('id')
    expect(locale.value).toBe('id')
    expect(document.documentElement.lang).toBe('id')
    expect(t('admMfaVerify')).toBe('Verifikasi')
    expect(localStorage.getItem('temuvibe.admin.locale')).toBe('id')
  })
})
