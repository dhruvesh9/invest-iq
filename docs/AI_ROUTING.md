# Invest IQ: efficient AI routing and personal-data transparency

## Request path

```mermaid
flowchart TD
    A[Authenticated request] --> B[Local input screening]
    B --> C[Local intent rules]
    C --> D[Saved context or portfolio lookup]
    C --> E[Polite out-of-scope boundary]
    C --> F[Clear financial support or news]
    C --> G[Ambiguous request]
    G --> H[Fast structured classifier]
    H --> D
    H --> E
    H --> F
    H --> I[Clarification on uncertainty or timeout]
    F --> J[Retrieve relevant account context and dated sources]
    J --> K[No news evidence: explain missing source]
    J --> L[Main model selects workflow and follow-up]
    L --> M[Grounded rendering and independent review]
    M --> N[Checked response or safe fallback]
```

These are small modules, not separate long-running processes. `chat_router.py` classifies. `context_summary.py` reads owned facts. `intelligence.py` handles contextual reasoning, grounded rendering and a separate review. Predictable facts and calculations need no LLM.

The fast classifier receives the request and at most two short prior user messages. It receives no portfolio, email or full personal profile. An ambiguous request is classified once. The resulting route is reused by the answering layer. Timeout or invalid output asks for clarification; it does not escalate unknown input to the costly model.

## Configuration

```dotenv
OPENAI_ROUTER_MODEL=gpt-5.4-mini
OPENAI_ROUTER_REASONING=low
OPENAI_ROUTER_TIMEOUT_SECONDS=5
OPENAI_MODEL=gpt-5.4
OPENAI_REASONING=medium
```

Local `.env` and code defaults use the first three values. Existing main-model settings and credentials are preserved. Existing Vercel environment overrides take precedence: change the first two variables if production currently sets the classifier to GPT-5.4 medium. No extra API key, dependency or migration is required.

