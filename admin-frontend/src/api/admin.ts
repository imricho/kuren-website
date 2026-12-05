/**
 * Platform admin API (docs/admin/api-contract.md). Keys stay snake_case like the contract.
 *
 * The server enforces every role/permission; the UI only reflects what /admin/me says.
 */
import { request } from './http'

// --- Common types ----------------------------------------------------------------------

export type AdminRole = 'super_admin' | 'support' | 'content' | 'operations'
export const ADMIN_ROLES: readonly AdminRole[] = ['super_admin', 'support', 'content', 'operations']

export type AdminPermission =
  | 'metrics:read'
  | 'users:read'
  | 'invitations:read'
  | 'operations:read'
  | 'access:read'
  | 'access:manage'

export type MetricKind = 'period' | 'snapshot' | 'cohort'
export type MetricStatus = 'ok' | 'partial' | 'unavailable'
export type UnavailableReason =
  | 'not_tracked_before'
  | 'not_tracked'
  | 'not_monitored'
  | 'not_supported'
  | 'not_permitted'
  | 'observation_open'

export type MetricUnit =
  | 'accounts' | 'users' | 'invitations' | 'responses' | 'people' | 'views'
  | 'percent' | 'days' | 'bytes' | 'ms' | 'requests' | 'templates'

export interface Metric {
  key: string
  kind: MetricKind
  status: MetricStatus
  value: number | null
  unit: MetricUnit
  reason?: UnavailableReason
  since?: string | null
}

export interface Period {
  from: string
  to: string
  timezone: string
  start_utc: string
  end_utc: string
}

export interface SeriesPoint {
  date: string
  value: number
}

export interface Breakdown {
  key: string
  value: number
}

export interface Page<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

/** Period query params shared by every metric endpoint. Omitted = server default (last 30 days). */
export interface PeriodQuery {
  from?: string
  to?: string
  tz?: string
}

// --- Responses -------------------------------------------------------------------------

export interface AdminMe {
  user: { id: string; email: string; full_name: string }
  roles: AdminRole[]
  permissions: AdminPermission[]
}

export interface AttentionItem {
  key: string
  severity: 'issue' | 'unmonitored' | 'ok'
  value: number | null
  window_hours: number | null
}

export interface OverviewResponse {
  period: Period
  generated_at: string
  metrics: Metric[]
  invitations_by_category: Breakdown[]
  status_snapshot: Breakdown[]
  needs_attention: AttentionItem[] | null
}

export interface TrafficSurface {
  metrics: Metric[]
  series: SeriesPoint[]
  sources: Breakdown[]
}

export interface TrafficResponse {
  period: Period
  generated_at: string
  tracking_since: string | null
  website: TrafficSurface
  invitations: TrafficSurface
}

export type CohortStepKey = 'registered' | 'invitation_created' | 'template_selected' | 'first_published'

export interface GrowthResponse {
  period: Period
  generated_at: string
  tracking_since: string | null
  metrics: Metric[]
  cohort: {
    from: string
    to: string
    window_days: number
    status: MetricStatus
    reason?: UnavailableReason
    registered: number | null
    steps: { key: CohortStepKey; users: number | null; rate: number | null }[]
    median_days_to_first_publish: number | null
  }
}

export interface EventsResponse {
  period: Period
  generated_at: string
  metrics: Metric[]
  created_by_category: Breakdown[]
  created_by_variant: Breakdown[]
  drafts_by_age: Breakdown[]
  templates: { selected_now: number; published_now: number }
}

export interface TemplateItem {
  id: string
  family: 'temuvibe' | 'catalog'
  selectable: boolean
  categories: string[]
  variants: string[] | null
  selected_now: number
  published_now: number
  selected_in_period: Metric
  published_in_period: Metric
}

export interface TemplatesResponse {
  generated_at: string
  tracking_since: string | null
  period: Period
  items: TemplateItem[]
}

export interface AdminUserRow {
  id: string
  email: string
  full_name: string
  is_active: boolean
  created_at: string
  last_seen_at: string | null
  invitation_count: number
  published_count: number
  roles: string[]
}

export interface AdminUserDetail {
  id: string
  email: string
  full_name: string
  is_active: boolean
  created_at: string
  last_seen_at: string | null
  active_sessions: number
  roles: string[]
  invitations: {
    id: string
    title: string | null
    category: string
    variant: string
    status: 'draft' | 'published'
    created_at: string
    published_at: string | null
  }[]
}

export interface AdminOwner {
  id: string
  email: string
  full_name: string
}

export interface AdminInvitationRow {
  id: string
  title: string | null
  category: string
  variant: string
  status: 'draft' | 'published'
  slug: string | null
  theme_id: string | null
  owner: AdminOwner
  created_at: string
  updated_at: string
  published_at: string | null
  first_event_date: string | null
  rsvp_responses: number
}

export interface AdminInvitationDetail {
  id: string
  title: string | null
  category: string
  variant: string
  status: 'draft' | 'published'
  slug: string | null
  theme_id: string | null
  locale: string
  timezone: string
  owner: AdminOwner
  created_at: string
  updated_at: string
  published_at: string | null
  has_unpublished_changes: boolean
  revision: number
  published_revision: number | null
  sessions: { type: string; title: string | null; date: string | null; start_time: string | null; end_time: string | null }[]
  rsvp: { responses: number; attending: number; declined: number; expected_people: number; checked_in_people: number | null /* null = not supported on this deployment */ }
  assets: { count: number; bytes: number }
}

