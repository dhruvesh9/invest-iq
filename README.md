# Invest IQ

A FastAPI/SQLite investing education and SIP support app. It keeps the portfolio,
SIP pages and account controls alongside a contextual AI companion. This is a
functional student MVP with fictional accounts, not a brokerage or adviser.

UI authority: [Magnetic Clarity](../research/design/stitch_ai_design_system_and_prompt_playbook%20%281%29.md).
Inter and Plus Jakarta Sans are served locally with their OFL licences.

## Start locally

The app loads `mvp/.env` automatically, without replacing explicit shell settings.
From `mvp/`:

```sh
.venv/bin/python -m app
```

Open http://127.0.0.1:8000. The command starts Uvicorn with local hot reload.
Stop an existing server first if port 8000 is in use. If your shell exports
`AGENT_MODE=offline`, unset it or use `AGENT_MODE=openai .venv/bin/python -m app`.

Fresh setup:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e .
cp -n .env.example .env
```

Set these values in `.env` for live AI:

```dotenv
AGENT_MODE=openai
OPENAI_API_KEY=your-server-side-key
OPENAI_MODEL=gpt-5-mini
OPENAI_REASONING=medium
AGENT_TIMEOUT_SECONDS=60
COOKIE_SECURE=false
NEWS_ENABLED=true
ADMIN_DEMO_PASSWORD=choose-a-private-demo-admin-password
```

Do not commit `.env`. Live AI requests incur provider charges. Offline mode uses
reviewed templates and local rules; it makes no AI-quality claim.

Investor logins: `demo1@example.com` to `demo10@example.com`; password `demo@123`.
Admin login: `admin@example.com`, with `ADMIN_DEMO_PASSWORD` from your local `.env`.
Full account list and sign-in help: [Login guide](docs/LOGIN_GUIDE.md).

These are public fictional fixtures, not real investor accounts. Registration,
social login and financial transaction controls remain labelled previews.

## What works

- Portfolio summary using deterministic sample-cost/value calculations and the
  dated NAV snapshot. The difference from fictional sample cost is not verified
  contributions, unrealised returns or historical fund performance.
- An AI-selected support workflow for financial constraints, market understanding,
  expectations, payment issues, goals and unclear requests. The agent selects
  contextual follow-up questions and relevant optional action steps.
- A wide desktop chat overlay, full-screen mobile chat, saved conversations,
  accessible styled history pickers, source links and visible response checks.
- `/invest-iq`: a dedicated conversation, action plans, completion tracking,
  feedback, optional in-app check-ins and the adaptive context interview.
- One-question-at-a-time interview with radio cards, multiple selections and free
  text. The LLM selects the next reviewed question using previous answers. Users
  can skip, review and change answers before saving.
- Saved profile/context in SQLite, reused across conversations. AI selects relevant
  statements; code validates their source answers and groups exact statements
  into stable preferences, goals and current circumstances. It does not invent a
  personality or infer risk tolerance from age. Updates happen when requested.
- Ten fictional investor personas aged 21–30 and 246 simulated instalment records,
  with one- to twenty-month histories, plus explicit missing-history scenarios.
  These fixtures are not research findings and do not reconcile to holdings.
- Optional dated RBI and US Federal Reserve policy headlines, shared daily DB
  snapshots, background refresh, and fund-news storage separate from market news.
- Server-side keys, account/workspace access checks, origin checks, request limits,
  and persisted conversation/evaluation metadata. No model tokens are displayed
  before checks finish.

## AI quality gate

The model reasons about workflow, missing context, relevance and question/step
selection. Financial explanations are rendered from reviewed content, account
values from deterministic calculations, and news from attributed dated headlines.
The gate validates quotes against user messages, step/source references and exact
rendered content. A separate model call reviews relevance, safety and uncertainty.
An explicit investment-decision request uses a reviewed refusal without a paid call.
Failed gates display a reviewed fallback; provider failures use a safe error message.
These checks can miss errors and are not a guarantee of accuracy.

The current 30-case live run passed **28/30 (93.3%)** with **30/30 intent matches**.
Two responses failed uncertainty checks and used reviewed fallbacks. There were
zero safety-draft blocks in that run; this does not prove absence of safety errors.
The labels are draft engineering labels, not independent human validation.
Factuality is not separately scored. Results and earlier failures are retained in
`evaluation/`; admin can inspect `/admin/continuity-evaluation`.

```sh
.venv/bin/python -m evaluation.run         # offline integration checks
.venv/bin/python -m evaluation.run --live  # paid provider regression
```

## Admin controls

After admin login, use the dashboard links or **My account** menu:

- `/admin/profiles`: inspect answers and the generated profile. Reset deletes
  saved interview answers and their generated summary for the selected workspace.
  Existing chats, action plans and reminders remain. Reads and resets are audited.
- `/admin/news`: inspect persisted daily snapshots and fund-specific records;
  **Reload today’s feeds** bypasses the short memory buffer and replaces today’s
  DB snapshot; delete a selected date with confirmation. Earlier dates remain
  until explicitly deleted. Changes are audited. Refresh has a short rate limit.
- `/admin/continuity-evaluation`: inspect measured results and individual cases.

## News and reminders

News requires no feed API key. RBI and Federal Reserve RSS releases provide
limited official India/US policy coverage, not stock prices, complete market news,
FII/DII data or verified fund exposures. Only dated headlines within seven days
are retained. Feed failures and absence of recent news are displayed honestly.
Current news cannot explain an older sample valuation. No direct fund impact,
market forecast or investment instruction is generated.

Locally, the running app checks for a new daily snapshot hourly. On Vercel, a
protected daily cron refresh replaces the background loop. Successful daily snapshots
are reused across users; failed retrievals can retry after an hour. The admin can
refresh immediately. A stopped or sleeping app cannot run background refreshes.
The `fund_news` table links exact full scheme-name mentions only; it can be empty.
Generic policy headlines are never labelled as news about a specific fund.

Check-ins are consent-based, in-app dates shown when the user returns. There is no
email/push scheduler and no real-time transaction monitoring.

## Tests

```sh
AGENT_MODE=offline .venv/bin/python -m unittest discover -s tests -v
node tests/test_chat_view.cjs
node tests/test_navigation.cjs
node tests/test_conversation_picker.cjs
node tests/test_tooltips.cjs
```

The latest complete run passed 45 Python tests and all four JavaScript suites.
The separate browser check passed at 320, 390, 768 and 1440 px, including context
saving, chat restore, check-in cancellation, modal history wrapping, keyboard
picker controls, and admin profile reset. It uses fictional data and offline mode.

Optional browser check (requires Playwright and Chromium):

```sh
.venv/bin/python -m scripts.browser_check
```

Live journey, profile and feed checks are saved under `evaluation/`. The browser
scripts use Playwright’s installed Chromium (`python -m playwright install chromium`).

## Persistence and deployment

Choose the database in `mvp/.env`. Both backends use the same application workflows.

For local SQLite:

```dotenv
DATABASE_BACKEND=sqlite
DATABASE_PATH=.local/mvp.sqlite3
```

For Neon PostgreSQL:

```dotenv
DATABASE_BACKEND=postgres
DATABASE_URL=postgresql://YOUR_POOLED_CONNECTION
DATABASE_URL_UNPOOLED=postgresql://YOUR_DIRECT_CONNECTION
```

Use the pooled URL for requests and the direct URL for startup migrations. Both
URLs must point to the same database and branch. Keep Neon's SSL settings from
the supplied URLs. SQLite mode ignores both URLs. An invalid backend or missing
PostgreSQL URL stops startup; it never silently falls back to a local database.
Install the updated requirements, then start normally:

```bash
.venv/bin/python -m pip install -e .
.venv/bin/python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**No manual SQL is needed.** Local startup (or the Vercel build step) creates the
schema and seeds 10 fictional
investors, the admin account, portfolios, SIPs and 246 simulated instalments.
Investor logins are `demo1@example.com` through `demo10@example.com`, password
`demo@123`. Set `ADMIN_DEMO_PASSWORD` for `admin@example.com`.
News is fetched separately when enabled; feed failures and empty fund-news results
are reported rather than filled with invented headlines.

