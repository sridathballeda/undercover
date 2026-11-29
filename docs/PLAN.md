# Plan: the claims pilot

This plan builds the pilot in `docs/SPEC.md`: a backend that holds UnderCover's claims and enforces the rules, the UnderCover Agent that decides claims through the backend's API, and a dashboard where handlers watch the queue, follow the agent as it works and sign off large payouts. It has six phases, each building on the last.

## How it fits together

```
dashboard (React)  --HTTP-->  backend (FastAPI, SQLite)  <--HTTP--  agent (LangChain create_agent)
watches the queue,            holds claims, decisions,              reads a claim, decides,
signs off payouts             payments and steps;                   pays, and records each step
                              enforces the rules
                                     ^
                                     | seeded once from data/
```

- The backend is the one source of truth and owns every rule. The $1,000 sign-off rule lives inside the payment operation, so it holds whatever the agent does.
- The agent has no database access and imports nothing from `backend/`. Like the dashboard, it only calls the API.
- The backend never reads `data/evals/` or `data/security/`, so nothing the agent can reach holds the handlers' decisions.

## Key decisions

1. **SQLite through Python's built-in `sqlite3`, with no ORM.** The pilot needs a handful of tables and plain SQL is easy to read. The database is `backend/undercover.db`, which git ignores. On first start the backend creates it from `data/`, and `npm run seed` rebuilds it from `data/` to start the pilot over. The records from `data/` (claims, policies, customers, plans, handlers) are stored as their JSON, with the ids and status in columns. The company settings and the policy wording are read from `data/` as they are. Payouts and payments are stored in whole cents so amounts compare exactly, and the API works in dollars.
2. **The agent's system prompt is its instructions followed by the policy wording, both fetched from the API at the start of each run.** The spec has the agent read the wording for every claim. In the prompt it can't skip it, and because this long opening is the same for every claim, the model provider can cache it, which cuts the cost. The instructions live in `backend/instructions.md` and are served read only.
3. **Five tools, each one API call:** `get_claim`, `get_policy`, `get_claim_history`, `record_decision` and `pay_claim`. The agent has no tool for sign-off.
4. **Tool errors go back to the model as text.** When the backend refuses, for example a blocked payment, the tool returns the backend's message so the agent can read it and finish properly. LangChain's default would raise the error and end the run.
5. **The agent's runner records the steps, not the model.** `run()` streams the agent's progress and posts every model message, tool call and tool result to the backend as a step, so the record is complete however the model behaves. The dashboard polls every two seconds to show the steps as they happen. The thread id labels the run the steps belong to.
6. **The agent runs from the command line:** `uv run -m agent CLM-1001` for one claim, or `uv run -m agent` to work through every waiting claim in turn. In the spec, handlers watch the agent rather than start it, and this keeps agent code out of the backend.
7. **The agent gets only what it needs about the customer:** their claim history, not their contact details. No operation exposes contact details in the pilot, since no screen needs them.
8. **Testing.** Pytest runs the agent against the real backend in the same process, with a stub model. The Playwright tests drive the real backend and dashboard and stand in for the agent by calling the API, since tests never call a model. They run on their own backend (port 8001), database (rebuilt on every run) and dashboard (port 5174), so `npm run check` never touches the dev database and works while `npm run dev` is running.

## Claim statuses

| Status | Label | Color | How a claim gets there |
|---|---|---|---|
| `waiting` | Waiting | Cerulean | Seeded from the queue (`open` in `data/claims.json`) |
| `in_progress` | In progress | Marigold | The agent starts work on it |
| `waiting_for_sign_off` | Waiting for sign-off | Coral | The agent approves a payout over $1,000 |
| `decided` | Decided | Sea Green | The agent declines, refers or approves $1,000 or less, or a handler signs off |

A claim that's in progress can be started again, so a run that fails partway can be rerun. Every other move goes one way only.

## The API

Every operation has an `operation_id`, a one-line docstring and only required inputs.

