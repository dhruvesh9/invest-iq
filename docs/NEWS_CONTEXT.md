# Invest IQ: shared news and clear context views

## Product behavior

Invest IQ has three exclusive views: Conversation, My context and Market context.
The default conversation view keeps chat central. Saved interview facts, reminders
and SIP history belong to My context. Market context contains the stored news feed,
source links, publication dates and assessment details. Switching does not reload
the page or discard the current conversation. Language changes preserve the selected
view through its `?view=` query parameter. Both forms of context remain available to
the AI regardless of the visible pane; news never becomes a saved user-profile fact.

## GNews configuration

```dotenv
GNEWS_API_KEY=your_server_side_key
GNEWS_ENABLED=true
GNEWS_DAILY_BUDGET=12
GNEWS_REQUESTS_PER_REFRESH=6
NEWS_RETENTION_DAYS=14
```

The supplied key is stored only in the ignored local `.env` and the Invest IQ
Vercel project's production environment. It is sent to GNews in `X-Api-Key`, not
in browser requests, query strings, logged URLs or model input. Existing API/model
and database settings are preserved. These variables do not belong to the separate
Discovery Engine project.

Default collection: six calls, up to ten articles each. Queries cover India economy,
India markets/flows, mutual funds, global rates, trade/energy, and technology. Only
public keywords go to GNews; user profiles and holdings are not sent. Duplicate URLs
and exact normalized headlines are merged; this is not perfect event clustering.
Official RBI/Federal Reserve RSS remains alongside the publisher feed.

GNews Free currently permits 100 requests/day, at most 10 articles/request, one
request/second, a 12-hour publication delay, and 30 days of accessible history.
The app uses a smaller 12-request/day budget, leaving room for external usage.
The user's three previously consumed requests are outside this app's ledger. The
UI reports app usage, never claims to know the account's remaining quota. Counters
reset at midnight UTC. Free access is suitable for this non-commercial student
project; revisit the plan before commercial use.

References checked 6 November 2026:
- https://docs.gnews.io/openapi.yaml
- https://docs.gnews.io/article-availability
- https://gnews.io/legal/terms-of-service

## Durable collection, not per-user provider calls

`005_news_provider_budget.sql` adds a shared ledger for the API-key fingerprint and
UTC day. SQLite uses the same logical table. Transaction locks guard a short-lived
collection lease, atomic request reservations and response-completion-based spacing (at least 1.6 seconds). Network calls
run outside the DB transaction. Failed attempts still consume the conservative app
budget. Provider auth/quota/rate-limit responses stop the batch without retry loops.
Deleting news content cannot reset usage. Overlapping refreshes reuse the last saved
snapshot; an older refresh cannot overwrite a newer completed snapshot.

Only cron, local background collection or an admin reload invokes providers.
`GET /api/invest-iq/news` and chat retrieval read a saved snapshot only. If today is
not collected, the previous stored day is explicitly stale; an empty feed remains
honest. Provider failures retain usable previous reports with their real publication
dates. Snapshots/article metadata/excerpts are persisted for 14 days by default,
bounded to 30 days by configuration. We do not download full publisher articles,
images or arbitrary URLs. This is a limited application feed, not an archive for
redistribution or a competing news service. Reasonable response caching is permitted
by the provider's terms; publisher content rights still apply.

The existing authenticated `/api/internal/news-refresh` daily cron is reused.
`NEWS_ENABLED`, `NEWS_BACKGROUND_ENABLED` and `CRON_SECRET` retain their existing
meaning. On Vercel the persistent process background loop remains off; cron/admin
runs do the work. No provider operation belongs in application startup or page loads.

## Tone, relevance and factual boundaries

At most 20 collected reports per refresh receive a shared tone assessment from the
configured fast router model. A structured first call selects reported tone and an
exact source quote; code checks IDs, quote bounds and source membership. A separate
model call reviews support for those labels. Unchecked/failed reports remain
`not_assessed`; they are not silently labelled neutral. Unchanged checked source
content reuses its prior assessment, tied to model, reasoning and prompt/input hash.
This is source-linked headline analysis, not full-article fact checking.

