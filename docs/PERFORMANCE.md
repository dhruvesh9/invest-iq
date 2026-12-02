# Performance investigation — 6 November 2026

The existing app does not need a framework rewrite to address the measured delays.
The deployment region, connection lifecycle and request query pattern are the
first causes to correct. These fixes have not yet been deployed.

## Evidence

The supplied captures show almost all request time in server waiting, with only
1–3 ms receiving response data:

| Request | Captured total |
| --- | ---: |
| `/dashboard` | 13,034 ms |
| `/sips` | 11,261 ms |
| `/admin` | 11,225 ms |
| `/api/admin/profiles` | 8,242 ms |
| `/api/activity-preference` | 6,193 ms |

Independent live requests reproduced dashboard times of 13,210 and 13,255 ms.
The HAR `x-vercel-id` headers contain `bom1::iad1`, identifying the ingress and
US East function region. The configured Neon project is in Singapore.
The supplied runtime logs also show startup and RSS requests attributed to asset
requests. These demonstrate unnecessary function/startup work; they do not prove
that every warm request runs startup.

## Root causes and fixes

1. **Cross-region database calls.** The function ran in US East while the database
   was in Singapore. `vercel.json` now selects `sin1`.
2. **Repeated TCP/TLS connections.** Each `db.connect()` opened a new connection.
   Neon PgBouncer did not eliminate client handshakes. A bounded process-local
   Psycopg pool now reuses them: default maximum 4 per instance, 32 queued waits,
   15-second acquisition timeout, 60-second idle limit and 300-second lifetime.
   There is no cross-request session or authorization cache. Pool health checks
   reject broken connections; context managers commit or roll back before return.
3. **Repeated authentication and preferences reads.** The old dashboard could
   perform four session lookups in one request. Middleware now loads the account
   and preferences together once, with current expiry and role checks.
4. **Startup migrations and shared write locks.** Every new function instance
   checked migrations and seed data under a database lock. This caused needless
   startup work and contention during request bursts. Vercel now runs the same
   idempotent initializer during build; runtime startup does no migration work.
   Local SQLite and PostgreSQL startup initialization remain supported.
5. **Assets behind application middleware.** Vercel does not automatically promote
   static mounts when top-level middleware is present. Explicit CDN promotion is
   now enabled for the reviewed public static directory only. Private routes
   retain authentication and `no-store`. Favicon redirects use the static asset.
6. **News refresh on function startup.** Serverless startup no longer starts an
   hourly RSS task. A secret-protected daily cron job persists the shared feed;
   user-requested news and the admin refresh remain available.
7. **Serial SQL and admin N+1 queries.** Independent portfolio/summary reads are
   pipelined. Invest IQ page reads share a transaction. Admin chat review uses a
   fixed number of queries instead of two additional queries per chat. Login now
   validates credentials and creates its session in one transaction, without
   reducing password hashing strength.
8. **Blocking database work in async routes.** Chat context, quotas, persistence,
   interview reads and RSS persistence run in worker threads. Ordinary reads do
   not call an LLM. No financial response safety gate was removed.

`Server-Timing` and sanitized `request_timing` logs report app time, DB time,
application query count and pool checkouts. Query counts exclude pool health
checks and implicit transaction protocol messages. Server timing covers response
headers, not the full duration of a streamed AI answer.

## Measurements and limits

`evaluation/performance-local.json` records a local TestClient using the real
remote Neon development branch. The client does not include browser-to-Vercel
routing or Vercel cold starts, and AI was offline. This is not a production
before/after speedup claim.

- Ordinary GET requests: 251–818 ms in this run.
- Median GET: 530 ms; maximum GET: 818 ms.
- Investor login: 809 ms; subsequent admin login: 415 ms.
- Request startup with initialization disabled: 26 ms in this process.

The target is sub-second ordinary navigation/API responses after deployment.
Free-tier cold starts, Neon resume, external RSS fetches, and full LLM generation
plus evaluation can exceed one second. No sub-second production guarantee or
concurrency/p95 claim is made from this small sample.

