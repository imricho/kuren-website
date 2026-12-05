# Platform admin — API contract (v1)

Internal Temuvibe workspace, separate from the organizer CMS/Event Hub. Served by the same
backend under `/api/v1/admin/*` and the same SPA under `/admin/*` (production host
`admin.temuvibe.com`; the host is a routing choice, **not** a security boundary — every admin
endpoint enforces roles on the server).

All JSON keys are **snake_case**. All endpoints need a signed-in session cookie.

## Errors

Standard envelope `{"error": {"code", "message", "details"}}`.

| status | code | meaning |
|---|---|---|
| 401 | `not_authenticated` | no/expired session |
| 401 | `reauth_required` | admin APIs need a session created within `ADMIN_SESSION_MAX_AGE_HOURS` (default 12); sign in again |
| 403 | `admin_required` | signed in, but holds no admin role |
| 403 | `permission_denied` | admin, but lacks the permission for this endpoint |
| 404 | `not_found` | |
| 422 | `validation_error` | bad query (e.g. period too long) |

## Roles and permissions

| permission | super_admin | support | content | operations |
|---|---|---|---|---|
| `metrics:read` (overview, traffic, growth, events, templates) | ✓ | ✓ | ✓ | ✓ |
| `users:read` (account list + detail) | ✓ | ✓ | | |
| `invitations:read` (invitation list + detail) | ✓ | ✓ | | |
| `operations:read` | ✓ | | | ✓ |
| `access:read` (admins + audit log) | ✓ | | | |
| `access:manage` (grant/revoke roles) | ✓ | | | |

## Common types

```ts
type MetricKind = 'period' | 'snapshot' | 'cohort'
type MetricStatus = 'ok' | 'partial' | 'unavailable'
type UnavailableReason =
  | 'not_tracked_before'   // tracking started at `since`; the period/cohort starts earlier
  | 'not_tracked'          // no instrumentation exists
  | 'not_monitored'        // no monitor / record source
  | 'not_supported'        // the product has no such data (e.g. guest list)
  | 'not_permitted'        // caller lacks the permission for this part
  | 'observation_open'     // (status 'partial') cohort window not yet complete

interface Metric {
  key: string               // stable id; the UI maps it to a label + definition
  kind: MetricKind
  status: MetricStatus
  value: number | null      // null unless status is ok/partial
  unit: 'accounts' | 'users' | 'invitations' | 'responses' | 'people' | 'views'
      | 'percent' | 'days' | 'bytes' | 'ms' | 'requests' | 'templates'
  reason?: UnavailableReason
  since?: string | null     // ISO datetime: when the underlying tracking started
}

interface Period {          // echoed by every period endpoint
  from: string              // 'YYYY-MM-DD' inclusive, in `timezone`
  to: string                // 'YYYY-MM-DD' inclusive
  timezone: string          // IANA, default 'Asia/Jakarta'
  start_utc: string         // ISO, inclusive
  end_utc: string           // ISO, exclusive
}

interface SeriesPoint { date: string /* YYYY-MM-DD in timezone */, value: number }
interface Breakdown { key: string, value: number }   // key = category/variant/source/... id

interface Page<T> { items: T[], total: number, page: number, page_size: number }
```

Period query params (all metric endpoints): `from`, `to` (YYYY-MM-DD, inclusive; default the last
30 days ending today), `tz` (IANA, default `Asia/Jakarta`). Max span 366 days; `from <= to`.
Every metric response carries `generated_at` (ISO).

## Endpoints

### `GET /admin/me` (any admin)
```json
{ "user": {"id","email","full_name"}, "roles": ["super_admin"], "permissions": ["metrics:read", ...] }
```

Tracking-dependent metrics (product events, page views) are `unavailable` /
`not_tracked_before` (with `since`) whenever the period's first day is before the local date
tracking started — pick a period starting on or after that date. Template period metrics use
keys `templates_selected` / `templates_published`.

### `GET /admin/metrics/overview` (`metrics:read`)
```ts
{
  period: Period, generated_at: string,
  metrics: Metric[]   // keys: new_accounts(period), new_invitations(period),
                      // published_now(snapshot), rsvp_responses(period),
                      // first_time_publishers(period; events-based, may be unavailable),
                      // site_page_views(period), invitation_page_views(period)
  invitations_by_category: Breakdown[]       // created in period, key = category id
  status_snapshot: Breakdown[]               // key 'draft' | 'published' (current)
  needs_attention: AttentionItem[] | null    // null when caller lacks operations:read
}
interface AttentionItem {
  key: string                    // 'database' | 'rsvp_submit_server_errors' | 'publish_server_errors'
                                 // | 'upload_server_errors' | 'public_invitation_server_errors'
                                 // | 'availability' | 'backup' | 'restore_test'  (sorted issue → unmonitored → ok)
  severity: 'issue' | 'unmonitored' | 'ok'
  value: number | null           // e.g. number of server errors in the last 24h
  window_hours: number | null
}
```

