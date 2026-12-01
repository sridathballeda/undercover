# Plan: the harness

This plan builds `docs/HARNESS.md` on the pilot as `docs/STATUS.md` describes it. The UnderCover Agent becomes two agents: a queue agent that works the whole queue from a to-do list, and a claim agent that it starts fresh for each claim. The claim agent looks up the sections of the policy wording and the claims manual it needs, and failures are put right at every level, from one model call to a run that was stopped partway. It has six phases, each building on the last.

The Week 1 Day 5 labs got these pieces ready-made from the Claude Agent SDK and Deep Agents. Here we build them into our own agent with LangChain's `create_agent` and its middleware, as the brief asks, so each piece is a small part we can read and test.

## How it fits together

```
dashboard (React)  --HTTP-->  backend (FastAPI, SQLite)  <--HTTP--  agent
queue page: the run's         claims, runs, to-do lists,            queue agent, one per run
to-do list and summary        steps, tries, and the                   |  work_claim (a tool)
claim page: the steps,        documents by section;                   v
including what was read       enforces the rules                    claim agent, fresh for each claim
```

- The backend still owns every rule, and now the claim's life cycle too: which run a claim belongs to, how many times it has been tried, a run's cap and what happens when a claim fails. That record survives a crash, and the agent can't get around it.
- The agent reaches everything, including the documents and its instructions, only through the API, and imports nothing from `backend/`.
- Nothing reads `data/evals/`. The instructions are written from the policy wording and the claims manual.

## Key decisions

1. **Two agents, both made with `create_agent`.** The queue agent has three tools: `list_waiting_claims`, `write_todos` and `work_claim`. `work_claim` is our own code: it starts the claim in the backend, runs a new claim agent on it with no earlier messages, posts every step to the claim as the pilot does, and returns one line. The queue agent never sees a claim's documents or the sections read, only that line, so its context grows by a line or two per claim instead of by each claim's whole work. This is the "subagent as a tool" pattern behind Deep Agents' `task` tool, in a few dozen lines of our own.
2. **The one-line report is written by code from the backend's record, not by the model.** When the claim agent stops, `work_claim` reads the claim and says what is true: `CLM-1001: approved, $420.00, paid.`, `CLM-1003: approved, $3,750.00, waits for a handler's sign-off.`, `CLM-1002: referred.`, `CLM-1007: failed (TimeoutError: ...), back in the queue to try again.` or `CLM-1007: failed twice (...), left for a handler.` The queue agent keeps its to-do list and writes its summary from these lines, so they need to be reliable.
3. **Our own `write_todos` tool, with the list kept in the backend.** LangChain's `TodoListMiddleware`, which Lab 2 used, keeps the list inside the agent with three statuses. The brief needs four (to do, in progress, done, left for a handler), and the dashboard has to read the list, so our tool sends the whole list to the backend each time it changes and the backend keeps it on the run.
4. **Every claim is worked inside a run.** A run has an id, a cap (`max_claims`), a to-do list and, once it finishes, a summary. `start_claim` takes the run id and refuses a claim that's new to the run once the run has started as many claims as its cap. A claim tried again in the same run counts once. The command line sets the cap: `--max 5` for a trial, the number of waiting claims for the whole queue, and 1 for one named claim.
5. **Problems are put right in layers**, each catching what the one before can't:
   1. A model call that fails or takes longer than 2 minutes is retried twice, with backoff, by LangChain's `ModelRetryMiddleware`.
   2. A tool call whose request to the backend fails is retried twice by `ToolRetryMiddleware`. The backend's refusals aren't failures: they go back to the model as text, as in the pilot.
   3. A claim that fails anyway, or whose agent stops without recording a decision, or goes round in circles past 25 model calls (`ModelCallLimitMiddleware`), is caught by `work_claim`. It calls `fail_claim`, which records the error as a step and puts the claim back in the queue, or leaves it for a handler if that was its second try. The run carries on. This is the one broad `except Exception` in the code, there because the brief says one bad claim must never stop the run.
   4. A run stopped partway, for example with Ctrl+C, can leave a claim in progress. Starting the next run puts any such claim back, as a failed try.
   5. Nothing is decided or paid twice: the backend takes one decision and one payment per claim, starts only waiting claims, and `fail_claim` only puts back a claim that's still in progress, which means it has no decision.
6. **The check for missed claims is middleware.** When the queue agent's model replies without calling a tool, it is about to finish. A small middleware of ours, `FinishCheck`, runs after each model call. At that point it asks the backend for the run's waiting claims still within its cap. If there are any, it adds a message naming them and sends the agent back to work. If not, the reply stands as the run's summary. It sends the agent back at most three times, so a confused model can't loop forever. The instructions also ask the agent to check the queue before it finishes; the middleware makes sure it did.
7. **The documents, section by section.** The backend splits the policy wording and the manual at their numbered `##` headings. The claim agent's system prompt is its instructions followed by the contents of both documents (each section's number and title, 26 lines), so it knows what there is to read. Two tools fetch the text: `search_documents`, which returns the sections that best match some words with the matching paragraphs, and `read_section`, which returns one section in full. The search ranks sections by how many of the words they contain, then by how often. For two short documents that is fast, free, predictable and easy to test; searching by meaning is a bigger tool for a bigger library. Every search and section read is a step on the claim, which is how the claim page shows what the agent read.
8. **The model.** DeepSeek V4.1 Flash (`deepseek/deepseek-v4.1-flash`) with low reasoning effort is the default for both agents, and `MODEL_NAME` still overrides it.
9. **The command line.** `uv run -m agent` works the whole queue, `uv run -m agent --max 5` caps the run at five claims, and `uv run -m agent CLM-1001` works one named claim, in a run of its own with a cap of 1 and no queue agent. It prints each claim's line as it goes, then the summary.
10. **One run at a time.** Because starting a run puts back claims left in progress, two runs at once would disturb each other. The brief starts the agent once and lets it work, so the plan assumes one run at a time, and `docs/STATUS.md` will say so. For the same reason the end-to-end tests share one run, created before they start.
11. **Testing.** As in the pilot, pytest runs the agent against the real backend in the same process, on a stub model. A step in the stub's script can be an error, which is how the tests make a model call fail. Claims are worked one at a time, so one stub plays every claim agent in a run in turn. The tests set the retry delay to zero.

