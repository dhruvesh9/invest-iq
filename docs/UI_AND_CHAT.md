## Current navigation update — 5 November 2026

The earlier reload-boundary notes below are historical. All investor, admin and
authentication routes now share Turbo navigation without a document reload.
Account changes clear cached views and dispose account-scoped controllers.
The investor shell and chat remain mounted across all three tabs. All routes
load one shared asset set, including Invest IQ styles and admin controllers.

Hindi is rendered on the server before first paint; client dictionaries are
preloaded for dynamic/permanent controls. Locale changes wait for fonts and
apply with the body render. Saved profile markup/initial data, stable scrollbar
gutters and a fixed transcript viewport remove avoidable asynchronous shifts.
Page transitions only change opacity and respect reduced motion.

Verified with 45 Python tests, four JavaScript suites, the responsive browser
workflow, and the same-document navigation regression covering Back/Forward,
locale switches, authentication, admin routes and preservation of an unsent draft.

# MVP UI and persistent chat — 31 October 2026

UI and UX authority: only the PM's [Magnetic Clarity playbook](../../research/design/stitch_ai_design_system_and_prompt_playbook%20%281%29.md).
Older screenshot-based styles and notes below are historical records, not design
instructions. Font fallbacks and any deviations remain implementation gaps to
resolve against the playbook.

## Turbo Drive navigation — 31 October 2026

Portfolio links now use Turbo Drive 8.0.23 within the existing FastAPI/Jinja
monolith. The same account's header and companion are permanent DOM elements.
The companion retains its conversation, draft and active SSE response during
navigation. Incoming page metadata updates its fund/SIP context and the active
navigation tab. On phones, following a page link closes the full-screen companion
so the destination is visible. The conversation remains mounted.

All scripts load once from the shared head. Page links use delegated handlers;
tooltips bind new controls once per element, and fund charts render after Turbo
visits. There is one usage timer; activity events read the current route. Temporary
menus/tooltips close during navigation. Focus moves to the destination main region
without changing scroll, except for Back/Forward, fragment targets or a focused
companion. A live status announces the destination heading.

Assets have SHA-256 URL versions that update when their files change. Versioned
public assets are cacheable for a year; unversioned assets must revalidate.
HTML and API responses remain no-store. Turbo page snapshots and speculative
prefetch are disabled so account pages are fetched fresh on Back/Forward too.
Login/logout are full document boundaries; a changed account detected in an
incoming response also forces a full load. Direct page URLs continue to work.

The local Turbo bundle needs no CDN, build step or Rails server. Its provenance,
checksum and licenses are in `app/static/vendor/`. A per-response style nonce
allows Turbo's progress indicator under CSP without allowing arbitrary inline
styles/scripts. The progress indicator uses the existing lavender token.

Actual checks: 26 Python tests passed in 20.278s; four Node checks passed (navigation
hooks, chat view, picker and tooltips). Navigation tests cover context clearing and
updates, active tabs, focus/history/mobile hooks and account-change reloads using
DOM stubs. HTTP tests cover permanent markup, reload boundaries, private caching,
public asset 200/304 responses and CSP nonces. All module/script syntax checks
passed; 11 page variants rendered with unique IDs; 12 existing contrast pairs
passed. No paid model calls.

Chromium could not start: sandbox socket operations returned `Operation not
permitted`. Real Turbo page replacement, ongoing stream continuity and visual
smoothness remain unverified in a browser. Local browser checks:

1. Refresh once, log in, then move Dashboard → fund → SIP → SIPs → Back/Forward.
   Confirm no document reload, correct active tab and correct companion context.
2. Keep a draft in chat and navigate. Check that it remains. Start a response and
   follow a portfolio link; confirm the checked answer still arrives in that chat.
3. Open help and charts after several visits. Check for duplicate actions, console
   errors and CSP violations. Test keyboard focus and narrow-screen navigation.
4. Log out and use Back. Confirm no prior account details appear. Log in as another
   account and confirm its chat/context is separate. Repeat after session expiry.

## Lighthouse fixes — 31 October 2026

The companion now uses a `div` with `role="dialog"` and its visible heading as
its accessible name. The previous `aside` did not allow that role. The account
menu's accessible name now matches “My account”; its avatar is decorative.
The shared page head includes a truthful prototype meta description.

Starter prompts and the empty-chat heading wait until initial history loading
finishes. Restoring saved messages no longer removes those elements after first
showing them. The chat log announces its loading state with `aria-busy`.
Removed colour, border and shadow transitions flagged as non-composited; launcher
transform motion and reduced-motion support remain.

Enabled gzip for responses of at least 1,000 bytes. Starlette excludes event
streams, so compression does not buffer chat progress. Private responses retain
`Cache-Control: no-store`. Bumped CSS and app-script asset versions.

Actual checks: 24 Python tests passed in 16.570s. Tests cover metadata and dialog
markup across pages, account naming, compressed HTML/CSS byte round trips and
uncompressed checked chat streams. JavaScript syntax and all three Node checks
(chat view, conversation picker and tooltips) passed. No paid model calls.

