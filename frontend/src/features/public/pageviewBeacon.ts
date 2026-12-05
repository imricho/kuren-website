/**
 * First-party page-view beacon for public pages (POST /api/v1/public/pageviews).
 *
 * - Sent once per page view, only after the page is actually visible (waits for
 *   `visibilitychange` / `prerenderingchange` when hidden or prerendered).
 * - Body: `{ surface, slug?, referrer_host? }`. `referrer_host` is ONLY the referring
 *   site's host name (never its path or query); in-app navigations report our own host.
 *   No query string, guest name (`?to=` / `#to=`), cookie or identifier is ever sent.
 * - `credentials: 'omit'`, `keepalive`, and every error is swallowed.
 * - Disabled under vitest unless a test passes `enabled: true`, so specs never send it.
 */
import { onBeforeUnmount, onMounted } from 'vue'

export type PageviewSurface = 'home' | 'gallery' | 'template_preview' | 'invitation'

export const PAGEVIEW_ENDPOINT = '/api/v1/public/pageviews'

export interface BeaconEnv {
  enabled?: boolean
  fetch?: typeof fetch
  document?: Document
}

/** Host name of a referrer URL (http/https only), or undefined. */
export function referrerHost(referrer: string | null | undefined): string | undefined {
  if (!referrer) return undefined
  try {
    const url = new URL(referrer)
    if (url.protocol !== 'http:' && url.protocol !== 'https:') return undefined
    return url.hostname || undefined
  } catch {
    return undefined
  }
}

/** A route slug, cut at any `?`/`#` defensively; only plain slug characters are kept. */
export function cleanSlug(slug: unknown): string | undefined {
  if (typeof slug !== 'string') return undefined
  const s = slug.split(/[?#]/)[0]!.trim()
  return /^[A-Za-z0-9][A-Za-z0-9_-]{0,199}$/.test(s) ? s : undefined
}

/** The first beacon of the document uses document.referrer; later SPA navigations are internal. */
let firstViewSent = false

/** Test hook: forget that a beacon was already sent in this document. */
export function resetPageviewState() {
  firstViewSent = false
}

const isTestRun = () => import.meta.env.MODE === 'test'

function isHidden(doc: Document): boolean {
  return doc.visibilityState !== 'visible' || (doc as Document & { prerendering?: boolean }).prerendering === true
}

/**
 * Schedule one page-view beacon. Returns a cancel function (call it on unmount): if the page
 * never became visible, nothing is sent.
 */
export function trackPageview(surface: PageviewSurface, options: { slug?: unknown } = {}, env: BeaconEnv = {}): () => void {
  const enabled = env.enabled ?? !isTestRun()
  const doc = env.document ?? (typeof document !== 'undefined' ? document : undefined)
  const send = env.fetch ?? (typeof fetch !== 'undefined' ? fetch.bind(globalThis) : undefined)
  if (!enabled || !doc || !send) return () => {}

  let done = false
  const fire = () => {
    if (done || isHidden(doc)) return
    done = true
    cleanup()
    const body: { surface: PageviewSurface; slug?: string; referrer_host?: string } = { surface }
    const slug = cleanSlug(options.slug)
    if (slug) body.slug = slug
    const host = firstViewSent ? doc.location?.hostname || undefined : referrerHost(doc.referrer)
    firstViewSent = true
    if (host) body.referrer_host = host
    try {
      void Promise.resolve(
        send(PAGEVIEW_ENDPOINT, {
          method: 'POST',
          keepalive: true,
          credentials: 'omit',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body),
        }),
      ).catch(() => {})
    } catch {
      // Never let analytics break the page.
    }
  }
  const cleanup = () => {
    doc.removeEventListener('visibilitychange', fire)
    doc.removeEventListener('prerenderingchange', fire)
  }

  if (isHidden(doc)) {
    doc.addEventListener('visibilitychange', fire)
    doc.addEventListener('prerenderingchange', fire)
  } else {
    fire()
  }
  return () => {
    done = true
    cleanup()
  }
}

/** Use in a public page's setup: one beacon per mount, cancelled on unmount if never visible. */
export function usePageviewBeacon(surface: PageviewSurface, slug?: () => unknown) {
  let cancel: (() => void) | undefined
  onMounted(() => {
    cancel = trackPageview(surface, { slug: slug?.() })
  })
  onBeforeUnmount(() => cancel?.())
}