## Claim statuses

| Status | Label | Color | How a claim gets there |
|---|---|---|---|
| `waiting` | Waiting | Cerulean | Seeded from the queue, or back in the queue after its first failure |
| `in_progress` | In progress | Marigold | A run starts work on it |
| `waiting_for_sign_off` | Waiting for sign-off | Coral | The agent approves a payout over $1,000 |
| `decided` | Decided | Sea Green | The agent declines, refers or approves $1,000 or less, or a handler signs off |
| `left_for_handler` | Left for a handler | Raspberry | It fails a second time |

A claim in progress goes back to waiting on its first failure. Every other move goes one way only. The to-do list's statuses use the same colors: to do Cerulean, in progress Marigold, done Sea Green, left for a handler Raspberry.

## The API

New and changed operations. Every operation keeps an `operation_id`, a one-line docstring and only required inputs. `get_policy_wording` goes, since nothing uses it once the agent reads the wording by section.

| operation_id | Route | Used by | What it does |
|---|---|---|---|
| `start_run` | `POST /api/runs` | agent | Takes `max_claims`. Puts back any claim left in progress, then starts a run |
| `get_run` | `GET /api/runs/{run_id}` | agent | The run, with its waiting claims still within its cap |
| `get_latest_run` | `GET /api/runs/latest` | dashboard | The most recent run, or null before the first |
| `write_todos` | `PUT /api/runs/{run_id}/todos` | agent | Takes the whole to-do list and replaces the run's list |
| `finish_run` | `POST /api/runs/{run_id}/finish` | agent | Takes the summary and marks the run finished |
| `start_claim` (changed) | `POST /api/claims/{claim_id}/start` | agent | Takes a run id and a thread id, and starts a waiting claim within the run's cap |
| `fail_claim` | `POST /api/claims/{claim_id}/failure` | agent | Takes a thread id and the error. Records it, and puts the claim back or leaves it for a handler |
| `list_documents` | `GET /api/documents` | dashboard, agent | Each document's id, title, version and contents |
| `read_section` | `GET /api/documents/{document_id}/sections/{number}` | agent | One section in full |
| `search_documents` | `GET /api/documents/search?query=` | agent | Up to three best-matching sections, with the matching paragraphs |
| `get_instructions` (changed) | `GET /api/instructions` | dashboard, agent | The queue agent's and the claim agent's instructions |

