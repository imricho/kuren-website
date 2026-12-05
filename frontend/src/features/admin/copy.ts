/**
 * Maps stable API keys (metric keys, units, reasons, breakdown keys) to translated copy.
 * Unknown keys fall back to a humanized key, so a new server metric still renders honestly.
 */
import type { AdminRole, Metric, MetricKind, MetricUnit, UnavailableReason } from '@/api/admin'
import type { AppLocale, AppMessageKey } from '@/composables/useAppLocale'
import { CATEGORIES, VARIANTS } from '@/features/invitation/registry'
import { getTemplate } from '@/features/themes/core/registry'

import { formatBytes, formatInstantDate, formatNumber, humanizeKey } from './format'

type T = (key: AppMessageKey, vars?: Record<string, string | number>) => string

export const METRIC_COPY: Record<string, { label: AppMessageKey; def?: AppMessageKey }> = {
  new_accounts: { label: 'admMetricNewAccounts', def: 'admDefNewAccounts' },
  new_invitations: { label: 'admMetricNewInvitations', def: 'admDefNewInvitations' },
  published_now: { label: 'admMetricPublishedNow', def: 'admDefPublishedNow' },
  rsvp_responses: { label: 'admMetricRsvpResponses', def: 'admDefRsvpResponses' },
  first_time_publishers: { label: 'admMetricFirstTimePublishers', def: 'admDefFirstTimePublishers' },
  site_page_views: { label: 'admMetricSitePageViews', def: 'admDefSitePageViews' },
  invitation_page_views: { label: 'admMetricInvitationPageViews', def: 'admDefInvitationPageViews' },
  gallery_views: { label: 'admMetricGalleryViews', def: 'admDefGalleryViews' },
  template_preview_views: { label: 'admMetricTemplatePreviewViews', def: 'admDefTemplatePreviewViews' },
  invitations_with_views: { label: 'admMetricInvitationsWithViews', def: 'admDefInvitationsWithViews' },
  unique_visitors: { label: 'admMetricUniqueVisitors', def: 'admDefUniqueVisitors' },
  rsvp_attending_responses: { label: 'admMetricRsvpAttending', def: 'admDefRsvpAttending' },
  rsvp_declined_responses: { label: 'admMetricRsvpDeclined', def: 'admDefRsvpDeclined' },
  expected_people: { label: 'admMetricExpectedPeople', def: 'admDefExpectedPeople' },
  checked_in_people: { label: 'admMetricCheckedInPeople', def: 'admDefCheckedInPeople' },
  guest_nonresponse: { label: 'admMetricGuestNonresponse', def: 'admDefGuestNonresponse' },
  templates_selected: { label: 'admMetricSelectedInPeriod' },
  templates_published: { label: 'admMetricPublishedInPeriod' },
}

export function metricLabel(key: string, t: T): string {
  const copy = METRIC_COPY[key]
  return copy ? t(copy.label) : humanizeKey(key)
}

export function metricDefinition(key: string, t: T): string | null {
  const def = METRIC_COPY[key]?.def
  return def ? t(def) : null
}

const KIND: Record<MetricKind, AppMessageKey> = { period: 'admKindPeriod', snapshot: 'admKindSnapshot', cohort: 'admKindCohort' }
export const kindLabel = (kind: MetricKind, t: T) => (KIND[kind] ? t(KIND[kind]) : humanizeKey(kind))

const UNIT: Record<MetricUnit, AppMessageKey> = {
  accounts: 'admUnitAccounts', users: 'admUnitUsers', invitations: 'admUnitInvitations', responses: 'admUnitResponses',
  people: 'admUnitPeople', views: 'admUnitViews', percent: 'admUnitPercent', days: 'admUnitDays', bytes: 'admUnitBytes',
  ms: 'admUnitMs', requests: 'admUnitRequests', templates: 'admUnitTemplates',
}
export const unitLabel = (unit: MetricUnit, t: T) => (UNIT[unit] ? t(UNIT[unit]) : unit)

/**
 * The value of an ok/partial metric in its unit. Bytes are human-readable; `percent` is
 * assumed to be 0..100 (the contract does not say; no current metric uses it).
 */