export type OpsGroupKey = 'rsvp_submit' | 'publish' | 'upload' | 'public_invitation' | 'api_other'
/** 'stale': last success older than the expected interval (48 h backups / 90 days restore tests). */
export type CheckStatus = 'ok' | 'failed' | 'stale' | 'not_monitored'

export interface OperationsResponse {
  generated_at: string
  database: { status: 'ok' | 'unavailable'; size_bytes: number | null; capacity_bytes: number | null }
  media: { asset_bytes: number | null; volume_used_bytes: number | null; volume_total_bytes: number | null }
  request_metrics_since: string | null
  groups: {
    key: OpsGroupKey | string
    window_hours: number
    requests: number
    client_errors: number
    server_errors: number
    p95_ms_upper_bound: number | null
    p95_over_max: boolean
  }[]
  availability: { status: 'not_monitored' | string }
  backup: { status: CheckStatus; last_success_at: string | null; last_failure_at: string | null }
  restore_test: { status: CheckStatus; last_success_at: string | null; last_failure_at: string | null }
  links: { key: string; url: string }[]
}

export interface AdminEntry {
  user_id: string
  email: string
  full_name: string
  roles: { role: AdminRole; granted_at: string; granted_by_email: string | null }[]
}

export interface AuditEntry {
  id: string
  occurred_at: string
  actor_email: string | null
  actor_label: string
  action: string
  target_type: string
  target_id: string
  details: unknown
}

// --- Two-factor authentication (TOTP) ---------------------------------------------------

export interface MfaStatus {
  enrolled: boolean
  verified: boolean
  recovery_codes_remaining: number
}

export interface MfaEnrollment {
  /** Base32 secret for manual entry. */
  secret: string
  otpauth_uri: string
  /** Complete <svg> markup. Rendered only as an <img> data URL, never injected as HTML. */
  qr_svg: string
}

export type MfaVerifyBody = { code: string } | { recovery_code: string }

// --- Queries -----------------------------------------------------------------------------

export interface UserListQuery {
  q?: string
  status?: 'active' | 'inactive'
  page?: number
  page_size?: number
}

export interface InvitationListQuery {
  q?: string
  category?: string
  variant?: string
  status?: 'draft' | 'published'
  event_from?: string
  event_to?: string
  page?: number
  page_size?: number
}

export interface GrowthQuery extends PeriodQuery {
  cohort_from?: string
  cohort_to?: string
}

/** `?a=1&b=x` from defined, non-empty values (undefined/null/'' are skipped). */
export function toQueryString(params: object): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === '') continue
    search.set(key, String(value))
  }
  const s = search.toString()
  return s ? `?${s}` : ''
}

const enc = encodeURIComponent

export const adminApi = {
  me: () => request<AdminMe>('/admin/me'),
  overview: (q: PeriodQuery = {}) => request<OverviewResponse>(`/admin/metrics/overview${toQueryString(q)}`),
  traffic: (q: PeriodQuery = {}) => request<TrafficResponse>(`/admin/metrics/traffic${toQueryString(q)}`),
  growth: (q: GrowthQuery = {}) => request<GrowthResponse>(`/admin/metrics/growth${toQueryString(q)}`),
  events: (q: PeriodQuery = {}) => request<EventsResponse>(`/admin/metrics/events${toQueryString(q)}`),
  templates: (q: PeriodQuery = {}) => request<TemplatesResponse>(`/admin/templates${toQueryString(q)}`),
  users: (q: UserListQuery = {}) => request<Page<AdminUserRow>>(`/admin/users${toQueryString(q)}`),
  user: (id: string) => request<AdminUserDetail>(`/admin/users/${enc(id)}`),
  invitations: (q: InvitationListQuery = {}) => request<Page<AdminInvitationRow>>(`/admin/invitations${toQueryString(q)}`),
  invitation: (id: string) => request<AdminInvitationDetail>(`/admin/invitations/${enc(id)}`),
  operations: () => request<OperationsResponse>('/admin/operations'),
  admins: () => request<{ items: AdminEntry[] }>('/admin/access/admins'),
  grant: (body: { email: string; role: AdminRole }) =>
    request<AdminEntry>('/admin/access/grants', { method: 'POST', body }),
  revoke: (userId: string, role: AdminRole) =>
    request<void>(`/admin/access/grants/${enc(userId)}/${enc(role)}`, { method: 'DELETE' }),
  mfaStatus: () => request<MfaStatus>('/admin/mfa/status'),
  mfaEnroll: () => request<MfaEnrollment>('/admin/mfa/enroll', { method: 'POST' }),
  mfaConfirm: (code: string) => request<{ recovery_codes: string[] }>('/admin/mfa/enroll/confirm', { method: 'POST', body: { code } }),
  mfaVerify: (body: MfaVerifyBody) => request<void>('/admin/mfa/verify', { method: 'POST', body }),
  mfaRecoveryCodes: (code: string) => request<{ recovery_codes: string[] }>('/admin/mfa/recovery-codes', { method: 'POST', body: { code } }),
  audit: (q: { page?: number; page_size?: number } = {}) => request<Page<AuditEntry>>(`/admin/access/audit${toQueryString(q)}`),
}
