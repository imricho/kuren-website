/**
 * Admin navigation and the permission each page needs (mirrors the contract's role table).
 * The server enforces every permission; the UI hides what the caller cannot use.
 */
import type { AdminPermission } from '@/api/admin'
import type { AppMessageKey } from '@/composables/useAppLocale'

export interface AdminNavItem {
  /** Route name the item links to. */
  name: string
  label: AppMessageKey
  group: 'insights' | 'management'
  /** Any of these permissions shows the item; empty = every admin. */
  anyOf: readonly AdminPermission[]
  /** Other route names that keep this item highlighted (detail pages, sibling tabs). */
  alsoActive?: readonly string[]
  icon: string
}

export const ADMIN_NAV: readonly AdminNavItem[] = [
  { name: 'admin-overview', label: 'admNavOverview', group: 'insights', anyOf: ['metrics:read'], icon: 'M3 3h8v8H3Zm10 0h8v5h-8ZM13 10h8v11h-8ZM3 13h8v8H3Z' },
  { name: 'admin-traffic', label: 'admNavTraffic', group: 'insights', anyOf: ['metrics:read'], icon: 'M4 20V10m6 10V4m6 16v-7m5 7H3' },
  { name: 'admin-growth', label: 'admNavGrowth', group: 'insights', anyOf: ['metrics:read'], icon: 'm3 17 6-6 4 4 8-8m0 0h-5m5 0v5' },
  { name: 'admin-events', label: 'admNavEvents', group: 'insights', anyOf: ['metrics:read'], icon: 'M4 5h16v16H4ZM8 3v4m8-4v4M4 10h16' },
  {
    name: 'admin-users',
    label: 'admNavUsers',
    group: 'management',
    anyOf: ['users:read', 'invitations:read'],
    alsoActive: ['admin-user', 'admin-invitations', 'admin-invitation'],
    icon: 'M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm-7 10v-1a6 6 0 0 1 12 0v1m3-10a3 3 0 1 0 0-6m2 16v-1a5 5 0 0 0-3-4.6',
  },
  { name: 'admin-templates', label: 'admNavTemplates', group: 'management', anyOf: ['metrics:read'], icon: 'M3 3h18v6H3Zm0 9h7v9H3Zm10 0h8v9h-8Z' },
  { name: 'admin-operations', label: 'admNavOperations', group: 'management', anyOf: ['operations:read'], icon: 'M3 12h4l3-8 4 16 3-8h4' },
  { name: 'admin-support', label: 'admNavSupport', group: 'management', anyOf: [], icon: 'M4 5h16v11H9l-5 4Z' },
  { name: 'admin-revenue', label: 'admNavRevenue', group: 'management', anyOf: [], icon: 'M3 7h18v12H3ZM3 11h18M7 15h3' },
  { name: 'admin-access', label: 'admNavAccess', group: 'management', anyOf: ['access:read', 'access:manage'], icon: 'M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6Zm-3 9 2 2 4-4' },
]

export function hasAny(permissions: readonly string[], anyOf: readonly AdminPermission[] | undefined): boolean {
  return !anyOf || anyOf.length === 0 || anyOf.some((p) => permissions.includes(p))
}

export function visibleNav(permissions: readonly string[]): AdminNavItem[] {
  return ADMIN_NAV.filter((item) => hasAny(permissions, item.anyOf))
}

