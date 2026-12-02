# Public mentor demo

Submit **https://pm-nextleap.vercel.app/demo**.

The page offers **Start guided tour** and **Explore on my own**. Neither requires
credentials. The optional six-step tour covers the portfolio, SIP controls,
conversation, saved context, market news, and response checks. Use Back, Skip,
Escape, or Finish. Replay from **My account → Product tour**.

The tour changes pages through the existing Turbo navigation. It does not submit
AI questions, change investments, or consent to reminders. Its final example
runs only when the visitor presses **Try portfolio summary**. The response-check
panel belongs to the actual answer; the tour does not invent a passing result.

## Runtime accounts

On first entry, the server creates one investor account from a randomly chosen
Indian account template. There are 12 templates, with monthly SIP commitments
from ₹1,000 to ₹1,00,000. They cover different income levels, household costs,
cities, occupations, ages from 22 to 30, and genders. They are deliberately
fictional examples, not survey results or a representative population sample.
The app does not infer personality, risk tolerance or goals from demographics.

The new account has its own opaque investor, SIP and payment IDs. Its monthly
SIP total matches the planned commitment. Successful instalments reconcile to
invested cost; missed and failed instalments do not add to that cost. The
contribution chart uses that recorded ledger, not a generated NAV curve. Average
purchase prices are scenario assumptions, not verified historical NAVs.

The database stores the reusable templates separately from visitors' private
workspaces. It does not assign visitors a shared existing login. Funds and dated
NAV records remain shared reference data, as does the persisted news feed.
Account background is available in My context and the read-only context report.
Original credential-account IDs stay internal so existing saved history remains
valid. Old email aliases also continue to work; see `LOGIN_GUIDE.md`.

Each visitor has their own user ID, workspace, conversations, interview answers,
preferences, reminders, and AI allowance. A second browser profile or incognito
session gets a separate account. Several tabs in one browser share its session.
The fictional persona does not describe the real visitor.

## Session and access controls

- Tokens use 32 random bytes and only their hashes are stored in the database.
- Session and workspace cookies are HttpOnly and SameSite=Lax. Vercel forces
  Secure cookies; local HTTP remains supported.
- Public sessions expire after **30 minutes without an app request** or **24 hours
  total**, whichever occurs first. Optional activity heartbeats, health checks,
  and opening the demo landing page do not extend idle access. Ordinary activity
  updates the database timestamp at most once per minute.
- Logout deletes the server session and removes the demo cookies.
- A workspace cookie alone cannot restore a session after logout or expiry.
  Pressing Explore after expiry creates a fresh workspace, not access to old chats.
- Reopening an active demo reuses its account and session. It does not reset usage.
- Guests have no password. They cannot set a password, change role, open admin
  routes, or access another visitor's records through user-supplied IDs.
- Mutations require JSON and reject a different Origin. Existing server-side
  ownership checks, answer gates, moderation, locks, and global AI limits apply.

This is anonymous access to fictional investor data, not identity verification
or a production banking login. Anyone with an active session token can use that
session. Do not enter real financial identifiers or sensitive personal details.
The project administrator can review stored content as disclosed by the app.

## Cost and storage bounds

Each generated user starts with 40 AI requests per day. Existing global request
limits still apply across users. The default new-account cap is 100 per UTC day;
`PUBLIC_DEMO_DAILY_START_LIMIT` can lower it. No new environment variable is
required. A visitor who deletes cookies can obtain another allowance until the
shared cap is reached. These limits bound demo use; they are not bot identity
verification. A higher-risk public launch would need stronger abuse protection.

Session expiry is access expiry, **not deletion of stored chats or profiles**.
Existing admin tools can review and clean up content. Expired session rows are
removed when a new public session is created. Automatic deletion of all old guest
accounts is not included, so stored guest rows will grow with new visitors.

## Deployment and checks

Migration `006_public_demo_workspaces.sql` adds workspace and last-activity
records. Migration `007_investor_backgrounds.sql` adds the template and account
background tables. The existing initializer populates the 12 templates. The existing production build migration step applies it. SQLite creates
the same table on initialization. Existing credential and admin logins remain at
`/login`; anonymous investor page links now open `/demo`.

Run from `mvp/`:

```sh
.venv/bin/python -m unittest discover -s tests -q
.venv/bin/python -B scripts/mentor_check.py
```

The browser check uses a temporary SQLite database, offline AI, and no news
provider requests. It covers four widths, both themes, Hindi with larger text,
all tour steps, optional question submission, navigation, isolation and logout.
Screenshots and its result are under
`design-plans/evidence/mentor-demo-2026-11-07/` at the repository root.

## Interface disclosures and help

The persistent header notice and the first tour step disclose the example account.
Other screens use normal product labels. Dated source information, read-only
transaction previews, financial boundaries and the AI-check limitations remain
accurate. The tour notice stays visible until the visitor advances; it does not
flash or blink.

Tooltips are retained for four specific explanations: portfolio calculations,
the active-SIP monthly total, fund valuation and AI-check limitations. Duplicate
data-info, scenario and date tips have been removed. The contribution chart's
short definition is visible below it.

To try a newly assigned profile after an older active workspace, log out and
start again. Revisiting an active workspace preserves its data and request usage.

## Navigation assistance

Both chat entry points can propose links to investor pages and precise sections.
Examples: “Where can I see my units?”, “Open my saved goals”, “Show my SIP payment
history”, “SIP ki date badalne ka option kahan hai”, and “Open my profile”.
Clear requests use deterministic navigation with no model call. Links are built
from a fixed route/panel allowlist and owned fund/SIP records. Ambiguous SIPs
require a choice. Admin pages, other users' records and arbitrary external links
are excluded. Guests cannot open a password-change form.

A click opens or focuses the requested section. Existing check-ins and the new
check-in form are separate destinations. Theme, language, text size, profile and
password controls open on the current page when possible. The assistant never
clicks Save, Continue, a consent checkbox or a financial confirmation. The
navigation badge reports allowlist/ownership checks, not a model or fact review.
A Back to chat control returns to the saved conversation and restores its draft.
