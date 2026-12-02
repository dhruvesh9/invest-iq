# Investor access, admin metrics and activity — 31 October 2026

## Access

Each investor email maps to one sample mutual-fund account. Login is required for
dashboard, fund and SIP pages and account/chat APIs. User-ID sign-in, account
selection and the public account-list API were removed. Anonymous page requests
redirect to login; APIs return 401. Investors cannot reach admin APIs (403).

Emails: `demo1@example.com` through `demo10@example.com`; shared password:
`demo@123`. Names in order: Jayesh, Abhinav, Lovely, Pathika, Sachin, Shrija,
Aarav, Meera, Rohan, Ananya. Names are display fixtures; portfolios and activity
are fictional and must not be represented as participants' real financial records.

Admin is `admin@example.com`. The requested local password is in ignored `mvp/.env`
as `ADMIN_DEMO_PASSWORD`. Password hashes are stored in the database; credentials
are not exposed by profile APIs. Load `.env` before server startup. The initial
admin cannot log in until its password has been configured. This is a student
prototype, not hardened identity management for real financial accounts.

## Drawer and readability

One shared, initially closed assistant opens from a floating Ask AI button.
Desktop uses a right-hand drawer; mobile uses the full screen. Close/Escape,
keyboard focus, mobile Tab containment, remembered open state and reduced-motion
styles are implemented. Saved conversations remain available across portfolio
pages. Server-checked fund/SIP context does not bypass entity clarification.

Body text is 15px; primary conversational text 14px; secondary text generally
13px, metadata 12px. Status is conveyed in words rather than color alone.
Calculated contrast pairs: body/white 10.46:1; secondary/white 5.36:1;
green links/white 5.81:1; launcher white/green 7.72:1. These checks do not establish
complete accessibility compliance. Chromium rendering remains blocked by sandbox
socket restrictions; desktop/mobile visual checks need the user's browser.

## What admin sees

`/admin` is read-only, role-protected administration:

- Completed turns, checked-template rate, clarification/fallback counts, technical
  agent failures and median completed response time. These are operational
  outcomes, not semantic accuracy or retention success. Correct fallback is useful.
- Question categories and scope-review counts for advice/unsupported intents.
  Classification can be wrong; no automatic penalty or ban follows a flag.
- Names, demo emails and sample portfolios. Account-detail reads leave an audit row.
- Optional page/key-action events, observed sessions and approximate active time.
- Basic browser context with a provenance label. Without reported data, sample
  profiles are marked synthetic and never added to captured usage counts.

`/api/admin/summary?mode=offline` or `mode=openai` separates model modes. Older
outputs without intent metadata remain unclassified. Admin summary/profile APIs
do not expose full questions, answers, passwords, browser workspace IDs or session
tokens. There is no impersonation, trading or mutation tool for admin.

## Optional activity collection

Activity sharing is disabled by default for each login. The page discloses data
use and offers an opt-in checkbox. Disabling it stops optional activity collection;
it does not delete already saved records. Chat history and operational response
counts are still stored to support the app and its evaluation.

Allowed events: page view, chat open/close, SIP-control open, AI-route click and
heartbeat. No general DOM click text, form values or keystroke contents are stored.
Activity payloads reject extra fields and unowned SIP targets. Events are limited
to 120 per session per minute. Browser data is restricted to family, OS, viewport
width/height, viewport layout bucket, timezone and language. Full user-agent
strings, fonts, GPU identifiers and IP addresses are not fields in app analytics.
Hosting/access logs are a separate deployment consideration.

Visible/recently-used pages send a heartbeat about every 15 seconds. Reported
active time is capped and not the same as total logged-in time or proof of
attention. Browser/OS detection is approximate; layout width does not establish
the physical device type. Reported data is client-supplied, not independently
verified. Analytics is not a monitoring or abuse-detection guarantee.

## Before external testing

Choose and implement retention/deletion handling, explain hosted data processing
and model-provider use, verify the deployed HTTPS/cookie configuration, and
review access and export requirements. No GDPR-compliance claim is made.
Minimisation, limited access, transparency and storage limits are relevant design
principles, but do not by themselves establish legal compliance. See the
[European Commission's principles](https://commission.europa.eu/law/law-topic/data-protection/information-business-and-organisations/principles-gdpr_en).

No paid API calls were made for this work. Tests cover authentication/roles,
conversation isolation, ownership, analytics opt-in, payload limits, admin metadata
without raw prompts, synthetic/reported browser labels, and existing agent guards.
