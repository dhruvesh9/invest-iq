# Invest IQ UI polish — 6 November 2026

This release implements the layout audit while preserving Magnetic Clarity colors, logo, fonts and financial workflows.

## Changes

- Shared scaled 14px action text; existing spacing roles for card, section, field and action gaps.
- Shared chat-history styling on the main Invest IQ page and overlay. Native history menus follow their trigger while the page scrolls; keyboard focus stays inside the list.
- Main investor content stacks at 1000px. Header and sidebar visibility rules remain separate.
- Compact Invest IQ introduction and metrics. Plans follow the chat directly. Active context editing moves into the main column and returns to its saved location after save/cancel.
- Email login comes first on mobile. Non-working provider previews are grouped under a labelled disclosure.
- Admin navigation shows the current page. Conversation review comes before account management. Access forms use visible Manage access disclosures; lock state and limits remain visible.
- Stored profiles use labelled fields, with the raw record available separately.
- Evaluation results use the shared page/card hierarchy and one-decimal percentages. Detailed timestamps and evaluation limitations remain available.
- Theme-aware plan badges and privacy disclosure; less duplicate bottom spacing.

## Verification

- Python suite: 68 tests, 6 database-specific skips; no failures.
- JavaScript suites: chat rendering, history picker, navigation and tooltips passed.
- Browser smoke: offline multi-turn chat, saved context and editing placement, reminders, admin profile reset, timed lock/unlock, preferences and empty-chat reuse passed. Added IQ history checks at 320/390/768/1024/1440.
- Navigation smoke: investor/admin routes, login/logout and English/Hindi keep the same document; persistent header/companion identity remains stable.
- Local screenshots: guest, investor, admin and overlay routes at 1440/1024/768/390, plus Hindi/larger-text/dark variants. Synthetic SQLite fixtures and offline AI; not a claim about live LLM output or production latency.

The full audit and screenshot evidence remain in the local workspace under `docs/ui-layout-audit.md` and `design-plans/evidence/`. Large screenshot sets are not application runtime assets.

## Vercel rollout

No new environment variables, dependencies or database migrations are required. Keep the current Vercel root directory (`mvp`) and production environment settings. Deploy the commit through the existing GitHub connection. Verify `/login`, `/dashboard`, `/invest-iq`, `/admin/chats` and `/admin/continuity-evaluation` after deployment. Existing live AI settings remain unchanged.

## Dark mode and focused interview follow-up

- Completed dark text/surface pairs for tables, date tiles, fund avatars, status pills, filters, SIP controls, charts, hints, hover states, placeholders and assistant details. Light mode remains unchanged.
- Added `account_components.html`: shared dialog shell and action row for profile, password and the context interview. Account actions now have consistent spacing and wrapping.
- The interview opens in a centered native modal with background blur. Each question resets internal scroll and receives focus. Loading has a prominent rotating progress heading and a clear in-progress caption. Timers stop on completion/error/dismissal/navigation; stale question responses do not reopen a dismissed interview.
- Reviewed follow-up wording now names the selected topic: budget, payment, returns, goal or portfolio. Replaced the unexplained context counter with a plain section label.
- Kept the shared top demo disclosure. Removed repeated sample/fictional wording from routine labels and changed streaming progress to “Reviewing your account…”. Source dates, illustrative chart labels, shared-account password warnings, read-only transaction limits and model/data provenance remain accurate.
- Explicit portfolio-summary quick prompts now use reconciled holdings, SIP counts and deterministic calculations. They require no saved profile or LLM call. Failed total checks block the summary. Technical AI failures retain the known account date and no longer ask generic “more context” questions for unrelated workflow failures.
- Validation: 72 Python tests, 6 database-specific skips; four JavaScript suites; browser regression including lock/unlock and interview save/restore; delayed interview loading/scroll checks; dark-mode desktop/mobile text/surface scan across guest/investor/admin routes and account dialogs. The scan approximates composited CSS colors and is not a full accessibility certification.
- No new dependencies, environment variables or migrations.

## Efficient routing and transparent saved context

- Added a local-first router, a separately configured fast classifier, and the existing main reasoning workflow. Obvious arithmetic/trivia, greetings, advice boundaries and exact account/context lookups avoid model calls. Ambiguous input receives one bounded classifier call; uncertainty/timeouts do not escalate to the main model.
- Added a read-only “what do you know about me?” report with owned context, goals, dated holdings/SIPs, review dates and preferences. Generated claims must match saved answers. Other users' contexts remain excluded.
- Benchmarked 100 questions through each classifier configuration: tuned GPT-5 nano minimal 95/100; GPT-5.4-mini low 98/100; GPT-5.4 medium 98/100. Default and local recommendation: mini-low routing, existing main GPT-5.4 medium preserved. Existing deployment environment overrides remain effective.
- The selected configuration passed the separate 30-case end-to-end scenario set. The older 30-case financial dataset scored 22/30; failures remain recorded in `evaluation/latest.json`. That suite uses older intent labels; it also includes three blocked responses. No blocked safety drafts were displayed. These results are distinct and must not be combined into a claimed 100% quality score.
- Strengthened lavender ambient backgrounds in both themes, with stationary gradient layers for gentle parallax-style depth. Touch/reduced-motion modes use normal scrolling. Dark hover states now define their own readable background/text pairs.
- Admin AI evaluation shows the classifier benchmark and routing regression separately from the financial golden set. Full model-selection evidence and configuration: `docs/AI_ROUTING.md`.
- Verification: 79 Python tests (6 database-specific skips), four JavaScript suites, desktop/mobile light/dark screenshots, owned-context isolation, dark hover checks and live model evaluations. No database migration or new dependencies.
