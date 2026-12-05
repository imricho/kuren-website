/**
 * UI language for the admin app (English / Indonesian), persisted in this origin's
 * localStorage. Message tables live in locales/{en,id}/admin.ts with type-checked identical keys.
 */
import { ref } from 'vue'

import { adminEn, type AdminMessageKey } from '@/locales/en/admin'
import { adminId } from '@/locales/id/admin'

export type AppLocale = 'en' | 'id'
export type AppMessageKey = AdminMessageKey

const messages: Record<AppLocale, Record<AppMessageKey, string>> = { en: adminEn, id: adminId }

const STORAGE_KEY = 'temuvibe.admin.locale'
const initialLocale: AppLocale = (() => {
  try {
    const saved = localStorage.getItem(STORAGE_KEY)
    return saved === 'id' || saved === 'en' ? saved : 'en'
  } catch {
    return 'en'
  }
})()
const currentLocale = ref<AppLocale>(initialLocale)

if (typeof document !== 'undefined') document.documentElement.lang = currentLocale.value

export function useAppLocale() {
  function setLocale(locale: AppLocale) {
    currentLocale.value = locale
    if (typeof document !== 'undefined') document.documentElement.lang = locale
    try {
      localStorage.setItem(STORAGE_KEY, locale)
    } catch {
      // Keep the current session preference if storage is unavailable.
    }
  }

  function t(key: AppMessageKey, vars: Record<string, string | number> = {}): string {
    let message: string = messages[currentLocale.value][key]
    for (const [name, value] of Object.entries(vars)) message = message.split(`{${name}}`).join(String(value))
    return message
  }

  return { locale: currentLocale, setLocale, t }
}