export function formatMetricValue(metric: Pick<Metric, 'value' | 'unit'>, locale: AppLocale): string {
  const v = metric.value
  if (v === null || v === undefined) return ''
  switch (metric.unit) {
    case 'bytes':
      return formatBytes(v, locale)
    case 'percent':
      return `${formatNumber(v, locale, 1)}%`
    case 'ms':
      return `${formatNumber(v, locale)} ms`
    case 'days':
      return formatNumber(v, locale, 1)
    default:
      return formatNumber(v, locale)
  }
}

/** Why a metric (or cohort) is unavailable, in plain words. */
export function reasonText(reason: UnavailableReason | undefined, since: string | null | undefined, t: T, locale: AppLocale, tz?: string): string {
  switch (reason) {
    case 'not_tracked_before':
      return since ? t('admReasonNotTrackedBefore', { date: formatInstantDate(since, locale, tz) }) : t('admReasonNotTrackedBeforeNoDate')
    case 'not_tracked':
      return t('admReasonNotTracked')
    case 'not_monitored':
      return t('admReasonNotMonitored')
    case 'not_supported':
      return t('admReasonNotSupported')
    case 'not_permitted':
      return t('admReasonNotPermitted')
    case 'observation_open':
      return t('admObservationOpen')
    default:
      return t('admReasonUnknown')
  }
}

const SOURCE: Record<string, AppMessageKey> = {
  direct: 'admSourceDirect', search: 'admSourceSearch', social: 'admSourceSocial', messaging: 'admSourceMessaging',
  internal: 'admSourceInternal', other: 'admSourceOther',
}
export const sourceLabel = (key: string, t: T) => (SOURCE[key] ? t(SOURCE[key]) : humanizeKey(key))

const AGE: Record<string, AppMessageKey> = { lt_7d: 'admAgeLt7', d7_30: 'admAge7to30', d30_90: 'admAge30to90', gt_90d: 'admAgeGt90' }
export const draftAgeLabel = (key: string, t: T) => (AGE[key] ? t(AGE[key]) : humanizeKey(key))

const STATUS: Record<string, AppMessageKey> = { draft: 'admStatusDraft', published: 'admStatusPublished' }
export const invitationStatusLabel = (key: string, t: T) => (STATUS[key] ? t(STATUS[key]) : humanizeKey(key))

export function categoryLabel(key: string, locale: AppLocale): string {
  return CATEGORIES.find((c) => c.id === key)?.label[locale] ?? humanizeKey(key)
}

export function variantName(key: string, locale: AppLocale): string {
  return VARIANTS.find((v) => v.id === key)?.label[locale] ?? humanizeKey(key)
}

/** Template id → catalog display name (falls back to the id itself). */
export function templateName(id: string | null | undefined): string {
  if (!id) return ''
  return getTemplate(id)?.name ?? id
}

const ROLE: Record<AdminRole, AppMessageKey> = {
  super_admin: 'admRoleSuperAdmin', support: 'admRoleSupport', content: 'admRoleContent', operations: 'admRoleOperations',
}
export const roleLabel = (role: string, t: T) => (ROLE[role as AdminRole] ? t(ROLE[role as AdminRole]) : humanizeKey(role))

const ATTENTION: Record<string, AppMessageKey> = {
  rsvp_submit_server_errors: 'admAttentionRsvpErrors',
  publish_server_errors: 'admAttentionPublishErrors',
  public_invitation_server_errors: 'admAttentionPublicInvitationErrors',
  upload_server_errors: 'admAttentionUploadErrors',
  backup: 'admAttentionBackup',
  restore_test: 'admAttentionRestore',
  database: 'admAttentionDatabase',
  storage: 'admAttentionStorage',
  media: 'admAttentionStorage',
  availability: 'admAttentionAvailability',
}
export const attentionLabel = (key: string, t: T) => (ATTENTION[key] ? t(ATTENTION[key]) : humanizeKey(key))

const OPS_GROUP: Record<string, AppMessageKey> = {
  rsvp_submit: 'admGroupRsvpSubmit', publish: 'admGroupPublish', upload: 'admGroupUpload',
  public_invitation: 'admGroupPublicInvitation', api_other: 'admGroupApiOther',
}
export const opsGroupLabel = (key: string, t: T) => (OPS_GROUP[key] ? t(OPS_GROUP[key]) : humanizeKey(key))
