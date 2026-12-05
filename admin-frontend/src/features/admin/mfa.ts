/**
 * Two-factor (TOTP) helpers for the MFA screens. See docs/admin/api-contract.md
 * "Two-factor authentication".
 */
import { ApiError } from '@/api/http'
import type { AppMessageKey } from '@/composables/useAppLocale'

/**
 * The server's QR <svg> as an <img> source. Using a data URL (instead of v-html) means the
 * markup is rendered as an inert image: no scripts, no event handlers, no access to the page.
 */
export function qrImageSrc(svg: string): string {
  return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`
}

/** "JBSWY3DPEHPK3PXP" → "JBSW Y3DP EHPK 3PXP" (easier to type into an authenticator app). */
export function groupSecret(secret: string): string {
  return (secret.replace(/\s+/g, '').match(/.{1,4}/g) ?? []).join(' ')
}

/** A 6-digit authenticator code with spaces removed, or null when it is not 6 digits. */
export function normalizeTotp(value: string): string | null {
  const code = value.replace(/[\s-]+/g, '')
  return /^\d{6}$/.test(code) ? code : null
}

/** A recovery code as typed (trimmed), or null when empty. */
export function normalizeRecoveryCode(value: string): string | null {
  const code = value.trim()
  return code ? code : null
}

/** Message key for a failed code check (confirm / verify / regenerate). */
export function codeErrorKey(err: unknown, kind: 'code' | 'recovery' = 'code'): AppMessageKey {
  if (err instanceof ApiError) {
    if (err.status === 429) return 'admMfaRateLimited'
    if (err.status === 422) return kind === 'recovery' ? 'admMfaInvalidRecovery' : 'admMfaInvalidCode'
    if (err.isNetworkError) return 'admLoadErrorNetwork'
  }
  return 'admMfaFailed'
}

/** Plain-text file body for "Download .txt". */
export function recoveryCodesText(codes: readonly string[], title: string, note: string): string {
  return [title, note, '', ...codes, ''].join('\n')
}

/** Save `text` as a file via a temporary object URL. Returns false when the browser cannot. */
export function downloadText(filename: string, text: string): boolean {
  if (typeof URL === 'undefined' || typeof URL.createObjectURL !== 'function') return false
  const url = URL.createObjectURL(new Blob([text], { type: 'text/plain;charset=utf-8' }))
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.rel = 'noopener'
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 0)
  return true
}

/** Copy text to the clipboard. Returns false when the browser refuses. */
export async function copyText(text: string): Promise<boolean> {
  try {
    if (!navigator.clipboard?.writeText) return false
    await navigator.clipboard.writeText(text)
    return true
  } catch {
    return false
  }
}