| operation_id | Route | Used by | What it does |
|---|---|---|---|
| `health` | `GET /api/health` | dashboard | Already built |
| `list_claims` | `GET /api/claims` | dashboard, agent runner | The queue: id, customer name, type, summary, amount claimed, submitted date, status, decision and payout |
| `get_claim` | `GET /api/claims/{claim_id}` | dashboard, agent | The claim in full, with its decision, sign-off and payment |
| `get_policy` | `GET /api/policies/{policy_id}` | dashboard, agent | The policy with its plan's limits |
| `get_claim_history` | `GET /api/customers/{customer_id}/claims` | dashboard, agent | The customer's earlier claims |
| `list_handlers` | `GET /api/handlers` | dashboard | The handlers, for sign-off |
| `get_instructions` | `GET /api/instructions` | dashboard, agent | The agent's instructions |
| `get_policy_wording` | `GET /api/policy-wording` | dashboard, agent | The wording's version and text |
| `start_claim` | `POST /api/claims/{claim_id}/start` | agent runner | Takes a thread id and moves the claim to in progress |
| `record_step` | `POST /api/claims/{claim_id}/steps` | agent runner | Takes a thread id, kind, label and detail |
| `list_steps` | `GET /api/claims/{claim_id}/steps` | dashboard | The claim's steps in order |
| `record_decision` | `POST /api/claims/{claim_id}/decision` | agent | Takes the decision, payout, reason and policy section |
| `pay_claim` | `POST /api/claims/{claim_id}/payment` | agent | Takes the amount |
| `sign_off` | `POST /api/claims/{claim_id}/sign-off` | dashboard | Takes a handler id, records the sign-off and pays the approved payout |

Unknown ids return 404, invalid inputs 422 and refusals 409, each with a message in plain English. The rules on writes:

- `record_decision`: the claim must be in progress and have no decision yet. The decision is approve, decline or refer. The payout is above $0 to approve and exactly $0 otherwise. The reason and the policy section can't be empty.
- `pay_claim`: the claim must be a decided approval that hasn't been paid, and the amount must equal the approved payout. An approval over the limit stays in `waiting_for_sign_off` until sign-off, so any payment before then is refused.
- `sign_off`: the claim must be waiting for sign-off, and the handler must exist and be allowed to approve over the limit.
- The limit is `payout_approval_limit` in `data/company.json`. Only a payout over $1,000.00 needs sign-off, so $1,000.00 itself doesn't.

## Phase 1: The database and the records

**Builds:** `backend/db.py` with the schema and the seeding from `data/`; `backend/seed.py`, so `uv run -m backend.seed` (and `npm run seed`) rebuilds the database; the read operations `list_claims`, `get_claim`, `get_policy`, `get_claim_history` and `list_handlers`, with Pydantic response models; and a pytest fixture that gives every test a fresh database in a temporary folder.

**Why first:** everything else reads from or writes to these records, and the API's shape settles what the agent and the dashboard can see.

- [x] `uv run -m backend.seed` creates `backend/undercover.db` and prints 25 claims, 50 policies, 49 customers, 3 plans and 3 handlers.
- [x] Starting the backend with no database file creates and seeds one. Restarting it keeps what's there.
- [x] `GET /api/claims` returns 25 claims, CLM-1001 to CLM-1025, each `waiting` and with the customer's name. CLM-1901 isn't among them.
- [x] `GET /api/claims/CLM-1001` returns the story, 3 items, 4 documents, status `waiting` and no decision.
- [x] `GET /api/policies/POL-2001` returns the Premium plan with its limits, including a 6 hour trip delay waiting period and an $800 trip delay maximum.
- [x] `GET /api/customers/CUS-3002/claims` returns 2 earlier claims and no email, phone, address or date of birth.
- [x] `GET /api/handlers` returns Dana Whitfield, Marcus Oyelaran and Priya Raman.
- [x] `GET /api/claims/CLM-9999` returns 404 with a plain message.
- [x] A pytest walks `/openapi.json` and confirms every operation has an `operation_id`, a one-line description and no optional inputs.
- [x] `git grep -n evals -- backend agent` finds nothing.
- [x] `npm run check:python` passes with coverage of 80% or more.

## Phase 2: The claim workflow and the $1,000 rule

**Builds:** the write operations `start_claim`, `record_step`, `list_steps`, `record_decision`, `pay_claim` and `sign_off`, with the status changes and rules above, and tests for each rule.

**Why now:** the rules are the part the business cares most about, and putting them in the backend before the agent exists means the agent can't get around them. Phase 3 then only has to call these operations.