Fresh Lighthouse scores and visual layout checks remain pending: Chromium cannot
run in this sandbox. Shared CSS includes styles used on other screens; dashboard
unused-CSS estimates alone do not establish that those rules can be removed.
No-store BFCache diagnostics remain to protect account data. HTTPS-only hosting
headers need verification on the deployed HTTPS origin.

## Styled conversation picker — 31 October 2026

Replaced the visible native select with a Magnetic Clarity pill trigger and a
frosted popover. It uses a labelled 24px chat icon, 14px text, lavender selected
rows, a checkmark, rounded wells and a scrollable list. Long current titles truncate;
list titles wrap. The selected chat remains visible in the trigger.

The original select remains hidden as the integration point for existing scoped
conversation APIs. Busy state disables both controls. Failed switches restore the
current conversation label. Removed the duplicated hidden offline-mode wording.

Supports mouse/tap, arrows, Home/End, Enter/Space via buttons, Escape, Tab and
outside-click dismissal. Listbox roles and selected-state attributes identify the
options. Native popovers render above glass cards; fallback browsers use an anchored
panel. Closing the companion also closes the picker.

Actual checks: 22 Python tests passed in 14.827s; 11 page variants rendered;
JavaScript syntax and the picker/chat-view/tooltip Node checks passed. Picker tests
exercise native and fallback selection, busy/empty state, keyboard navigation,
dismissal and position clamping with DOM stubs. Actual browser visual and assistive
technology checks remain pending. No model calls.

## Companion declutter — 31 October 2026

- Short header and mode badge. Mechanism details live in contextual help; offline
  rules and pending live evaluation remain clearly labelled.
- Chat picker and New chat remain. Routine save/restore status is screen-reader
  text; actionable errors still display. The page context remains visible.
- Starter prompts show only in an empty conversation. Short composer and footer.
- Each answer keeps its first paragraph visible. Further paragraphs, data dates
  and sources are under an expandable Details/Sources control. Checked, Needs
  detail or Not verified stays visible. Checked details explain that checks are
  not an accuracy measurement. Full stored messages and provenance remain intact.
- Route links are primary actions; SIP choices retain fund, amount and debit day.
  Choosing a SIP displays its label instead of repeating the question. On reload,
  successful route selections are identified from the previous clarification's
  choices. Other stored turns keep their original text.
- Restored chats show their latest four turns, with older messages in a closed
  disclosure. History is not deleted. Existing controls remain accessible on expand.
- No agent prompts, rules, account data or saved response payloads were changed.
  Existing response coverage and routing limitations still require separate work.

Actual checks: 22 Python tests passed (14.977s); 11 page variants rendered;
JavaScript syntax, tooltip tests and `node tests/test_chat_view.cjs` passed.
Chat-view checks cover retained full rules/dates/sources, visible fallback state,
route/choice callbacks and restored selection labels. Browser visual verification
remains pending. No model calls.

## Contextual tooltips — 31 October 2026

Repeated sample/demo explanations now use a shared info button with short text.
Applied to chart provenance, portfolio values, account scenarios, scheduled SIPs,
SIP totals/payment snapshots, fund figures, sign-in previews and admin fixtures.
The prototype/non-advice banner, simulated chart legend, unavailable payment data,
read-only controls, privacy notice and admin browser provenance remain visible.

The bubble uses Magnetic Clarity's lavender palette, dark ink, 14px body text,
rounded surface and ambient shadow. Buttons retain a 24px icon and visible label.
Hover or focus opens help; tap/click pins or closes it. Escape, outside clicks,
scroll and resize dismiss it. Text is associated with its button through
`aria-describedby`. The native popover top layer avoids glass-card clipping;
older browsers use a fixed-position body portal. Position is clamped to the viewport.
Tooltips add no document flow height and contain no interactive content.

Actual checks: 22 Python tests passed in 14.879s; JavaScript syntax checks passed;
11 page variants rendered successfully. `node tests/test_tooltips.cjs` passed for
native and fallback paths: hover, focus, tap, Escape, outside click, resize,
text switching and viewport positioning. These use DOM stubs, not a browser;
full browser visual and screen-reader verification remains pending. No API calls.

## Current visual system: Magnetic Clarity — 31 October 2026

Applied the PM's `research/design/stitch_ai_design_system_and_prompt_playbook (1).md`
to the existing light-mode screens. This section supersedes the earlier visual
palette and contrast figures below.

- Replaced accumulated CSS overrides with shared design tokens and component rules.
- Added lavender/peach/sky ambient backgrounds, frosted white cards, 20px card
  radii, 14px inner wells, segmented pill navigation and tabular numerals.
- Used dark navy text on pastel surfaces, peach login buttons, lavender primary
  buttons, and distinct labelled edit/skip/cancel controls. Hover, pressed,
  disabled and keyboard focus states remain explicit. Touch controls use a
  minimum 44px target, above the playbook's 38px visual button height.
