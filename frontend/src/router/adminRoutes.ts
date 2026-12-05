/**
 * Platform admin routes (/admin/*), built from components passed in so the app router
 * (lazy chunks) and test routers (stubs) share the same paths, names and meta.
 *
 * Every admin route needs a signed-in user (`requiresAuth`) and an admin role (`admin`,
 * checked by `adminGuard` via GET /admin/me). `adminAnyOf` is the permission a page needs;
 * the layout shows a "your role does not include this" state when it is missing.
 */
import type { RouteComponent, RouteLocationNormalized, RouteLocationRaw, RouteRecordRaw } from 'vue-router'

import { useAdminStore } from '@/stores/admin'
import { useAuthStore } from '@/stores/auth'

type Component = RouteComponent | (() => Promise<RouteComponent | { default: RouteComponent }>)

export interface AdminPages {
  layout: Component
  overview: Component
  traffic: Component
  growth: Component
  events: Component
  directory: Component
  user: Component
  invitation: Component
  templates: Component
  operations: Component
  planned: Component
  access: Component
  issue: Component
}

export function adminRoutes(c: AdminPages): RouteRecordRaw[] {
  return [
    {
      path: '/admin',
      component: c.layout,
      meta: { requiresAuth: true, admin: true },
      children: [
        { path: '', name: 'admin-overview', component: c.overview, meta: { titleKey: 'admTitleOverview', adminAnyOf: ['metrics:read'] } },
        { path: 'traffic', name: 'admin-traffic', component: c.traffic, meta: { titleKey: 'admTitleTraffic', adminAnyOf: ['metrics:read'] } },
        { path: 'growth', name: 'admin-growth', component: c.growth, meta: { titleKey: 'admTitleGrowth', adminAnyOf: ['metrics:read'] } },
        { path: 'events', name: 'admin-events', component: c.events, meta: { titleKey: 'admTitleEvents', adminAnyOf: ['metrics:read'] } },
        { path: 'users', name: 'admin-users', component: c.directory, props: { tab: 'users' }, meta: { titleKey: 'admTitleUsers', adminAnyOf: ['users:read'] } },
        { path: 'users/:id', name: 'admin-user', component: c.user, props: true, meta: { titleKey: 'admTitleUser', adminAnyOf: ['users:read'] } },
        {
          path: 'invitations',
          name: 'admin-invitations',
          component: c.directory,
          props: { tab: 'invitations' },
          meta: { titleKey: 'admTitleUsers', adminAnyOf: ['invitations:read'] },
        },
        { path: 'invitations/:id', name: 'admin-invitation', component: c.invitation, props: true, meta: { titleKey: 'admTitleInvitation', adminAnyOf: ['invitations:read'] } },
        { path: 'templates', name: 'admin-templates', component: c.templates, meta: { titleKey: 'admTitleTemplates', adminAnyOf: ['metrics:read'] } },
        { path: 'operations', name: 'admin-operations', component: c.operations, meta: { titleKey: 'admTitleOperations', adminAnyOf: ['operations:read'] } },
        { path: 'support', name: 'admin-support', component: c.planned, props: { kind: 'support' }, meta: { titleKey: 'admTitleSupport' } },
        { path: 'revenue', name: 'admin-revenue', component: c.planned, props: { kind: 'revenue' }, meta: { titleKey: 'admTitleRevenue' } },
        { path: 'access', name: 'admin-access', component: c.access, meta: { titleKey: 'admTitleAccess', adminAnyOf: ['access:read', 'access:manage'] } },
      ],
    },
    // Outside the admin layout (no admin nav): the caller is not (or no longer) an admin.
    { path: '/admin/no-access', name: 'admin-no-access', component: c.issue, props: { reason: 'no_access' }, meta: { requiresAuth: true, titleKey: 'admTitleNoAccess' } },
    { path: '/admin/reauth', name: 'admin-reauth', component: c.issue, props: { reason: 'reauth' }, meta: { requiresAuth: true, titleKey: 'admTitleReauth' } },
  ]
}

/**
 * Global-guard step for `meta.admin` routes (runs after the sign-in check).
 * Unknown errors (server down) let the navigation through: the layout shows a Retry state.
 */
export async function adminGuard(to: RouteLocationNormalized): Promise<RouteLocationRaw | undefined> {
  const admin = useAdminStore()
  const auth = useAuthStore()
  // A different person signed in during this app session: never reuse their admin identity.
  if (admin.me && auth.user && admin.me.user.id !== auth.user.id) admin.reset()
  await admin.ensureLoaded()
  switch (admin.status) {
    case 'no_access':
      return { name: 'admin-no-access' }
    case 'reauth':
      return { name: 'admin-reauth', query: { redirect: to.fullPath } }
    case 'signed_out':
      // The server no longer knows this session: drop the stale client state, then sign in.
      auth.user = null
      admin.reset()
      return { name: 'login', query: { redirect: to.fullPath } }
    default:
      return undefined
  }
}

/** Future admin.temuvibe.com: the bare host opens the admin workspace. */
export function isAdminHost(hostname: string = typeof window !== 'undefined' ? window.location.hostname : ''): boolean {
  return hostname.startsWith('admin.')
}