PostgreSQL migrations live in `app/migrations/postgres/`. Initialization applies numbered
SQL files once, records their checksums in `schema_migrations`, and runs migrations
and initial seeding within a transaction and a shared advisory lock. A failed
migration rolls back; changing an already-applied migration stops startup. Add a
new numbered file for future PostgreSQL changes. Existing SQLite upgrade logic is
retained. Demo seed markers prevent duplicates and preserve chats, profiles,
preferences and changed investor passwords on restart. Admin credentials remain
managed by `ADMIN_DEMO_PASSWORD`.

Switching backends selects a **separate database**. It does not copy existing local
chats or profiles to Neon and does not delete the SQLite file.
In this public demo, chats and profiles are scoped to the account **and browser
workspace**, so people sharing the public fixture login cannot read each other's
context. The workspace cookie lasts 30 days; clearing it loses access to that
workspace. Production identity/recovery is not implemented. Do not enter real
investor data.

Run the normal regression suite with `python -m unittest discover -s tests -v`.
Optional PostgreSQL integration tests require a separate Neon test branch. Put
`TEST_DATABASE_URL` and `TEST_DATABASE_URL_UNPOOLED` in a private
`.env.postgres-test`, then run:

```bash
.venv/bin/python -m scripts.postgres_check
```

Those tests write data and change demo credentials on the selected test database.
Do not point them at production. They cover startup seeding, restart persistence,
transaction rollback, foreign keys, concurrent chat creation and quotas, migration
checksums and rollback, news persistence, HTTP conversations, profiles and admin
role controls. They use offline AI, so they do not make paid model calls.