- Added shared decorative dual-tone SVG icons and the playbook's compass orb with
  a full pastel aura ring. Updated the favicon to match. No external image service.
- Kept all existing routes, field IDs, assistant hooks, disclosures and action
  names. No changes to Python, database, agent logic or JavaScript.
- News context still uses its fallback. At the PM's later request, fund charts now
  use distinct seeded demo curves with an explicit simulated-data label. They are
  not actual NAV histories or returns and never enter agent context or calculations.
  Did not add the playbook's sample step-down/pause features, returns, streaks, unit
  claims or evaluation badges.
- Font stacks specify Plus Jakarta Sans for headings and Inter for body/numbers.
  No font files are installed: the font download failed because DNS is blocked.
  The current rendering uses local fonts if available, otherwise system fallbacks.
  External font dependencies and CSP changes were not introduced.

Actual verification:

```text
.venv/bin/python -m unittest discover -s tests -v
Ran 22 tests in 15.240s
OK
node --check mvp/app/static/app.js
exit 0
```

A temporary offline render check passed for 11 page variants: login, register,
dashboard, both SIP filters, SIP details and its three control destinations, fund
and admin. It checked successful responses, unique IDs, decorative SVG semantics,
retained chat hooks and no investor assistant on admin. Twelve source-color
contrast pairs passed 4.5:1; solid login normal/hover/pressed were 7.61/6.63/5.77:1,
primary buttons 10.51/8.76/7.21:1 and disabled labels 5.10:1. These calculations do
not certify contrast over every translucent layer or full accessibility compliance.

Full browser visual and interaction verification is still pending because the
sandbox browser could not run in earlier attempts. Responsive rules cover mobile
and desktop; they have not received a new rendered screenshot review. No paid API
calls were made. The stylesheet URL is versioned to refresh previously cached CSS.

## Follow-up: interaction-state contrast correction

The generic `button:hover` rule was more specific than `.primary-link`, changing
filled login/register buttons to a pale background while retaining white text.
The generic hover now uses low-specificity `:where()`. Primary, secondary,
launcher, menu, link, focus and disabled states have explicit colors. Disabled
buttons keep opaque, readable labels. Login displays “Logging in…” while busy and
restores its label on failure; Send exposes its busy state to assistive technology.

Actual checks: `node --check mvp/app/static/app.js` passed. Calculated text contrast:
primary normal 5.81:1, hover 8.08:1, pressed 10.83:1, disabled 5.58:1, secondary
hover 8.71:1, launcher hover 9.80:1. These are source-color calculations, not a
completed interactive browser audit. The previously recorded browser restriction
still applies. No model calls or backend changes were needed for this correction.

User-requested work: restore chat after refresh with separate conversation IDs;
use supplied Groww screens as layout references; add a favicon; add dummy login,
registration, social and passkey interfaces.

## Implemented

- Compact navigation, white surfaces, thin borders, green accents, portfolio table,
  SIP lists, fund page and SIP details with control destinations and a status timeline.
- Dashboard and SIPs are the two main navigation items. The redundant “Ask companion
  AI” navigation item was removed after PM feedback. The assistant remains prominent
  on the dashboard; contextual links from fund/SIP pages lead to it.
- Own branding, fictional account data and an original SVG favicon. Reference
  screenshots are not served publicly or used as financial-data fixtures.
- DB schema version 2 adds conversations and conversation_messages separately from
  login sessions. Conversations belong to a browser workspace and selected demo
  user. An HttpOnly workspace cookie allows the same browser to reopen its history
  after logout/login. Clearing that cookie loses workspace access.
- Existing surviving session-bound messages are copied without deleting originals.
  Migration is idempotent. A legacy authenticated browser is assigned a workspace
  cookie on its next request so migrated chats remain accessible.
- UI restores its selected conversation, supports New chat and lists previous chats.
  Restored clarification buttons retain the question they belong to.
- Demo emails `demo1@example.com`–`demo10@example.com`, all using `demo@123`.
  Credential hashes stay out of portfolio and account-list API responses.
- Registration saves nothing. Social/passkey controls explicitly report that no
  external authentication took place. Each investor login opens its own account; there is no account selector.

## Actual checks

```text
.venv/bin/python -m unittest discover -s tests -v
Ran 19 tests in 10.264s
OK

node --check mvp/app/static/app.js
Exit code 0
```

Added coverage for reload/history retrieval, independent conversations, account
and browser isolation, legacy-history migration, route rendering and fixture login.
No paid model calls. Existing assets and page templates render through HTTP tests.

Attempted Chromium desktop/mobile screenshots. Both Chrome and headless shell were
blocked by sandbox socket operations (`Operation not permitted`). Static HTML
previews were generated, but no visual inspection is claimed. Check the actual
browser at desktop/mobile widths before calling the design validated.

## Still pending

- Historical NAV ingestion and actual fund graphs. Only a dated NAV snapshot is
  available; the chart area explicitly says data is pending.
- User-confirmed demo action forms. Current controls remain destination previews.
- Real model evaluation, personal news context, deployment and user tests.
