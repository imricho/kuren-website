import { describe, expect, it } from 'vitest'

import { safeRedirect } from './redirect'

describe('safeRedirect', () => {
  it('allows in-app paths (normalised, keeping query and hash)', () => {
    expect(safeRedirect('/users/u1')).toBe('/users/u1')
    expect(safeRedirect('/traffic?from=2026-11-01&to=2026-11-30#top')).toBe('/traffic?from=2026-11-01&to=2026-11-30#top')
    // Still-encoded characters are just part of an in-app path.
    expect(safeRedirect('/%09/evil.example')).toBe('/%09/evil.example')
  })

  it.each([
    'https://evil.example',
    '//evil.example',
    'javascript:alert(1)',
    undefined,
    ['/x'],
    '/\\evil.example',
    '\\evil',
    '/\t/evil.example',
    decodeURIComponent('/%09/evil.example'),
    '/\n/evil.example',
    '/ /evil.example',
    '/\x00/evil',
  ])('falls back to the overview for %j', (value) => {
    expect(safeRedirect(value)).toBe('/')
  })

  it('uses the given fallback', () => {
    expect(safeRedirect('//evil', '/access')).toBe('/access')
  })
})
