import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { cleanSlug, PAGEVIEW_ENDPOINT, referrerHost, resetPageviewState, trackPageview } from './pageviewBeacon'

/** A minimal Document double whose visibility we control. */
function fakeDocument(opts: { visibility?: DocumentVisibilityState; referrer?: string; prerendering?: boolean } = {}) {
  const listeners = new Map<string, Set<() => void>>()
  const doc = {
    visibilityState: opts.visibility ?? 'visible',
    prerendering: opts.prerendering ?? false,
    referrer: opts.referrer ?? '',
    location: { hostname: 'temuvibe.test' },
    addEventListener: (type: string, fn: () => void) => {
      if (!listeners.has(type)) listeners.set(type, new Set())
      listeners.get(type)!.add(fn)
    },
    removeEventListener: (type: string, fn: () => void) => listeners.get(type)?.delete(fn),
    dispatch(type: string) {
      for (const fn of [...(listeners.get(type) ?? [])]) fn()
    },
    listenerCount: (type: string) => listeners.get(type)?.size ?? 0,
  }
  return doc
}
type FakeDoc = ReturnType<typeof fakeDocument>
const asDoc = (d: FakeDoc) => d as unknown as Document

function fakeFetch() {
  return vi.fn<typeof fetch>().mockResolvedValue(new Response(null, { status: 204 }))
}
const bodyOf = (spy: ReturnType<typeof fakeFetch>, i = 0) => JSON.parse(String(spy.mock.calls[i]![1]!.body)) as Record<string, unknown>

describe('page-view beacon', () => {
  beforeEach(() => resetPageviewState())
  afterEach(() => vi.restoreAllMocks())

  it('sends exactly once with keepalive, no credentials and a JSON body', () => {
    const doc = fakeDocument({ referrer: 'https://www.google.com/search?q=temuvibe+wedding' })
    const send = fakeFetch()
    trackPageview('home', {}, { enabled: true, fetch: send, document: asDoc(doc) })
    doc.dispatch('visibilitychange')
    expect(send).toHaveBeenCalledTimes(1)
    const [url, init] = send.mock.calls[0]!
    expect(url).toBe(PAGEVIEW_ENDPOINT)
    expect(init).toMatchObject({ method: 'POST', keepalive: true, credentials: 'omit', headers: { 'Content-Type': 'application/json' } })
    expect(bodyOf(send)).toEqual({ surface: 'home', referrer_host: 'www.google.com' })
  })

  it('sends only the referrer host name, never its path or query', () => {
    const doc = fakeDocument({ referrer: 'https://wa.me/path/secret?to=Budi#frag' })
    const send = fakeFetch()
    trackPageview('gallery', {}, { enabled: true, fetch: send, document: asDoc(doc) })
    const raw = String(send.mock.calls[0]![1]!.body)
    expect(bodyOf(send).referrer_host).toBe('wa.me')
    expect(raw).not.toMatch(/secret|Budi|\?|#|path/)
  })

  it('sends the invitation slug only — no query string or guest name', () => {
    const doc = fakeDocument()
    const send = fakeFetch()
    trackPageview('invitation', { slug: 'dewi-and-raka?to=Bapak%20Budi' }, { enabled: true, fetch: send, document: asDoc(doc) })
    const raw = String(send.mock.calls[0]![1]!.body)
    expect(bodyOf(send)).toEqual({ surface: 'invitation', slug: 'dewi-and-raka' })
    expect(raw).not.toMatch(/to=|Budi|\?/)
  })

  it('omits referrer_host when there is no usable referrer', () => {
    const send = fakeFetch()
    trackPageview('home', {}, { enabled: true, fetch: send, document: asDoc(fakeDocument({ referrer: 'android-app://com.whatsapp/' })) })
    expect(bodyOf(send)).toEqual({ surface: 'home' })
  })

  it('reports later in-app page views as internal (own host), not the original referrer', () => {
    const send = fakeFetch()
    const doc = fakeDocument({ referrer: 'https://www.instagram.com/' })
    trackPageview('home', {}, { enabled: true, fetch: send, document: asDoc(doc) })
    trackPageview('gallery', {}, { enabled: true, fetch: send, document: asDoc(doc) })
    expect(bodyOf(send, 0).referrer_host).toBe('www.instagram.com')
    expect(bodyOf(send, 1).referrer_host).toBe('temuvibe.test')
  })

  it('waits until the page is visible (hidden or prerendered)', () => {
    const doc = fakeDocument({ visibility: 'hidden' })
    const send = fakeFetch()
    trackPageview('template_preview', {}, { enabled: true, fetch: send, document: asDoc(doc) })
    expect(send).not.toHaveBeenCalled()
    doc.dispatch('visibilitychange') // still hidden
    expect(send).not.toHaveBeenCalled()
    doc.visibilityState = 'visible'
    doc.dispatch('visibilitychange')
    doc.dispatch('visibilitychange')
    expect(send).toHaveBeenCalledTimes(1)
    expect(doc.listenerCount('visibilitychange')).toBe(0)

    const pre = fakeDocument({ prerendering: true })
    const send2 = fakeFetch()
    trackPageview('home', {}, { enabled: true, fetch: send2, document: asDoc(pre) })
    expect(send2).not.toHaveBeenCalled()
    pre.prerendering = false
    pre.dispatch('prerenderingchange')
    expect(send2).toHaveBeenCalledTimes(1)
  })

  it('sends nothing if cancelled (unmounted) before becoming visible', () => {
    const doc = fakeDocument({ visibility: 'hidden' })
    const send = fakeFetch()
    const cancel = trackPageview('home', {}, { enabled: true, fetch: send, document: asDoc(doc) })
    cancel()
    doc.visibilityState = 'visible'
    doc.dispatch('visibilitychange')
    expect(send).not.toHaveBeenCalled()
  })

  it('swallows network errors and synchronous throws', async () => {
    const rejecting = vi.fn<typeof fetch>().mockRejectedValue(new TypeError('offline'))
    expect(() => trackPageview('home', {}, { enabled: true, fetch: rejecting, document: asDoc(fakeDocument()) })).not.toThrow()
    const throwing = vi.fn<typeof fetch>().mockImplementation(() => {
      throw new Error('boom')
    })
    expect(() => trackPageview('home', {}, { enabled: true, fetch: throwing, document: asDoc(fakeDocument()) })).not.toThrow()
    await Promise.resolve()
  })

  it('is a no-op under vitest by default, so page specs never send it', () => {
    const spy = vi.spyOn(globalThis, 'fetch')
    trackPageview('home')
    expect(spy).not.toHaveBeenCalled()
  })

  it('parses referrers and slugs defensively', () => {
    expect(referrerHost('http://example.com:8080/a?b=c')).toBe('example.com')
    expect(referrerHost('not a url')).toBeUndefined()
    expect(referrerHost('')).toBeUndefined()
    expect(cleanSlug('abc#to=Budi')).toBe('abc')
    expect(cleanSlug('../etc')).toBeUndefined()
    expect(cleanSlug(42)).toBeUndefined()
  })
})