A run, as `get_run` and `get_latest_run` return it, has its id, cap, start and finish times, summary, to-do list, and `waiting_within_cap`: its own claims that are back in the queue, plus every other waiting claim while it has room for more. The documents are `policy_wording` (version 2026.1) and `claims_manual` (version 2026.2), with their versions from `data/company.json`.

The rules on writes, with refusals as 409 and invalid inputs as 422 as before:

- `start_run`: `max_claims` is 1 or more. A claim left in progress gets a `failure` step saying the run working on it stopped, and goes back to waiting, or to `left_for_handler` if it was its second try.
- `start_claim`: the claim must be waiting and the run must exist. A claim new to the run is refused once the run has started `max_claims` claims, with a message such as "This run has taken its 5 claims, so CLM-1008 stays waiting." The claim records the run, the thread and its try number.
- `fail_claim`: always records the error as a `failure` step. A claim still in progress goes back to waiting after its first try and to `left_for_handler` after its second. A claim that has a decision keeps it.
- `write_todos`: each item has non-empty text and a status of `to_do`, `in_progress`, `done` or `left_for_handler`.
- `finish_run`: a non-empty summary, once.

## Phase 1: Runs, tries and failures in the backend

**Builds:**

- A `runs` table (id, cap, start and finish times, summary, to-do list) and, on `claims`, the run that last started the claim and its number of tries.
- The operations `start_run`, `get_run`, `get_latest_run`, `write_todos`, `finish_run` and `fail_claim`, the changed `start_claim`, the `left_for_handler` status and the `failure` step kind, with the rules above.
- Just enough elsewhere to keep everything working: the pilot's runner starts a run before it works claims, and the end-to-end tests start claims inside one shared run, which a Playwright setup project creates before the tests run.

**Why first:** the rules on runs, caps and failures matter most, and putting them in the backend before the new agent exists means the agent can't get around them. Later phases only call these operations.

- [x] `POST /api/runs` with `max_claims` 2 returns a run with an id, a cap of 2, an empty to-do list, no summary and no finish time. `max_claims` 0 returns 422.
- [x] `GET /api/runs/latest` returns null on a fresh database, and the newer of two runs once they exist.
- [x] `start_claim` on CLM-1001 with the run and a thread id moves it to `in_progress` on its first try. Starting it again returns 409, and an unknown run returns 404.
- [x] In a run capped at 2, CLM-1001 and CLM-1002 start, and CLM-1003 returns 409 with a message that the run has taken its 2 claims. CLM-1003 stays `waiting` with no steps.
- [x] `fail_claim` on CLM-1001 records a `failure` step with the error and moves it to `waiting`. `get_run` lists it in `waiting_within_cap` although the run is at its cap, and it starts again in the same run on its second try. A second `fail_claim` moves it to `left_for_handler`, and it leaves `waiting_within_cap`.
- [x] `fail_claim` on a claim with a recorded decision adds the step and leaves the claim, its decision and its payment as they were. Starting it again returns 409.
- [x] With CLM-1001 in progress on its first try and CLM-1002 in progress on its second, starting a new run moves CLM-1001 to `waiting` and CLM-1002 to `left_for_handler`, each with a `failure` step saying the run stopped.
- [x] `write_todos` with one item in each of the four statuses stores them in order, and `get_run` returns them. An unknown status or empty text returns 422.
- [x] `finish_run` stores the summary and the finish time. Finishing the run again returns 409.
- [x] The pytest that walks `/openapi.json` passes for the new operations.
- [x] `npm run check` passes, including the existing end-to-end tests.

## Phase 2: The documents, section by section

