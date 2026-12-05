# Temuvibe platform admin

Internal workspace for the Temuvibe team (future host: `admin.temuvibe.com`). It is a **separate
frontend application**, `admin-frontend/`, in this same repository. The organizer app stays in
`frontend/`. Both apps use the same FastAPI backend and database: the admin app calls only
`/api/v1/admin/*` (plus the shared `/api/v1/auth/*` sign-in), and server-side authorization
decides access. API details: [api-contract.md](api-contract.md).

```
kuren/
├── backend/          FastAPI; admin API in app/api/v1/routes/admin.py, checks in app/api/admin_deps.py
├── frontend/         organizer app (CMS, Event Hub, public invitations)      → temuvibe.com
├── admin-frontend/   platform admin app (Vue 3 + Vite, own build and tests)  → admin.temuvibe.com
└── docs/admin/       this guide and the API contract
```

> Status: implemented and tested locally. **Not production-ready yet**: see
> [Before production](#before-production).

## Architecture

- **Same backend and database.** Admin endpoints live in `backend/app/api/v1/routes/admin.py`.
  The browser only talks to the API; it never connects to PostgreSQL.
- **Authorization is on the server.** Every admin route sits behind `require_admin`
  (`backend/app/api/admin_deps.py`):
  - signed out → `401 not_authenticated`;
  - request a browser marks cross-site or same-site → `403`;
  - session signed in more than `ADMIN_SESSION_MAX_AGE_HOURS` ago (default 12) → `401 reauth_required`;
  - no admin role → `403 admin_required`. This also covers aggregate metrics;
  - this session has not passed the TOTP check → `401 mfa_required` (see
    [Two-factor authentication](#two-factor-authentication-totp)).

  Each route then checks one permission (`require_permission`) and answers `403 permission_denied`
  when the caller's role lacks it. The Vue app hides navigation the role lacks, but only as a
  convenience.
- **The subdomain is not a security boundary.** `admin.temuvibe.com` is a routing and deployment
  choice. An organizer who calls `/api/v1/admin/*` directly on any host gets 403.
- **CSRF / cross-site:** admin writes (grant and revoke) pass the same `Origin` check as the rest
  of the API. In addition, every admin request that a browser marks `Sec-Fetch-Site: cross-site`
  or `same-site` is refused (403). This means a link from another site cannot open admin data or
  record a `user.viewed` audit row in an admin's name, and the organizer origin cannot read admin
  APIs. The session cookie is `SameSite=Lax` and `HttpOnly`.
- **Last super admin:** removing the last *active* super admin is refused (deactivated super admins
  do not count).
- **No caching:** admin responses are `Cache-Control: no-store` (they fall under `OwnerNoStoreMiddleware`).

## Roles

| role | can |
|---|---|
| `super_admin` | everything, including granting/revoking roles and reading the audit log |
| `support` | metrics; search and open accounts and invitations (organizer details, never guest data) |
| `content` | metrics and template usage. Template changes are **not** implemented. |
| `operations` | metrics and the Operations page (health, errors, capacity, backups) |

Roles are stored in `admin_role_grants` (one row per role per account). An account can hold
several roles. Permissions are defined in `backend/app/core/admin_roles.py`. Add a role or
permission only together with the endpoints that check it and tests.

There is always at least one super admin: removing the last one fails with `409 last_super_admin`.

## Two-factor authentication (TOTP)

Every admin must pass a time-based one-time code (RFC 6238; Google Authenticator, 1Password,
Authy, …) once per session. The organizer app does not change.

- **First sign-in:** the admin app shows a QR code and a manual key. The admin adds it to an
  authenticator, then enters a code to confirm. They receive **10 one-time recovery codes, shown
  once**. That session is now verified.
- **Later sign-ins:** password, then a 6-digit code (or one recovery code). A new session always
  needs a new check.
- **Security page** (`/security`): see how many recovery codes are left, and replace them all
  (this needs a current code).
- **Lost device:** an operator with server access runs
  `docker compose exec backend python -m app.cli admin reset-mfa --email person@example.com`. This
  removes the enrolment and recovery codes, and every session of that account must verify again.
  It is audited as `mfa.reset`. The admin then enrolls again at next sign-in.

How it works (`backend/app/services/admin_mfa_service.py`):

| | |
|---|---|
| Libraries | `pyotp` (TOTP), `segno` (QR as SVG, generated on the server), `cryptography` (Fernet), `argon2-cffi` (recovery-code hashes) |
| Secret storage | `admin_mfa.secret_encrypted`, Fernet-encrypted with `MFA_ENCRYPTION_KEY`; never logged or returned after set-up |
| Codes | 6 digits, 30-second steps, ±1 step for clock drift; a step is never accepted twice (`last_used_step`), so a seen code cannot be replayed |
| Recovery codes | 10 × `xxxx-xxxx-xxxx`, only argon2 hashes stored, each usable once; regenerating replaces all |
| Per-session | a successful check sets `user_sessions.mfa_verified_at` for **that** session only |
| Abuse limits | 5 wrong codes per account per 5 minutes, then `429` (shared store when `RATE_LIMIT_BACKEND=database`) |
| Audit | `mfa.enrolled`, `mfa.verify_failed`, `mfa.recovery_code_used`, `mfa.recovery_codes_regenerated`, `mfa.reset` (no code values) |
| Fails closed | no or wrong `MFA_ENCRYPTION_KEY` → set-up and verification answer `503 mfa_not_configured`; admin APIs stay locked |

Configuration:

- `ADMIN_MFA_REQUIRED` defaults to `true`. It may be `false` only outside production, for example
  for a quick local look; the settings validation refuses `false` in production.
- `MFA_ENCRYPTION_KEY` is required in production. Generate it with
  `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
  Store it in the secret manager and back it up separately from the database. A leaked database
  without the key does not reveal secrets. Losing the key means every admin must be reset.
- `MFA_ISSUER` sets the name shown in the authenticator (default `Temuvibe Admin`).

Not included yet: passkeys/WebAuthn (a planned second factor), and self-service reset (resets go
through an operator on purpose).

## Provisioning the first administrator

Nothing is granted automatically, and no credentials are created or hardcoded.

1. The person registers a normal account in the app.
2. An operator with shell access to the backend runs:
   ```bash
   docker compose exec backend python -m app.cli admin grant --email person@example.com --role super_admin
   ```
3. From then on, super admins manage roles on **Admin access** in the dashboard. The CLI also
   still works:
   ```bash
   docker compose exec backend python -m app.cli admin list
   docker compose exec backend python -m app.cli admin revoke --email person@example.com --role support
   ```
   Every grant and revoke is audited; CLI actions are recorded with actor `cli`.
4. On first sign-in to the admin app, the new admin sets up two-factor authentication.

**Local QA accounts (development only):** `docker compose exec backend python scripts/seed_admin_qa.py`
creates one disposable account per role, plus an ordinary organizer, all `@example.com`. The
script's docstring lists the accounts. The password comes from the required `QA_ADMIN_PASSWORD`
variable, and `--remove` deletes the accounts. The script runs only with `ENVIRONMENT`
development/test **and** a local database host. It grants roles only to accounts it created in
the same run, so an account someone else registered earlier with one of these emails is never
promoted.

## Audit trail

Table `admin_audit_events`. It is append-only, and there is no API to edit or delete entries.

| action | when | details |
|---|---|---|
| `role.granted` / `role.revoked` | role changes (API or CLI) | `{role}` |
| `user.viewed` | an admin opens an account detail | – |
| `invitation.viewed` | an admin opens an invitation detail | – |

Each row stores the actor's user id (or `cli`), the action, the target type and id, and the time.
It holds no guest names, contact details, RSVP messages, tokens, search terms, IP addresses or
user agents. List and search requests are not audited: they return only organizer-level fields.

## What the admin can see (privacy)

- Overview, Traffic, Growth and Event activity return counts only.
- Account lists and details show the organizer's email and name, invitation counts, and sign-in
  recency (support and super admin only).
- Invitation lists and details show the title, owner, type, status, slug, template and session
  dates. RSVP data appears only as totals (responses, attending, declined, expected people,
  checked in). Session venue and address are left out.
- Guest names, contacts, messages, answers and `?to=` names are never returned by any admin API.
  Tests check this (`test_admin_apis_never_expose_guest_data`).

## Metric definitions

Period totals cover `[from 00:00, to + 1 day 00:00)` in the selected time zone (default
`Asia/Jakarta`). Every response echoes the exact UTC bounds and `generated_at`.

| metric | type | definition | source |
|---|---|---|---|
| New accounts | period | accounts created in the period (the product has no account deletion, so this is complete) | `users.created_at` |
| New invitations | period | invitations created in the period **that still exist** (deleted ones are gone) | `invitations.created_at` |
| Currently published | snapshot | invitations live right now | `invitations.status` |
| RSVP responses | period | reply **records** received (including declines), not people; replies of deleted invitations are gone | `invitation_rsvp_responses.created_at` |
| Attending / declined responses | period | records by answer | same |
| Expected people | period | sum of party sizes of *attending* replies received in the period; guests can change replies later | same |
| People checked in | snapshot | all-time sum of arrivals that organizers recorded **manually** on current replies; there is no check-in timestamp, so it cannot be split by period | `checked_in_people` (shown as *not supported* on builds without RSVP check-in) |
| Guest non-response | – | **not supported**: there is no guest list, so "not replied" is unknown (it is never treated as "declined") | – |
| Drafts by age | snapshot | current drafts grouped by time since creation. Drafts are **not** necessarily abandoned. | `invitations` |
| Templates selected / published (now) | snapshot | invitations that currently have a template / live invitations by published template | `invitations`, `invitation_publications` |
| Templates selected / published (period) | period | template choices / **first** publications of an invitation in the period (republishes are not counted again) | `product_events` (tracking) |
| First-time publishers | period | accounts registered **since tracking began** whose first publication falls in the period. Older accounts are excluded because they may have published before tracking. | `product_events` |
| Cohort funnel | cohort | accounts registered in the cohort dates (default 60–31 days ago). Steps count users who created an invitation, selected a template or published within **30 days of their own registration**. Denominator = registered accounts in the cohort. `partial` while the 30-day window is still open. | `users` + `product_events` |
| Median days to first publish | cohort | among cohort users who published within the window | same |
| Website page views | period | home + template gallery + template preview page views | `page_view_counts` |
| Invitation page views | period | public invitation page views | same |
| Invitations with views | period | distinct invitations that received at least one counted view | same |
| Unique visitors | – | **not measured**: there is no per-visitor identifier by design | – |

**Instrumentation start.** `product_events`, page views and request metrics began when migration
0012 ran; the time is recorded in `instrumentation_markers`. A period or cohort whose first day
falls before that local date is reported as `unavailable` / `not_tracked_before`, with `since`.
Earlier history is **never reconstructed**, and an unavailable value is never shown as 0.

## Traffic counting (page views)

The frontend sends one beacon per page load, once the page is visible:
`POST /api/v1/public/pageviews {surface, slug?, referrer_host?}`. It comes from the landing page,
the template gallery, public template previews and published invitation pages. It is never sent
from CMS or owner previews.

- **Stored:** an hourly counter per `(surface, invitation id or '', source category)` in
  `page_view_counts`.
- **Not stored:** IP addresses, user agents, cookies, full referrers, paths, query strings (so
  never a `?to=` guest name), or any per-visitor id.
- **Source category** is derived from the referrer host only. The categories are `direct` (none),
  `search`, `social`, `messaging` (WhatsApp, Telegram, LINE…), `internal` and `other`. Many apps,
  WhatsApp included, send no referrer, so "direct" also contains shared-link traffic.
- **Not counted:**
  - known bots, crawlers and link-preview fetchers (WhatsApp, Facebook, Telegram, Slack, Discord
    and LinkedIn previews, Googlebot…), headless browsers and scripted clients;
  - `Sec-Purpose`/`Purpose: prefetch|prerender`;
  - clients over `PAGEVIEW_RATE_LIMIT_PER_MINUTE` per address, or invitation views over
    `PAGEVIEW_SLUG_RATE_LIMIT_PER_MINUTE` per invitation (all clients together);
  - slugs that are not currently published.

  The endpoint always answers 204, so clients cannot tell what was dropped.
- **Limitations:**
  - reloads count as new views;
  - the organizer viewing their own live page is counted;
  - clients with JavaScript disabled or blocked are not counted;
  - bot detection is user-agent based and therefore imperfect;
  - hourly UTC buckets make daily totals exact only for whole-hour time zones (all of
    Indonesia is).
- **Inflation:** someone determined can still add views from many addresses with a browser-like
  user agent. Treat the numbers as indicative, not audited.
- **Retention:** page-view and request-metric buckets older than `ANALYTICS_RETENTION_DAYS`
  (default 400) are pruned opportunistically.
- No third-party analytics service is used.

## Operations

| item | source | when unavailable |
|---|---|---|
| Database | live query + `pg_database_size`; capacity only if `DATABASE_CAPACITY_BYTES` is set | `unavailable` |
| Media storage | sum of stored upload sizes + `statvfs` of `MEDIA_ROOT` | null |
| RSVP submissions, publishing, uploads, public invitation reads, other API | the API measures itself (`request_metrics_hourly`): requests, **client errors** (4xx, which includes ordinary validation errors such as `publish_blocked`) and **server errors** (5xx = system failures), plus a p95 histogram bound | `REQUEST_METRICS_ENABLED=false` |
| Published invitation availability | none: needs an external uptime probe | **Not monitored** |
| Last backup / last tested restore | only what scripts report: `python -m app.cli ops record --kind backup\|restore_test --status success\|failure [--at ISO]` | **Not monitored**; `stale` after 48 h (backup) or 90 days (restore test) |
| Links to ops tools | `ADMIN_OPS_LINKS` (https only, list only access-controlled tools) | none shown |

Request metrics are tallied in memory per process and flushed every minute. If the database is
unreachable, the tallies are kept and retried, with a bound. Up to one minute is lost if a
process dies. A client that disconnects mid-response keeps the status it was sent; it is not
counted as a server error. They only see requests that reach the API, so a proxy or DNS outage is
invisible to them. Latency is server-side processing time. Backup status is **never** inferred
from configuration.

## Support, revenue and later indicators

- **Support:** no support tool or inbox is connected. The page is labeled *Planned* and shows
  no numbers.
- **Revenue:** the product has no payments. The page is labeled *Planned* and shows no numbers.
- **Later indicators:**
  - repeat organizers: accounts with invitations for more than one event, when that becomes
    meaningful;
  - cost per published invitation: needs infrastructure cost data;
  - paid conversion, refunds and payment failures: need payments;
  - support resolution time: needs a support system.

  None of these is shown as a feature.

## Local setup

The admin app runs on its own port, independently of the organizer app:

| App | URL | Compose service |
|---|---|---|
| Organizer | http://localhost:5173 | `frontend` |
| Platform admin | http://localhost:5174 | `admin-frontend` |
| API | http://localhost:8000 | `backend` |

```bash
# once: put a local key in .env (MFA_ENCRYPTION_KEY=...), see .env.example
docker compose up -d                                   # migrations run on backend start (0013)
docker compose exec backend python -m app.cli admin grant --email you@example.com --role super_admin
open http://localhost:5174                             # sign in, then set up the authenticator
```

- Run only the admin app and API: `docker compose up -d backend admin-frontend`.
- Without Docker: `cd admin-frontend && npm install && npm run dev` (proxies `/api` to
  `http://localhost:8000`; override with `VITE_API_PROXY_TARGET`).
- Checks: `npm run typecheck` and `npm test` in `admin-frontend/`.
- Both dev servers proxy `/api` to the same backend, so each app is same-origin with its API.
  Browsers do not separate cookies by port, so locally `localhost:5173` and `localhost:5174` share
  one session cookie. In production the hosts differ and sessions are separate (see below). The
  admin TOTP check still applies locally.
- If you use other origins, such as `http://127.0.0.1:5174`, add them to `CORS_ORIGINS`.

## Migrations

`0013_admin_mfa` creates `admin_mfa` and `admin_recovery_codes`, and adds
`user_sessions.mfa_verified_at`. Downgrading removes all enrolments.

> Branch note: on `feature/admin-dashboard`, `0012` follows `0010`. `feature/add-dashboard` adds
> `0011_rsvp_checkin`, also after `0010`. When the branches are merged, add an Alembic merge
> revision (`alembic merge -m "merge heads" 0011 0013`). The admin's "checked-in people" metric
> reports *not supported* until the check-in column exists, and then shows real values.

`0012_platform_admin` is additive: it creates `admin_role_grants`, `admin_audit_events`,
`instrumentation_markers` (rows = now), `product_events`, `page_view_counts`,
`request_metrics_hourly` and `ops_records`. Downgrading drops them, which loses roles, the audit
trail and collected metrics.

## Deploying at `admin.temuvibe.com` (planned; not done)

1. **Build:** `cd admin-frontend && npm ci && npm run build`, with
   `VITE_ORGANIZER_URL=https://temuvibe.com` set at build time. This produces static files in
   `admin-frontend/dist/`, separate from the organizer build.
2. **DNS/TLS:** point `admin.temuvibe.com` at the edge or proxy and issue a certificate. HTTPS is
   mandatory, and `SESSION_COOKIE_SECURE=true` is already enforced in production.
3. **Serving:** the admin host serves `admin-frontend/dist`, with an SPA fallback to `index.html`,
   and proxies `/api/*` to the same backend, so requests stay same-origin. Example (nginx):
   ```nginx
   server {
     server_name admin.temuvibe.com;
     root /srv/admin-frontend/dist;
     add_header X-Robots-Tag "noindex, nofollow" always;
     location /api/ { proxy_pass http://backend:8000; proxy_set_header Host $host;
                      proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
                      proxy_set_header X-Forwarded-Proto $scheme; }
     location / { try_files $uri /index.html; }
   }
   ```
   `temuvibe.com` keeps serving `frontend/dist` exactly as today; the organizer build contains no
   admin code.
4. **Cookies:** the session cookie has no `Domain` attribute, so it is host-only. Signing in on
   `admin.temuvibe.com` creates a separate session from `temuvibe.com`; keep it that way. Never
   widen the cookie to `.temuvibe.com`.
5. **CORS/Origin:** if the proxy forwards the original `Host`, same-origin writes pass. Otherwise
   add `https://admin.temuvibe.com` to `CORS_ORIGINS`.
6. **Optional hardening:**
   - restrict the admin host by IP allow-list or SSO at the edge (an extra layer; the server-side
     role checks stay);
   - send `X-Robots-Tag: noindex` and a strict CSP on the admin host;
   - shorten `ADMIN_SESSION_MAX_AGE_HOURS`.

## Before production

- [ ] Choose who the first super admin is and provision them with the CLI on production.
- [ ] Generate the production `MFA_ENCRYPTION_KEY`, store it in the secret manager, and back it up
      separately from database backups. Decide who may run `admin reset-mfa`.
- [ ] Use `RATE_LIMIT_BACKEND=database` (already required in production), so MFA attempt limits
      are shared by every worker.
- [ ] Merge the Alembic heads when this branch meets `feature/add-dashboard` (see Migrations).
- [ ] Set up a backup job and restore tests that call `app.cli ops record`; until then Operations
      says *Not monitored*.
- [ ] Add an external uptime probe for published invitations and link it via `ADMIN_OPS_LINKS`.
- [ ] Configure DNS, TLS and the proxy for `admin.temuvibe.com`, then verify cookies and `Origin`
      on the real host.
- [ ] Review the bot list against production traffic, and update the privacy notice to mention
      aggregate page-view counting.