The Dockerfile includes the migration SQL, assets, fixtures and evaluation reports.
For SQLite hosting, use one worker and persistent storage for `DATABASE_PATH`.
For Neon hosting, configure both database URLs as server secrets. Use HTTPS with
`COOKIE_SECURE=true`. `vercel.json` selects Singapore (`sin1`), runs migrations and
demo seeding during build, sets the AI function timeout, and schedules a daily
news refresh. Runtime initialization and the hourly news loop default to off on
Vercel; both remain enabled locally. Remove any old Vercel overrides that force
`DATABASE_AUTO_INIT=true` or `NEWS_BACKGROUND_ENABLED=true`.

Set `CRON_SECRET` in Vercel Production to the private value in `mvp/.env`. The
scheduled endpoint rejects requests without its bearer secret. The admin refresh
button remains available. Keep the Root Directory set to `mvp`, enable Fluid
Compute, and allow the checked-in build command to run. Do not replace it with an
empty build command. Use a separate database branch for preview environments.

See [Performance investigation](docs/PERFORMANCE.md) for evidence and limits. The
public deployment was measured before these changes; the revised Vercel build,
CDN promotion and production latency still need verification after deployment.

## Account controls and chat administration

The compact header exposes EN/हिन्दी, a light/dark toggle and three text sizes.
Preferences persist per account/browser workspace. Core UI and reviewed reply
content have Hindi translations; source headlines, scheme names and older saved
messages retain their original language. The account menu contains Edit profile,
Change password and Log out, with no duplicate portfolio navigation. Profile and
password changes use dialogs; there is no separate Settings page. Display-name
changes stay in this workspace. Password changes affect the shared demo login and
invalidate its other sessions. The admin password remains environment-managed.

`/admin/chats` provides redacted chat review, manual sensitive/low-signal/exploit
flags, selected-chat deletion, empty-duplicate cleanup, per-user daily AI limits,
one-hour/day/week locks and a manual-release lock. Timed locks expire naturally;
only admins can release them early or clear a manual-release lock. Limits and
locks apply to both chat entry points, context-question calls and profile synthesis.
Users can still read the portfolio. Moderation signals do not trigger automatic
punishment; admin decisions and deletions are audited. Local redaction is not a
guarantee that all sensitive material is detected.