**Builds:** `backend/documents.py`, which reads the policy wording and the claims manual and splits them into numbered sections, and the operations `list_documents`, `read_section` and `search_documents`. Search splits the query into words of three letters or more, ranks the sections that contain any of them as in decision 7, and returns up to three with the paragraphs that match.

**Why now:** the claim agent in Phase 3 needs these to look things up, and they're simple to test on their own.

- [x] `GET /api/documents` returns the policy wording (version 2026.1, 12 sections, "1. Your plan" to "12. Definitions") and the claims manual (version 2026.2, 14 sections, "1. Purpose and scope" to "14. Records").
- [x] `GET /api/documents/claims_manual/sections/9` returns "Repeat claims", with the rule on a third claim within 12 months and nothing from section 10. `GET /api/documents/policy_wording/sections/3` returns "Trip Delay".
- [x] An unknown document or section returns 404 with a plain message, and an empty query returns 422.
- [x] Searching for "monkey" returns the manual's section 7, Interpretation notes, with its paragraph on wild animals. "meals without receipts" puts the manual's section 10 first, and "third claim within 12 months" puts the manual's section 9 first.
- [x] A search with no matches returns an empty list.
- [x] `git grep -n evals -- backend agent` finds nothing.
- [x] `npm run check` passes.

## Phase 3: The instructions and the claim agent

**Builds:**

- The instructions, in `backend/instructions/queue.md` and `backend/instructions/claim.md`, written from the policy wording and the manual. `get_instructions` returns both. They're written together because they're one piece of writing from the same sources; the queue agent that follows its instructions comes in Phase 4.
- The agent in three modules: `agent/api.py` (the backend client, the model and the retry settings), `agent/claim_agent.py` and `agent/__main__.py`, in place of `agent/main.py`.
- The claim agent: the pilot's five tools plus `search_documents` and `read_section`; a system prompt of the claim instructions and the documents' contents; `ModelRetryMiddleware`, `ToolRetryMiddleware` and `ModelCallLimitMiddleware` as in decision 5; and DeepSeek V4.1 Flash as the default model, with a 2-minute timeout.
- `work_claim(run_id, claim_id)`: starts the claim on a new thread, records a "Starts" step with the try number, streams the claim agent and posts each step, handles a failure as in decision 5, and returns the line from decision 2. Searches and section reads get steps such as "Searches the documents for wild animals" and "Reads section 9 of the claims manual", with the text in the detail.
- `run_claim(claim_id)` and the command line `uv run -m agent CLM-1001`, as in decision 9.
- The instructions page shows the queue instructions, the claim instructions and the contents of the two documents, which is everything in the agents' prompts, read only. The policy wording panel goes, with `get_policy_wording`.

The claim instructions follow the order in section 4 of the manual: read the claim, the policy and the claim history; find the benefit and read its section of the wording and the general exclusions; read the manual's sections on documents, the payout and interpretation, and look up anything else the claim raises, such as a third claim in 12 months, an animal or meals without receipts; check the documents and the story against each other; decide approve, decline or refer as section 2 of the manual describes; work out the payout by section 10 of the wording and section 6 of the manual; record the decision with a reason of two or three sentences and the section it rests on, in the wording or the manual; pay a payout of $1,000 or less; and finish in one sentence. They tell the agent to take every rule and figure from the sections it reads, not from memory.

The queue instructions: list the waiting claims; write a to-do list with one item per claim it will work, up to the run's cap, oldest submitted first; work one claim at a time, marking its item in progress, then done or left for a handler from the line `work_claim` returns; leave a claim that's back in the queue as to do and try it again after the others; check the queue again before finishing; and finish with a short summary for the handlers: what was decided, what waits for sign-off, what was left for a handler and why, and anything that looks wrong, such as an approval that wasn't paid.

**Why this way:** see decisions 1, 2, 5, 7, 8 and 9. The claim agent comes before the queue agent because the queue agent's only job is to hand claims to it.

