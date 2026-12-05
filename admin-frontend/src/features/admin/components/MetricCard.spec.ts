import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'

import type { Metric } from '@/api/admin'
import { useAppLocale } from '@/composables/useAppLocale'

import MetricCard from './MetricCard.vue'

const { setLocale } = useAppLocale()
afterEach(() => setLocale('en'))

const metric = (m: Partial<Metric>): Metric => ({ key: 'site_page_views', kind: 'period', status: 'ok', value: 1234, unit: 'views', ...m })

describe('MetricCard', () => {
  it('shows an ok value with kind, unit and an honest definition', () => {
    const w = mount(MetricCard, { props: { metric: metric({}) } })
    expect(w.get('[data-testid="metric-value"]').text()).toContain('1,234')
    expect(w.text()).toContain('Period total')
    expect(w.text()).toContain('page views')
    expect(w.text()).toContain('Page views are not people')
    expect(w.find('[data-testid="metric-unavailable"]').exists()).toBe(false)
  })

  it('formats with the current locale', () => {
    setLocale('id')
    const w = mount(MetricCard, { props: { metric: metric({ value: 1234567, kind: 'snapshot', key: 'published_now', unit: 'invitations' }) } })
    expect(w.get('[data-testid="metric-value"]').text()).toContain('1.234.567')
    expect(w.text()).toContain('Kondisi saat ini')
  })

  it('states why a metric is unavailable and never shows a number', () => {
    const w = mount(MetricCard, {
      props: {
        metric: metric({ status: 'unavailable', value: null, reason: 'not_tracked_before', since: '2026-12-04T17:30:00Z' }),
        timezone: 'Asia/Jakarta',
      },
    })
    expect(w.find('[data-testid="metric-value"]').exists()).toBe(false)
    const box = w.get('[data-testid="metric-unavailable"]').text()
    expect(box).toContain('Unavailable')
    // 17:30 UTC on 4 Dec is 5 Dec in Jakarta.
    expect(box).toContain('Tracking started 5 Dec 2026')
    expect(box).toContain('Choose a period starting on or after 5 Dec 2026')
    expect(w.text()).not.toMatch(/\b0\b/)
  })

  it('never renders 0 for unavailable, even if the server sent a value', () => {
    const w = mount(MetricCard, { props: { metric: metric({ key: 'guest_nonresponse', status: 'unavailable', value: 0, unit: 'people', reason: 'not_supported' }) } })
    expect(w.find('[data-testid="metric-value"]').exists()).toBe(false)
    expect(w.text()).toContain('Not supported by the product')
    expect(w.text()).toContain('no guest list')
    expect(w.text()).not.toMatch(/\b0\b/)
  })

  it.each([
    ['not_monitored', 'Not monitored'],
    ['not_tracked', 'Not tracked'],
    ['not_permitted', 'Your role does not include this'],
  ] as const)('explains %s', (reason, text) => {
    const w = mount(MetricCard, { props: { metric: metric({ status: 'unavailable', value: null, reason }) } })
    expect(w.text()).toContain(text)
  })

  it('shows a partial value with an "observation still open" note', () => {
    const w = mount(MetricCard, { props: { metric: metric({ key: 'first_time_publishers', kind: 'cohort', status: 'partial', value: 12, unit: 'users', reason: 'observation_open' }) } })
    expect(w.get('[data-testid="metric-value"]').text()).toContain('12')
    expect(w.get('[data-testid="metric-partial"]').text()).toContain('Observation still open')
    expect(w.text()).toContain('Cohort')
  })

  it('renders bytes human-readably', () => {
    const w = mount(MetricCard, { props: { metric: metric({ key: 'db', unit: 'bytes', value: 1_500_000_000, kind: 'snapshot' }) } })
    expect(w.get('[data-testid="metric-value"]').text()).toMatch(/1\.5\s?GB/)
  })
})