New-chat creation is atomic and reuses one empty chat per account/workspace.
Older empty duplicates are hidden in history until explicitly cleaned up.
The requested local cleanup removed six empty duplicate records and preserved
conversations with messages. The latest full suite passed **45 Python tests**, all
four JavaScript suites, and browser flows including dark mode, Hindi, larger text,
admin locks and repeated New chat. A live Hindi response also passed its gate.


## Navigation and language rendering

All app routes use the same Turbo client-navigation path: investor tabs, admin
pages, authentication and preference changes. There are no app-triggered document
reloads. Login/logout still validate sessions server-side; account changes clear
page snapshots and replace account-specific controllers. The shared investor
header and companion remain mounted across tabs, preserving the draft.

Every route loads the same styles/scripts. Controllers mount once for their DOM
root and abort requests/listeners when that root leaves. The dedicated page has
its own history-picker instance, preventing duplicate IDs. Saved context is
rendered and seeded in the initial HTML. A stable scrollbar gutter and transcript
height prevent avoidable width/height jumps.

Hindi UI strings are translated on the server before the response is sent.
Language switching waits for the required fonts, then applies the locale and new
content in one render task. Shared dynamic UI uses a preloaded dictionary rather
than a late translation fetch. A brief opacity-only transition respects reduced
motion. Text can still wrap differently between languages and text sizes.

```sh
.venv/bin/python -m scripts.navigation_check
```

The real-browser regression verifies same-document navigation through investor
and admin routes, login/logout, English/Hindi, browser Back/Forward, unchanged
header dimensions, persistent header/companion nodes and preservation of an
unsent chat draft. A direct HTML response contains the translated Hindi heading.

## Technical review follow-up

Runtime dependencies are declared only in `pyproject.toml`. Install with
`python -m pip install -e .`; Docker and Vercel use the same manifest.
Vercel Preview builds skip database mutations by default. Scope production
connection URLs to Production. Deliberate preview migration testing requires
`ALLOW_PREVIEW_MIGRATIONS=true` and separate matching `PREVIEW_DATABASE_URL` /
`PREVIEW_DATABASE_URL_UNPOOLED`; runtime preview URLs must also point to that
isolated branch. A separate-environment deployment build remains to be verified.

Public static assets with `?v=` get immutable year-long browser caching;
unversioned assets must revalidate. CDN promotion options are documented in
[Vercel's FastAPI guide](https://vercel.com/docs/frameworks/backend/fastapi).
The daily cron is scheduled at 00:05 UTC; Hobby's hour-level scheduling precision
still leaves a possible window after the UTC day changes.

The pool waits at most 3 seconds for a slot, retains health checks, and enables
TCP keepalive/user timeouts. Read-only helpers use autocommit; writes remain in
explicit transactions. Migration `004` sets 10-second statement and idle-in-
transaction defaults and a 3-second lock timeout for the migration role in this
database. Application and migration credentials currently share that role.
Role defaults apply to new server sessions: verify `SHOW` through the deployed
pooled endpoint; separately configured application roles need equivalent settings.
The values were verified through the isolated Neon branch's pooled endpoint.
Temporary database failures return 503 with `Retry-After: 3`, without secret details.

`PERFORMANCE_HEADERS=true` enables diagnostic response timing during measurements.
Headers are otherwise restricted to admin requests. Server logs retain sanitized
request timings. For both ordinary-user and admin latency targets, measure actual
Vercel cold, after-idle, warm, and concurrent requests before making p95 claims.


### Shared news and Invest IQ workspace

Invest IQ now separates Conversation, My context and Market context into exclusive
views. A shared GNews feed supplements official policy RSS, with a durable daily
request budget, source-linked tone assessments, private profile relevance and admin
reload/recheck/delete controls. See [NEWS_CONTEXT.md](docs/NEWS_CONTEXT.md) for
configuration, data limits, delayed-news labeling and verification.

## Mentor and public entry

Submit https://pm-nextleap.vercel.app/demo. Visitors can start a separate fictional
workspace without credentials and choose an optional product tour. Admin access
still requires login. See [public demo access and session rules](docs/MENTOR_DEMO.md).