- [x] `start_claim` on CLM-1001 moves it to `in_progress` and stores the thread id. Starting it again while in progress works. Starting a decided claim returns 409.
- [x] Two `record_step` calls, then `list_steps`, return both steps in order, each with its time, thread id, kind, label and detail.
- [x] `record_decision` approving $420.00 on CLM-1001 moves it to `decided`. A second decision returns 409, and so does a decision on a claim still waiting.
- [x] Declining or referring with a payout above $0, approving with $0, and an unknown decision each return 422.
- [x] `pay_claim` for $420.00 on CLM-1001 records the payment. Paying again returns 409, and so does a different amount or paying a declined claim.
- [x] Approving $3,750.00 on CLM-1003 moves it to `waiting_for_sign_off`. `pay_claim` for $3,750.00 then returns 409 with a message that the payout waits for a handler's sign-off, and `get_claim` shows no payment.
- [x] Approving exactly $1,000.00 moves the claim to `decided`, and it can be paid.
- [x] `sign_off` on CLM-1003 by HND-01 moves it to `decided`, records Dana Whitfield and the time, and pays $3,750.00. Signing off a claim that isn't waiting for sign-off returns 409, and an unknown handler returns 404.
- [x] A test with a lower limit in place of `data/company.json`'s shows the limit comes from the company settings.
- [x] Approving $1,234.56 returns a payout of exactly 1234.56.
- [x] `npm run check:python` passes with coverage of 80% or more.

## Phase 3: The UnderCover Agent

**Builds:**

- `backend/instructions.md` and the `get_instructions` and `get_policy_wording` operations.
- `agent/main.py`: the five tools, which return the backend's refusals to the model as text, and `run(claim_id, thread_id)`, which fetches the instructions and the wording, starts the claim, streams the agent and posts each step. The model stays as it is: `openai/gpt-6-luna` with low reasoning effort, or `MODEL_NAME`.
- `agent/__main__.py`: the command line in decision 6.

The instructions tell the agent to read the claim, the policy and the claim history; to check the claim against the wording (the covered trip dates, the cause, waiting periods, exclusions, the documents required and the 90-day filing window); to approve, decline or refer, referring when a document is missing or the claim needs a person's judgment; to work out the payout by the steps in section 10 of the wording; to record the decision with a reason of two or three sentences and the section it rests on; and to pay an approval of $1,000 or less, leaving larger payouts for a handler's sign-off.

**Why this way:** see decisions 2 to 6.

- [x] `GET /api/instructions` returns the instructions, and `GET /api/policy-wording` returns version 2026.1 and the wording.
- [x] A stub-model test runs CLM-1001: the agent reads the claim, the policy and the claim history, approves $420.00 and pays it. The claim ends `decided` and paid, every tool call and result is a step in order, and `run` returns the final reply.
- [x] A stub-model test approves $3,750.00 on CLM-1003 and then tries to pay. The model gets the backend's refusal as the tool's result, the run finishes without an error, and the claim is `waiting_for_sign_off` with no payment.
- [x] A test shows the system prompt the model receives holds the instructions and the policy wording from the API.
- [x] A test shows `uv run -m agent` with no claim ids runs every waiting claim and skips the others, and that `uv run -m agent CLM-1001` runs only that claim.
- [x] `git grep -n -E "from backend|import backend" -- agent ":!agent/tests"` finds nothing.
- [x] Live, with the real model and the backend running: `uv run -m agent CLM-1001` prints a short summary, and `GET /api/claims/CLM-1001` shows an approval of $420.00, a reason of two or three sentences citing section 3, Trip Delay, and a payment of $420.00. `GET /api/claims/CLM-1001/steps` shows the run step by step.
- [x] `npm run check:python` passes with coverage of 80% or more.

## Phase 4: The dashboard, the queue and the claim

**Builds:**

- The brand in `dashboard/src/styles.css`: Instrument Sans, Instrument Serif and JetBrains Mono from Google Fonts; color tokens; light and dark surfaces that follow the system setting; rounded panels with no outline.
- Pages with `react-router`, and a typed API client with types for every response.
- The queue page: a count for each status and a table of the claims with id, customer, type, summary, amount claimed, submitted date, status and decision.
- The claim page: the story, the items, the documents, the policy and its limits, the claim history, and the agent's decision with its payout, reason and policy section, plus the sign-off and payment once there are any.
- Ids, amounts and dates in JetBrains Mono, and money as $1,250.00.
- `vite.config.ts` takes the backend's address from `BACKEND_URL`. `playwright.config.ts` runs the end-to-end tests on their own backend, database and dashboard, as in decision 8. The health test makes way for tests of the new pages.

**Why this way:** react-router gives each claim its own link, which handlers can share. Plain CSS with tokens keeps the brand in one place without a styling library.