GPT-5.4 Mini supports low reasoning and is intended for faster, efficient workloads. [Official model documentation](https://developers.openai.com/api/docs/models/gpt-5.4-mini). Model choice here is based on the measured app-specific comparison below, not a universal ranking.

## Measured classifier comparison

Every question was forced through the actual classifier API. Local shortcuts were disabled; no main-model answering calls were made. The same 100 engineering-labelled questions and tuned classification instructions were used for the three comparison runs.

| Model and reasoning | Correct | Median | p95 |
| --- | ---: | ---: | ---: |
| GPT-5 nano · minimal | 95/100 | 1196 ms | 1534 ms |
| GPT-5.4 mini · low | 98/100 | 1203 ms | 1747 ms |
| GPT-5.4 · medium | 98/100 | 1555 ms | 2782 ms |

Mini-low and main-medium both correctly declined all 20 unrelated cases. Mini-low's two mistakes classified payment troubleshooting as navigation; both remained within financial support. Main-medium's two mistakes confused an account-value comparison and a geopolitical-news question with general support. Initial nano results were 90/100; that earlier run used less precise instructions and is retained separately.

Limits: one run per configuration; three concurrent requests per run; synthetic history; engineering labels, not independent human review. Some runs overlapped in time. Different timeout/output budgets were recorded in each JSON report. These timings include the provider network from the development machine and exclude production authentication/DB time. They do not establish sub-second production latency or statistical superiority. Heavy contextual reasoning remains slower than local facts.

Raw results: `evaluation/classifier_cases.json`, `classifier-live-initial.json`, `classifier-live-nano.json`, `classifier-mini-low.json`, `classifier-main-medium.json`, `classifier-comparison.json`. The latest report for the selected configuration is `classifier-live.json`; the table records the earlier comparison runs. Admin → AI evaluation shows the selected report and exact failures.

## Transparent personal summaries

“What do you know about me?” reads the current authenticated user's current workspace only. It includes account name/email, every supplied interview field, goals, preferences, dated portfolio values and holdings, SIP arrangements/payment status, saved check-ins/consent and display/sharing preferences. It marks missing fields and profile-update dates. Chat transcripts remain in conversation history; the report explicitly states that they are stored separately.

AI-organised claims are included only when their cited answer IDs exist and the claim exactly matches those answers. Unmatched claims are omitted. Seeded demographic/personality scenarios are excluded. No personality, risk rating, income or bank facts are inferred. Context, reminders and account settings are retrieved afresh; clearing/updating context takes effect on the next request.

## Scope and safety

- `1+1`, standalone capital/office-holder questions and common unrelated trivia are declined locally with zero model calls.
- A place or politician appearing in recent news does not make an unrelated fact question relevant.
- Explicit investment relevance, such as a policy announcement's possible relationship to funds, is permitted. Unverified events or causal impacts are not invented.
- With no dated news evidence, the app asks for the specific release instead of spending reasoning calls on an unsupported explanation.
- Personal fund picks, buy/sell/hold/switch instructions and borrowing-to-invest decisions receive a reviewed boundary.
- Input screening, row ownership, permissions and request limits still apply to local responses.

## Repeatable checks

From `mvp`:

```bash
.venv/bin/python -B -m unittest discover -s tests -p 'test_*.py'
.venv/bin/python -B -m evaluation.classifier_run --model gpt-5.4-mini --reasoning low --timeout 12 --output classifier-mini-low.json
.venv/bin/python -B -m evaluation.routing_run --live
```

The classifier suite measures intent accuracy only. The 30-case routing suite checks final behavior, source availability, model-call budgets and safety boundaries. Cases include fresh/saved profiles, Hindi, news/trivia overlap, missing data, advice requests and injection attempts. Synthetic fixtures are used; live tests never transmit real user profiles. Earlier failed runs remain available; do not interpret later passes as proof that all possible questions work.

This follows the principle of testing ordinary, edge and adversarial cases described in [OpenAI's evaluation guidance](https://developers.openai.com/api/docs/guides/evaluation-best-practices). The model's own review is one guard, not independent proof of correctness.

## Money movement and credit requests

A finance keyword is not sufficient to identify the requested action. Previously,
“portfolio, SIP … send money to my SBI account” bypassed the classifier through
the finance shortcut. It reached the support workflow and failed its answer checks.
`capabilities.py` now checks unavailable service requests before topic shortcuts.
Clear money-transfer, lending, loan approval and credit-limit requests get a reviewed
capability response with zero model calls. No bank access or financial action occurs.
Less direct wording can use the fast classifier's `capability_boundary` route.

Loan-interest education, debt-budget explanations, credit risk, and instructions for
transferring one's own money remain support topics. Asking whether to borrow to
invest remains an investment-decision boundary. Failed-payment troubleshooting
routes to support; a payment-status lookup routes to navigation. The classifier
instructions enforce these distinctions as well as the local rules.

Verification on 2026-11-06:

- The expanded 28-case live money/credit classifier regression passed 28/28; 17 explicit
  service requests also passed local checks without any model call.
- The updated classifier passed the separate 100-question live regression 100/100,
  including all 20 unrelated questions. These are synthetic engineering tests,
  not proof of universal accuracy or answer correctness.
- The first money/credit run passed 24/26. Its two failures and the initial report
  remain in `evaluation/capability-initial.json`; the latest report is
  `evaluation/capability-live.json`. The separate 100-case report is
  `evaluation/classifier-capability-live.json`.
- Admin → AI evaluation shows the money/credit report alongside earlier suites.
  The existing financial answer evaluation and its failures remain unchanged.

Run `.venv/bin/python -B -m evaluation.capability_run` from `mvp` to repeat the
28-case live classifier check. Cases are editable in `evaluation/capability_cases.json`.
No environment-variable, model, dependency or database changes are required.

Python verification: 83 tests ran, 6 skipped; all other tests passed. The final
local-routing checks were repeated after adding the two plain funding requests.