### `GET /admin/metrics/traffic` (`metrics:read`)
```ts
{
  period, generated_at, tracking_since: string | null,
  website: {
    metrics: Metric[]          // site_page_views, gallery_views, template_preview_views, new_accounts
    series: SeriesPoint[]      // website page views per day (home+gallery+template_preview)
    sources: Breakdown[]       // key: direct | search | social | messaging | internal | other
  },
  invitations: {
    metrics: Metric[]          // invitation_page_views, invitations_with_views,
                               // unique_visitors (always unavailable / not_tracked)
    series: SeriesPoint[]
    sources: Breakdown[]
  }
}
```

### `GET /admin/metrics/growth` (`metrics:read`)
Extra params: `cohort_from`, `cohort_to` (YYYY-MM-DD registration dates, default 60..31 days
ago), observation window fixed at 30 days after each user's registration.
```ts
{
  period, generated_at, tracking_since: string | null,
  metrics: Metric[]            // new_accounts(period), first_time_publishers(period)
  cohort: {
    from: string, to: string, window_days: 30,
    status: MetricStatus, reason?: UnavailableReason,
    registered: number | null,              // denominator
    steps: { key: 'registered'|'invitation_created'|'template_selected'|'first_published',
             users: number | null, rate: number | null /* 0..1 of registered */ }[],
    median_days_to_first_publish: number | null,
  }
}
```

### `GET /admin/metrics/events` (`metrics:read`)
```ts
{
  period, generated_at,
  metrics: Metric[]   // published_now(snapshot), rsvp_responses(period),
                      // rsvp_attending_responses(period), rsvp_declined_responses(period),
                      // expected_people(period: sum of party sizes of attending replies created in period),
                      // checked_in_people(snapshot: all-time manual arrivals on current replies; unavailable/not_supported without RSVP check-in),
                      // guest_nonresponse (unavailable: not_supported)
  created_by_category: Breakdown[], created_by_variant: Breakdown[],     // period
  drafts_by_age: Breakdown[],            // snapshot; key: lt_7d | d7_30 | d30_90 | gt_90d (age since created)
  templates: { selected_now: number, published_now: number }   // snapshot: invitations with a template / live invitations
}
```

### `GET /admin/templates` (`metrics:read`)
```ts
{ generated_at, tracking_since, period,
  items: { id: string, family: 'temuvibe' | 'catalog', selectable: boolean,
           categories: string[], variants: string[] | null,   // null = every variant of those categories
           selected_now: number, published_now: number,         // snapshot
           selected_in_period: Metric, published_in_period: Metric }[] }
```
Read only: there is no availability-change API.

### `GET /admin/users` (`users:read`)
Params: `q` (email or name, case-insensitive substring), `status` (`active`|`inactive`),
`page` (1-based), `page_size` (default 25, max 100). Sorted newest first.
```ts
Page<{ id, email, full_name, is_active, created_at, last_seen_at: string|null,
       invitation_count, published_count, roles: string[] }>
```

### `GET /admin/users/{id}` (`users:read`; **audited** `user.viewed`)
```ts
{ id, email, full_name, is_active, created_at, last_seen_at, active_sessions, roles,
  invitations: { id, title, category, variant, status, created_at, published_at }[] }
```

### `GET /admin/invitations` (`invitations:read`)
Params: `q` (title, slug or owner email), `category`, `variant`, `status` (`draft`|`published`),
`event_from`, `event_to` (YYYY-MM-DD, matches any session date), `page`, `page_size`.
Sorted by `updated_at` desc.
```ts
Page<{ id, title, category, variant, status, slug, theme_id,
       owner: { id, email, full_name },
       created_at, updated_at, published_at, first_event_date: string|null,
       rsvp_responses: number }>
```