- [x] `GET /api/instructions` returns the queue instructions and the claim instructions. `GET /api/policy-wording` returns 404.
- [x] A stub-model test of `run_claim` on CLM-1001: the agent reads the claim, the policy and the history, searches the documents, reads section 3 of the wording, approves $420.00 and pays it. The claim is `decided` and paid, its steps include "Reads section 3 of the policy wording" with the section's text, and the line is "CLM-1001: approved, $420.00, paid."
- [x] A test shows the claim agent's system prompt holds the claim instructions and the contents of both documents, and none of their text, such as "reasonable extra costs".
- [x] A model call that fails once is retried: the claim is decided and has no `failure` step.
- [x] A claim whose model keeps failing is `waiting` after its first try, with a `failure` step naming the error, and the line says it's back in the queue. Run again, it fails again and is `left_for_handler`.
- [x] A claim agent that stops without recording a decision, and one that keeps calling tools past 25 model calls, each count as a failure.
- [x] A model that fails after recording the decision leaves the claim decided with one decision. The failure is a step, the line gives the decision and what went wrong, and starting the claim again returns 409.
- [x] A blocked payment still goes back to the model as the backend's refusal, and the claim waits for sign-off with no payment.
- [x] The default model is `deepseek/deepseek-v4.1-flash` with low reasoning effort, and `MODEL_NAME` overrides it.
- [x] `uv run -m agent CLM-1001` works CLM-1001 in a run of its own with a cap of 1 and prints the line.
- [x] The instructions page shows both sets of instructions and the contents of both documents, with nothing to edit (vitest and an end-to-end test).
- [x] `git grep -n -E "from backend|import backend" -- agent ":!agent/tests"` and `git grep -n evals -- backend agent` find nothing.
- [x] Live, after `npm run seed` and with the backend running: `uv run -m agent CLM-1001` on DeepSeek decides CLM-1001 with a reason of two or three sentences and a section, and `GET /api/claims/CLM-1001/steps` shows the sections it read. (It approved $420.00 and paid it, citing "Policy wording, section 3, Trip Delay", after reading 12 sections of the wording and the manual, in 24 seconds.)
- [x] `npm run check` passes.

## Phase 4: The queue agent

**Builds:** `agent/queue_agent.py`: the tools `list_waiting_claims`, `write_todos` and `work_claim`; the `FinishCheck` middleware from decision 6, with the two retry middlewares; and `run_queue(max_claims)`, which starts the run, streams the queue agent with an opening message that gives the cap, and stores its last reply as the summary with `finish_run`. The command line gains `uv run -m agent` and `uv run -m agent --max 5`.

**Why this way:** see decisions 1, 3, 4 and 6.

- [x] A stub-model test of a run capped at 2: the queue agent lists the waiting claims, writes a to-do list of two items, works both, ticks them off and finishes with a summary. `GET /api/runs/latest` shows the list as last written, both done, and the summary. The other 23 claims are `waiting`.
- [x] In that run, each claim's steps are on that claim, the second claim agent's first model call holds only its system prompt and its own claim, and the queue agent's `work_claim` results are the one-line reports.
- [x] In a run capped at 1, a second `work_claim` returns the backend's refusal as its line, and that claim stays `waiting` with no steps.
- [x] A claim whose model fails doesn't stop the run: the queue agent works the next claim, then tries the failed one again, which is decided on its second try.
- [x] A claim that fails twice is `left_for_handler`, its to-do item is marked left for a handler, and the run finishes with a summary.
- [x] The check for missed claims: a queue agent that tries to finish after one claim of a run capped at 2 gets a message naming the waiting claims, works another and then finishes. One that keeps trying to finish is let go after three reminders.
- [x] `uv run -m agent --max 5` runs the queue agent with a cap of 5, and `uv run -m agent` with a cap of the number of waiting claims. Each prints the claims' lines and the summary.
- [x] Live, after `npm run seed` and with the backend running: `uv run -m agent --max 5` on DeepSeek works five claims, prints five lines and a summary, and leaves 20 claims `waiting`. `GET /api/runs/latest` shows a to-do list with all five items done or left for a handler. (It took the five oldest claims, CLM-1001, 1008, 1011, 1018 and 1010, in about two and a half minutes. The first run marked the referred CLM-1018 left for a handler and miscounted the approvals in its summary, so the queue instructions now say a referral is a decision and the summary counts from the lines `work_claim` returns. The rerun marked all five done and its counts added up.)
- [x] `npm run check` passes.

