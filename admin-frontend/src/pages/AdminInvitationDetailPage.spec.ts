import { enableAutoUnmount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { AdminInvitationDetail } from '@/api/admin'
import { mountAdmin, stubFetch } from '@/test/adminTestUtils'

import AdminInvitationDetailPage from './AdminInvitationDetailPage.vue'

enableAutoUnmount(afterEach)

const detail = (checkedIn: number | null): AdminInvitationDetail => ({
  id: 'i1', title: 'Dewi & Raka', category: 'wedding', variant: 'wedding_reception', status: 'published', slug: 'dewi-raka',
  theme_id: 'international', locale: 'id', timezone: 'Asia/Jakarta',
  owner: { id: 'u1', email: 'dewi@example.test', full_name: 'Dewi' },
  created_at: '2026-11-01T00:00:00Z', updated_at: '2026-11-02T00:00:00Z', published_at: '2026-11-02T00:00:00Z',
  has_unpublished_changes: false, revision: 3, published_revision: 3, sessions: [],
  rsvp: { responses: 12, attending: 10, declined: 2, expected_people: 25, checked_in_people: checkedIn },
  assets: { count: 4, bytes: 2_500_000 },
})

describe('Invitation detail', () => {
  beforeEach(() => vi.restoreAllMocks())

  it('shows a dash (never 0) when check-in is not supported', async () => {
    stubFetch((c) => (c.path === '/api/v1/admin/invitations/i1' ? { body: detail(null) } : undefined))
    const { wrapper } = await mountAdmin('/invitations/i1', { pages: { invitation: AdminInvitationDetailPage } })
    expect(wrapper.get('[data-testid="checked-in"]').text()).toBe('—')
    expect(wrapper.text()).toContain('Editorial Ivory')
    expect(wrapper.text()).toContain('Wedding Reception')
  })

  it('shows the check-in count when supported', async () => {
    stubFetch((c) => (c.path === '/api/v1/admin/invitations/i1' ? { body: detail(7) } : undefined))
    const { wrapper } = await mountAdmin('/invitations/i1', { pages: { invitation: AdminInvitationDetailPage } })
    expect(wrapper.get('[data-testid="checked-in"]').text()).toBe('7')
  })
})