### `GET /admin/invitations/{id}` (`invitations:read`; **audited** `invitation.viewed`)
No guest names, contacts, messages or answers — aggregates only.
```ts
{ id, title, category, variant, status, slug, theme_id, locale, timezone,
  owner: { id, email, full_name }, created_at, updated_at, published_at,
  has_unpublished_changes, revision, published_revision: number|null,
  sessions: { type, title, date, start_time, end_time }[],
  rsvp: { responses, attending, declined, expected_people, checked_in_people: number | null /* null where RSVP check-in is not available */ },
  assets: { count, bytes } }
```

### `GET /admin/operations` (`operations:read`)
```ts
{ generated_at,
  database: { status: 'ok'|'unavailable', size_bytes: number|null, capacity_bytes: number|null },
  media: { asset_bytes: number|null, volume_used_bytes: number|null, volume_total_bytes: number|null },
  request_metrics_since: string | null,                 // when API self-measurement started
  groups: { key: 'rsvp_submit'|'publish'|'upload'|'public_invitation'|'api_other',
            window_hours: 24 | 168,
            requests: number, client_errors: number, server_errors: number,
            p95_ms_upper_bound: number | null /* histogram bucket bound, null = no requests */ ,
            p95_over_max: boolean }[],
  availability: { status: 'not_monitored' },           // no external uptime probe
  // stale = last success older than 48 h (backup) / 90 days (restore test)
  backup: { status: 'ok'|'stale'|'failed'|'not_monitored', last_success_at: string|null, last_failure_at: string|null },
  restore_test: { status: 'ok'|'stale'|'failed'|'not_monitored', last_success_at: string|null, last_failure_at: string|null },
  links: { key: string, url: string }[] }              // only configured operational sources
```

### Access (`access:read` / `access:manage`)
- `GET /admin/access/admins` → `{ items: { user_id, email, full_name, roles: {role, granted_at, granted_by_email|null}[] }[] }`
- `POST /admin/access/grants` `{ email, role }` → 201 the admin entry. 404 if no such active
  account; 409 `conflict` if already granted. **Audited** `role.granted`.
- `DELETE /admin/access/grants/{user_id}/{role}` → 204. 409 `last_super_admin` when it would
  leave no super admin. **Audited** `role.revoked`.
- `GET /admin/access/audit?page=&page_size=` → `Page<{ id, occurred_at, actor_email|null,
  actor_label, action, target_type, target_id, details }>`

### Public page-view beacon (no auth)
`POST /api/v1/public/pageviews` `{ surface: 'home'|'gallery'|'template_preview'|'invitation',
slug?: string, referrer_host?: string }` → always `204` (dropped silently when it is a known
bot/preview client, rate-limited, prefetch, or an unknown/unpublished slug). Send it once per
page load after the page is visible; never send `?to=` or any guest name.

## Two-factor authentication (TOTP) — required for every admin

Every admin endpoint above additionally requires that **this session** passed a TOTP check.
Otherwise it answers `401 mfa_required` with `details: { "enrolled": boolean }`. Order of checks:
`not_authenticated` → `reauth_required` → `admin_required` → `mfa_required` → `permission_denied`.

The MFA endpoints below need a signed-in, fresh admin session but **not** a verified one:

- `GET /admin/mfa/status` → `{ enrolled: boolean, verified: boolean, recovery_codes_remaining: number }`
- `POST /admin/mfa/enroll` → `{ secret: string /* base32, for manual entry */, otpauth_uri: string,
  qr_svg: string /* complete <svg> markup */ }`. 409 `conflict` if already enrolled. Calling it
  again before confirming replaces the pending secret.
- `POST /admin/mfa/enroll/confirm` `{ code: "123456" }` → `{ recovery_codes: string[] /* 10, shown ONCE */ }`;
  enrolls and marks this session verified. 422 `invalid_code`; 409 if nothing pending/already enrolled.
- `POST /admin/mfa/verify` `{ code: "123456" }` **or** `{ recovery_code: "xxxx-xxxx-xxxx" }` → 204; marks
  this session verified (a recovery code is consumed). 422 `invalid_code`; 409 `not_enrolled`;
  429 `too_many_requests` after 5 failed attempts per account per 5 minutes.
- `POST /admin/mfa/recovery-codes` `{ code: "123456" }` (verified session) → `{ recovery_codes: string[] }`;
  replaces all previous recovery codes.

Codes are 6 digits, 30-second steps, ±1 step tolerated, and a code cannot be used twice.
Lost device: another person with server access runs
`python -m app.cli admin reset-mfa --email …` (audited); the admin enrolls again on next sign-in.