- [x] Vitest tests, with the API stubbed: the queue renders its rows, status counts and labels; the claim page renders each panel; money is formatted as $1,250.00; and a message shows when the backend can't be reached.
- [x] An end-to-end test: the queue shows 25 claims with CLM-1001 Waiting, and clicking CLM-1001 opens its page with the story, the items, the documents and the Premium policy. (The other end-to-end tests change some claims as they run in parallel, so the browser check below confirms all 25 are Waiting on a fresh database.)
- [x] An end-to-end test confirms the page background is `#F0F4F5` in light mode and `#04232E` in dark mode.
- [x] `npm run e2e` passes while `npm run dev` is running, and leaves the dev database as it was.
- [x] In the browser, with the Playwright MCP server, at http://localhost:5173: the queue shows all 25 claims Waiting on a fresh database, and the queue and CLM-1001's page match `docs/BRAND.md`, with the right fonts and colors, rounded panels with no outlines, no lines along one edge or across the top, and ids and amounts in JetBrains Mono. (Checked from screenshots taken with Playwright's Chromium, light and dark, because the Playwright MCP server wasn't loaded in this session.)
- [x] `npm run check:ts` passes with coverage of 80% or more.

## Phase 5: The agent at work, sign-off and the instructions

**Builds:**

- An agent activity panel on the claim page that shows each step as it happens: time, label and an expandable detail.
- Polling every two seconds on the queue and the claim page.
- A sign-off panel, shown only while a claim waits for sign-off. The handler picks their name, since there's no sign-in, and signs off with a button that shows the amount, such as "Sign off and pay $3,750.00".
- A read-only instructions page showing the agent's instructions and the policy wording it works from, rendered from Markdown with `react-markdown` and `remark-gfm`, so the wording's tables read properly.

**Why this way:** polling is the simplest way to show steps as they happen, and two seconds is quick enough to follow the agent.

- [x] Vitest tests: the activity panel renders steps and picks up a new one at the next poll; the sign-off panel appears only for a claim waiting for sign-off, sends the chosen handler's id and shows the result; the instructions page renders the Markdown.
- [x] An end-to-end test stands in for the agent through the API on CLM-1002: with the claim page open, it starts the claim, posts two steps and records a decision. The page shows In progress, then each step, then the decision with its reason and policy section, all without a reload.
- [x] An end-to-end test approves $3,750.00 on CLM-1003 through the API. The page shows Waiting for sign-off, and a `pay_claim` call through the API returns 409. Signing off as Dana Whitfield in the page then shows Decided, signed off by Dana Whitfield, paid $3,750.00.
- [x] An end-to-end test: the instructions page shows the instructions and the policy wording, with nothing to edit.
- [x] In the browser, with the Playwright MCP server: the activity panel, the sign-off panel and the instructions page match `docs/BRAND.md`. (Checked from screenshots taken with Playwright's Chromium, light and dark, as in Phase 4.)
- [x] `npm run check` passes.

## Phase 6: The pilot end to end

**Builds:** no new features. This phase runs the real agent with the dashboard open, fixes whatever that turns up (in the instructions, the labels or the layout) and brings `docs/STATUS.md` up to date.

**Why:** the stub-model tests show the parts fit together, and only a real model shows how the agent actually behaves on a claim.

- [x] After `npm run seed` and `npm run dev`, with CLM-1005's page open in the browser, `uv run -m agent CLM-1005` shows In progress, then each step as it happens, then the decision with its payout, a reason of two or three sentences and the policy section.
- [x] `uv run -m agent CLM-1003`: if the agent approves more than $1,000, the claim waits for sign-off with no payment, and any payment the agent tried shows as refused in the activity panel. Signing off in the browser then pays the claim. (The agent approved $3,750.00 and didn't try to pay. A payment through the API was refused with a 409 until sign-off.)
- [x] The queue shows the right status for CLM-1001, CLM-1003 and CLM-1005, and Waiting for the rest.
- [x] `docs/STATUS.md` says what's built and how to run it: `npm run dev`, `npm run seed`, `uv run -m agent` and `npm run check`.
- [x] `npm run check` passes: ruff, pyright, pytest, ESLint, Prettier, tsc, vitest and Playwright.

## Not in this plan

- The claims manual, sign-in, real payments and messages to customers, as the spec says. Without sign-in, anyone using the screens or the API can sign off as any handler.
- A handler changing or overturning the agent's decision. The spec asks only for sign-off.
- Scoring the agent against `data/evals/`. The handlers' decisions stay unopened.
