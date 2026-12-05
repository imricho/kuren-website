import { createRouter, createWebHistory, type RouteLocationNormalized } from 'vue-router'

import { adminRoutes, appGuard } from './adminRoutes'
import { isSameView } from './views'

/** Back/forward restores the saved position; a new page starts at the top (instantly). */
function scrollBehavior(to: RouteLocationNormalized, from: RouteLocationNormalized, saved: { left: number; top: number } | null) {
  if (saved) return saved
  if (to.hash) return { el: to.hash }
  if (isSameView(to, from)) return false
  return { top: 0 }
}

const router = createRouter({
  history: createWebHistory(),
  routes: adminRoutes({
    layout: () => import('@/layouts/AdminLayout.vue'),
    overview: () => import('@/pages/AdminOverviewPage.vue'),
    traffic: () => import('@/pages/AdminTrafficPage.vue'),
    growth: () => import('@/pages/AdminGrowthPage.vue'),
    events: () => import('@/pages/AdminEventsPage.vue'),
    directory: () => import('@/pages/AdminDirectoryPage.vue'),
    user: () => import('@/pages/AdminUserDetailPage.vue'),
    invitation: () => import('@/pages/AdminInvitationDetailPage.vue'),
    templates: () => import('@/pages/AdminTemplatesPage.vue'),
    operations: () => import('@/pages/AdminOperationsPage.vue'),
    planned: () => import('@/pages/AdminPlannedPage.vue'),
    access: () => import('@/pages/AdminAccessPage.vue'),
    security: () => import('@/pages/AdminSecurityPage.vue'),
    issue: () => import('@/pages/AdminAccessIssuePage.vue'),
    login: () => import('@/pages/LoginPage.vue'),
    mfa: () => import('@/pages/MfaPage.vue'),
    notFound: () => import('@/pages/NotFoundPage.vue'),
  }),
  scrollBehavior,
})

router.beforeEach(appGuard)

// Document titles and focus on route change: see composables/useRouteA11y (used in App.vue).

export default router