## Phase 5: The dashboard

**Builds:**

- Types and an API client for runs, the new status and the `failure` step kind.
- On the queue page, a panel for the latest run: when it started, its cap, whether it's working or finished, its to-do list with each item's status, and its summary once it has one. It polls every two seconds with the rest of the page. A run with no to-do list, such as one named claim, shows just its summary.
- A fifth status count and badge, Left for a handler, in Raspberry with white text.
- On the claim page, `failure` steps in the alert style with the error, and a note on a claim left for a handler that the agent couldn't decide it after two tries.

**Why this way:** the to-do list goes on the queue page, as the brief asks, because that's where the team watches the run as a whole. The steps panel already shows what the agent read, so the claim page needs no new panel for it.

- [x] Vitest tests, with the API stubbed: the run panel renders each to-do status, the cap, working and finished, and the summary; it picks up a change at the next poll; and the page says when the agent hasn't run yet. The queue shows five counts, and the activity panel shows a `failure` step with its error.
- [x] An end-to-end test stands in for the agent through the API, in the shared run: with the queue page open, it writes a to-do list with CLM-1004 to do, then in progress, then done, and the page shows each without a reload.
- [x] An end-to-end test starts CLM-1005 and fails it twice, with its page open. The page shows both `failure` steps and Left for a handler, and the queue shows Left for a handler on its row.
- [x] In the browser, with the Playwright MCP server, the run panel, the new badge and the `failure` steps match `docs/BRAND.md`, light and dark. (Checked from screenshots taken with Playwright's Chromium, light and dark, as in the pilot, because the Playwright MCP server isn't loaded in this session.)
- [x] `npm run check` passes.

## Phase 6: A live trial and the documents

**Builds:** no new features. This phase runs a trial of five claims on the default model with the dashboard open, fixes what it turns up (in the instructions, the labels or the layout), and brings the documents up to date:

- `docs/SPEC.md`: decisions follow the policy wording and the claims manual, which leaves "Not for now"; the team sees the run's to-do list and summary, what the agent read on each claim, and claims left for a handler; and no claim is decided or paid twice.
- `docs/TECH_STACK.md`: the queue agent and the claim agent on `create_agent` with LangChain's middleware, their entry points, and DeepSeek V4.1 Flash as the default model.
- `docs/STATUS.md`: what's built, how to run it, and that one run works at a time.

**Why:** the stub-model tests show the parts fit together, and only a real model shows how the agent plans, looks things up and recovers.

- [x] After `npm run seed` and `npm run dev`, with the queue page open, `uv run -m agent --max 5` works five claims on its own. The to-do list appears, fills in and is ticked off as it goes, the five claims leave Waiting, the other 20 stay Waiting, and the summary appears when the run finishes. (It worked CLM-1001, 1008, 1011, 1018 and 1010 in 2 minutes 15 seconds. A headless browser on the queue page recorded the list appearing with CLM-1001 in progress, then each item ticked off in turn, then the summary.)
- [x] Each of the five claims' pages shows its steps, including the searches and the sections read, and its decision with a reason and a section.
- [x] Anything the trial turns up is fixed and noted here. (The trial needed no new fixes: the two that Phase 4's live runs found were already in the queue instructions. Each claim agent read 10 to 12 of the 26 sections, mostly the ones its instructions name. That is thorough rather than wasteful, and narrowing it is worth measuring against the handlers' decisions before changing it.)
- [x] `docs/SPEC.md`, `docs/TECH_STACK.md` and `docs/STATUS.md` describe the product as it now is.
- [x] `npm run check` passes: ruff, pyright, pytest, ESLint, Prettier, tsc, vitest and Playwright.

## Not in this plan

- Handlers acting on a claim left for a handler, such as putting it back in the queue or deciding it themselves. The brief asks only that it's left for them.
- Working claims in parallel. The queue agent hands over one claim at a time.
- Resuming a run's conversation after a crash. A stopped run's claims go back in the queue, and the next run starts its own plan.
- Searching the documents by meaning. Keyword search suits two short documents.
- Scoring the agent against `data/evals/`, and the sign-in, real payments and messages to customers the spec still leaves out.