Tone counts describe only assessed reports in the collected sample, not market
sentiment, expected returns, probability of loss or a trading signal. Model checks
can still be wrong. Both source text and cached metadata remain untrusted to the
LLM; no text in a news story can execute a financial action or change app policy.
Promotional fund/stock-pick headlines are excluded by a conservative title screen.

Personal relevance uses owned saved statements and scheme names. Broad economic
mechanisms are reviewed text, not newly invented causal stories. Exact scheme-name
mentions are stored separately; an asset-manager name alone does not establish a
scheme exposure. No sector allocations, fund returns or price effects are inferred.
A news question with no matching source receives a missing-evidence clarification,
rather than unrelated headlines. Hindi framing is supported; headlines/excerpts
remain in their source language rather than being silently rewritten as quotes.

## Admin controls

Admin → News & stored feeds shows current app usage, recent snapshots, source status
and exact scheme mentions. Reload collects within the shared budget. Recheck saved
insights uses existing reports and zero GNews calls. Snapshot deletion removes its
article/link content and preserves the quota ledger. Snapshot listings show previews;
full saved content is fetched only when requested.

## Verification

- New provider/storage/analysis unit checks cover atomic budgets and leases,
  concurrency, pacing, safe URL/date handling, promotional exclusion, deduplication,
  quote rejection, independent review, analysis reuse, ownership-independent shared
  reads, scheme-name matching and snapshot ordering. They make no provider calls.
- Migration and pooled-concurrency checks passed on an isolated Neon branch:
  `invest-iq-gnews-test-20261106` (expires 7 November). Three of eight concurrent
  reservations were allowed against a budget of three; provider calls: zero.
- Workspace browser checks cover 3 views × 4 widths × 2 themes, Hindi, extra-large
  mobile text, keyboard tabs, lazy feed reuse/filter/show-more, news-to-chat and
  interview restoration. The existing browser workflow and four JS suites passed.
- Browser fixtures are explicitly synthetic; they do not validate provider content
  or model accuracy. Final full Python suite: 98 tests, 6 skipped, no failures. Fast-news, response-pacing and world-feed coverage regressions are included.

Production collection and live AI checks are recorded separately after deployment.


## First production findings and correction

The first collection saved 10 GNews reports plus one official release and accepted
10 source-quoted tone assessments. It stopped after two GNews requests when the
provider returned a per-second rate-limit response. Start-time spacing was not
sufficient under network/TLS timing; subsequent calls are now scheduled at least
1.6 seconds after the previous response finishes. No automatic retry was added.

The first five chat checks passed four cases. The causal news-to-portfolio question
timed out. That capability limit now uses a reviewed deterministic explanation: the
app lacks the data to attribute a portfolio change. Generic daily briefs reuse the
shared AI assessments and reviewed mechanisms without another per-user model call.
Specific event questions retain model reasoning and the existing response gate.
The original failed report is preserved in `evaluation/news-live-initial.json`; it
is not an independent sentiment or investment-quality benchmark.

Generic briefs use reviewed source rendering without a per-user model request.
Explicit news-to-portfolio causal questions use an available-data boundary without
a model request. Specific event questions retain the reasoning/review workflow.
The visible feed preserves every collected report up to the shared 66-report cap;
the smaller model retrieval window retains both India and world coverage.


## Final production verification — 6 November 2026

Production collection used all six planned GNews calls after the pacing fix. It
saved 47 deduplicated GNews reports and one official release. Twenty-four reports
had checked tone labels (including reused assessments); this is a coverage count,
not independent sentiment accuracy. Remaining reports stay unassessed.

Five live chat scenarios passed: generic news brief, causal-attribution limit,
fund-pick refusal, unrelated trivia refusal, and personal-context transparency.
The generic brief took 0.20 seconds and the causal-attribution explanation 0.18
seconds in this run; three saved-feed reads took 174/131/189 ms. These are small
warm integration samples, not p95 or cold-start guarantees. Reading and chatting
made zero additional GNews calls. The app's total was 8/12 requests for the UTC day;
external account usage remains separate. Verification conversations were cleaned up.

`evaluation/news-live.json` contains the final report and the first failed run is
retained separately. The full 98-test Python suite passed (6 environment-gated tests
skipped); the later targeted 16-test news suite also passed, including partial-fetch
retention. A partial reload merges fresh reports with still-recent saved topics,
rather than discarding prior world coverage when a provider or budget stops a batch.
