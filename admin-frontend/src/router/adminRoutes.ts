/**
 * Route table of the admin app, built from components passed in so the app router (lazy chunks)
 * and test routers (stubs) share the same paths, names, meta and guards.
 *
 * Workspace pages need a signed-in user (`requiresAuth`) and an admin identity (`admin`, checked by
 * `adminGuard` via GET /admin/me, which also enforces the session's two-factor check).
 * `adminAnyOf` is the permission a page needs; the layout shows "your role does not include this"
 * when it is missing. The server enforces everything; this only reflects it.
 */
import type { RouteComponent, RouteLocationNormalized, RouteLocationRaw, RouteRecordRaw } from 'vue-router'

import type { AdminPermission } from '@/api/admin'
import type { AppMessageKey } from '@/composables/useAppLocale'
import { useAdminStore } from '@/stores/admin'
import { useAuthStore } from '@/stores/auth'

import { safeRedirect } from './redirect'

declare module 'vue-router' {
  interface RouteMeta {
    /** Page requires a signed-in user. */
    requiresAuth?: boolean
    /** Page is only for signed-out visitors (sign in). */
    guestOnly?: boolean
    /** Page name for the document title, translated with t(). */
    titleKey?: AppMessageKey
    /** Workspace page: needs an admin role and a two-factor-verified session (GET /admin/me). */
    admin?: boolean
    /** Admin permissions, any of which lets the caller use the page (server enforces). */
    adminAnyOf?: readonly AdminPermission[]
  }
}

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
  security: Component
  issue: Component
  login: Component
  mfa: Component
  notFound: Component
}

export function adminRoutes(c: AdminPages): RouteRecordRaw[] {
  return [
    {
      path: '/',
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
        // Every admin: the caller's own two-factor settings (recovery codes).
        { path: 'security', name: 'admin-security', component: c.security, meta: { titleKey: 'admTitleSecurity' } },
      ],
    },
    { path: '/login', name: 'login', component: c.login, meta: { guestOnly: true, titleKey: 'admTitleLogin' } },
    // Set up or verify the session's two-factor check (needs a session, not an admin identity yet).
    { path: '/mfa', name: 'mfa', component: c.mfa, meta: { requiresAuth: true, titleKey: 'admTitleMfa' } },
    // Outside the workspace layout (no admin nav): the caller is not (or no longer) an admin.
    { path: '/no-access', name: 'admin-no-access', component: c.issue, props: { reason: 'no_access' }, meta: { requiresAuth: true, titleKey: 'admTitleNoAccess' } },
    { path: '/reauth', name: 'admin-reauth', component: c.issue, props: { reason: 'reauth' }, meta: { requiresAuth: true, titleKey: 'admTitleReauth' } },
    { path: '/:pathMatch(.*)*', name: 'not-found', component: c.notFound, meta: { titleKey: 'admTitleNotFound' } },
  ]
}

/** Where to go after sign-in / the two-factor check: an in-app path, never back to those pages. */
export function afterAuthTarget(value: unknown): string {
  const target = safeRedirect(value, '/')
  return /^\/(login|mfa)(?:[/?#]|$)/.test(target) ? '/' : target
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
    case 'mfa':
      return { name: 'mfa', query: { redirect: to.fullPath } }
    case 'signed_out':
      // The server no longer knows this session: drop the stale client state, then sign in.
      auth.user = null
      admin.reset()
      return { name: 'login', query: { redirect: to.fullPath } }
    default:
      return undefined
  }
}

/** The app's global navigation guard (sign-in, signed-out-only pages, then the admin step). */
export async function appGuard(to: RouteLocationNormalized): Promise<RouteLocationRaw | undefined> {
  const auth = useAuthStore()
  await auth.ensureLoaded()
  if (to.meta.requiresAuth && !auth.isAuthenticated) {
    return to.fullPath === '/' ? { name: 'login' } : { name: 'login', query: { redirect: to.fullPath } }
  }
  if (to.meta.guestOnly && auth.isAuthenticated) return afterAuthTarget(to.query.redirect)
  if (to.meta.admin) return adminGuard(to)
  return undefined
}
