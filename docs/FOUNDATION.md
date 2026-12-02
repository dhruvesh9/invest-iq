# First backend milestone — 31 October 2026

Implemented in `mvp/`, separate from the discovery-engine app.

## Chosen starting point

Demo-account selection → consolidated portfolio → visible assistant → explanation
or SIP clarification → checked route → read-only SIP destination preview.
Ten accounts cover deliberate evaluation scenarios rather than random portfolios.
No signup or real personal information is needed. Four real AMFI scheme/NAV
snapshots are mixed with clearly labelled fictional ownership and SIP records.

## Runtime choices

One FastAPI service serves Jinja templates, plain CSS/JavaScript, JSON and SSE.
SQLite is enough for the first ten-account demo. Use a persistent writable disk
for a hosted deployment; do not assume an ephemeral host preserves the database.
There is no frontend build or second deployment. React can be introduced later and
served by the same backend if the UI needs it.

One bounded model request classifies intent and selects an entity/topic. Read-only
account tools and route checks run in code; factual output currently uses reviewed
templates and fields. There is no SQL-generating model or transaction tool.
This is a bounded agent workflow, not a completed broad-purpose chatbot.

## Latency plan

- Render the portfolio from the database without calling the model.
- Send immediate progress through SSE, then publish the checked answer. Do not
  stream unvalidated financial text merely to improve apparent speed.
- Keep model context short, output structured, retries disabled and timeout bounded.
- Measure intent accuracy and validated-answer latency before changing models.
- Later, cache public rule retrieval by source version and precompute each user's
  dated weekly brief. These caches are planned, not implemented in this milestone.
- Record first progress, model duration and final checked-answer time separately
  in the live evaluation; current results are offline timings only.

Official guidance checked:
https://developers.openai.com/api/docs/guides/latency-optimization
https://fastapi.tiangolo.com/advanced/templates/
https://www.amfiindia.com/net-asset-value/nav-download
https://portal.amfiindia.com/spages/NAVAll.txt

## Actual validation

Command from `mvp/`: `.venv/bin/python -m unittest discover -s tests -v`

```text
Ran 13 tests in 2.860s
OK
```

Compilation also passed. Inspected the installed SDK's `responses.parse` signature
for the used parameters; no network request was made. Installed dependencies from
locally cached wheels because shell package-index DNS was unavailable. HTTP tests
use a test-only event-loop heartbeat for this sandbox's thread-wakeup limitation;
production code is unchanged by that test accommodation.

Test coverage includes exact portfolio arithmetic, idempotent seeding, scoped
sessions/account targets, allowed routes, explicit ambiguity, progress/final SSE,
missing-status/context fallbacks, timeout, origin checks and request allowances.
These tests do not establish semantic AI accuracy or user value.

## Next milestone

Freeze reviewed help snapshots and MVP golden cases; then measure live intent and
entity behavior with PM-run API calls. Add verified portfolio context and richer
conversation behavior next. Read-only destination screens still need the intended
user-confirmed demo action flow. UI refinement, hosting and user testing remain.