58 local tests passed, plus 6 real-Neon integration tests. Tests include session
revocation, query-count bounds, no database/RSS startup work on Vercel, protected
cron execution, rollback, migration checksums and concurrent quota/chat behavior.
The actual Vercel build and CDN behavior still require a reviewed deployment.

## Before redeploying

- Keep Vercel Root Directory `mvp`; use checked-in build command and Singapore.
- Add `CRON_SECRET` from the private local `.env` to Vercel Production.
- Keep `DATABASE_BACKEND=postgres`, both matching main-branch database URLs,
  `COOKIE_SECURE=true`, `NEWS_ENABLED=true`, and existing AI/admin secrets.
- Leave `DATABASE_AUTO_INIT` and `NEWS_BACKGROUND_ENABLED` unset on Vercel.
- Re-capture authenticated navigation after deployment. Confirm `sin1` in response
  headers, public assets served from CDN, no RSS/startup activity on asset loads,
  and no private-page caching. Measure warm and first-after-idle requests separately.

Remaining scale concerns for review: admin summary still loads response metadata
and browser rows into memory; conversation/item history needs pagination before
larger use. Pool limits are per function instance, not a project-wide connection
cap. These are not measured memory leaks, but they need load testing.

Official references:
- https://vercel.com/docs/frameworks/backend/fastapi (static middleware/CDN and lifespan)
- https://vercel.com/docs/functions/configuring-functions/region
- https://www.psycopg.org/psycopg3/docs/advanced/pool.html

## Review follow-up

The follow-up keeps the health check and adds TCP keepalive plus a 5-second TCP
user timeout. The pool now waits at most 3 seconds with at most 8 queued requests.
Transient failures return a redacted retryable 503. Audited reads use autocommit;
mutations still use explicit transactions. Password hashing runs outside database
connections, followed by a locked credential recheck during session creation.

All database worker calls now use Starlette/AnyIO's shared thread limiter,
including the legacy workspace-adoption write. Admin browser data is limited to
one latest record per user. Admin summary fetches scalar response metadata rather
than complete response JSON. It still performs application-side aggregation and
needs SQL aggregation/load testing for substantially larger datasets. AI history
loads only four recent turns. Continuity pages load at most 100 responses, 100
reminders and the saved profile; older records remain in the database.

Migrations 003 and 004 add query indexes and role/database timeout defaults. The
pooled test endpoint reported statement_timeout=10s,
idle_in_transaction_session_timeout=10s and lock_timeout=3s. Existing server
sessions may need recycling for changed role defaults; verify SHOW on deployment.

Preview builds skip database changes. Explicit opt-in requires separate matching
preview URLs, and rejects normalized production endpoints. Production credentials
must remain scoped to Production; preview runtime connections also need isolation.
Runtime dependencies are now declared only in pyproject.toml; local editable
installation succeeded, and Docker uses that same manifest. The actual Vercel
install/build ordering still needs verification in a deployment.

Versioned static assets get immutable caching, unversioned assets revalidate.
The CDN settings are documented by Vercel; this does not replace a deployment
check. Cron now targets 00:05 UTC; Hobby scheduling precision still leaves a gap.
Diagnostic headers default off except for admins; PERFORMANCE_HEADERS=true is an
explicit opt-in. AI timeout is configured to 60 seconds in the environment, not
20 seconds; maxDuration=180 is retained for generation plus independent evaluation.

`evaluation/performance-review-local.json` is a new local HTTP/remote-Neon sample:
GET median 294 ms, maximum 603 ms. First measured login was 1,060 ms; subsequent
admin login was 589 ms. These are not deployed or cold-start/p95 measurements.
The 26 ms startup number starts after imports and excludes Python/import startup;
it must not be described as a Vercel cold start. Pool warm-up and sequential-client
sampling limits remain. No production sub-second guarantee is made.

Validation: 61 local checks passed in the full run, plus the separately added
bounded-history regression, and 6 pooled-Neon integration checks. The new
regressions cover preview migration guardrails, retryable overload responses,
diagnostic-header opt-in and profile retention under bounded history reads.
Remaining work requires the deployment: verify sin1, CDN routing, build order,
role timeout defaults, and cold/after-idle/warm p50/p95 under concurrency.
