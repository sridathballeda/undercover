# Status

The claims pilot and the harness are built: all six phases of `docs/PLAN.md` and of `docs/PLAN_HARNESS.md` are done.

After pulling the harness, run `npm run seed`: the database has new tables and columns.

## What's built

- `backend/`: FastAPI and SQLite. The database is `backend/undercover.db`, created from `data/` on first start; `data/evals/` and `data/security/` are never read. Every operation has an `operation_id`, a one-line docstring and only required inputs, which a test checks.
  - Records: the queue, a claim in full, a policy with its plan's limits, a customer's claim history (no contact details), the handlers, and the agent's instructions for running the queue and for working a claim (`backend/instructions/`).
  - The claim workflow: starting a claim, recording the agent's steps, recording a decision, paying and signing off. A payout over the limit in `data/company.json` ($1,000) waits for a handler's sign-off, and the payment operation refuses it until then.
  - Runs: every claim is started inside a run, which has a cap (`max_claims`), a to-do list and, once finished, a summary. Starting a claim takes the run and a thread id, starts only a waiting claim, and refuses a claim new to the run once the run is at its cap. `fail_claim` records a failure as a step and puts a claim in progress back in the queue, or leaves it for a handler (`left_for_handler`) on its second try; a decided claim keeps its decision. Starting a run first puts back any claim an earlier run left in progress, as a failed try, so one run at a time is assumed.
  - The documents (`backend/documents.py`): `list_documents` gives the policy wording and the claims manual with their versions and contents, `read_section` returns one numbered section, and `search_documents` returns up to three sections that best match some words, ranked by how many of the words they hold and then how often, with the matching paragraphs.
- `agent/`: the UnderCover Agent, two agents made with LangChain's `create_agent` on OpenRouter, with `deepseek/deepseek-v4.1-flash` at low reasoning effort, or `MODEL_NAME`, and a 2-minute timeout per model call. Neither imports the backend.
  - The queue agent (`agent/queue_agent.py`): `run_queue(max_claims)` starts a run and a queue agent with three tools: `list_waiting_claims`, `write_todos` (the whole to-do list, stored on the run) and `work_claim`, which hands a claim to a new claim agent and returns one line. `FinishCheck`, an `after_model` middleware, sends the agent back to work, up to three times, if it tries to finish while waiting claims are still within the run's cap. Its last reply is stored as the run's summary.
  - The claim agent (`agent/claim_agent.py`): its system prompt is the claim instructions followed by the contents of the policy wording and the claims manual, and it looks up their text with `search_documents` and `read_section`. Its other tools are `get_claim`, `get_policy`, `get_claim_history`, `record_decision` and `pay_claim`, and the backend's refusals go back to the model as text. `work_claim(run_id, claim_id)` starts the claim, runs a new claim agent on it, posts every step to the claim, and returns a line built from the backend's record. A claim that fails, or whose agent stops without a decision, goes to `fail_claim`. `run_claim(claim_id)` works one named claim in a run of its own.
  - Recovery: `ModelRetryMiddleware` and `ToolRetryMiddleware` retry a failed call twice with backoff, and `ModelCallLimitMiddleware` stops a claim agent after 25 model calls. `agent/api.py` holds the backend client, the model and the retries.
- `dashboard/`: React, Vite and TypeScript with react-router, in the UnderCover brand, light and dark. Each status has a brand color, used for its badge and its count: waiting is Cerulean, in progress Marigold, waiting for sign-off Coral, decided Sea Green and left for a handler Raspberry. Decisions take the three side-by-side colors: approved Sea Green, referred Marigold and declined Coral.
  - The queue: a count for each status, as a tile filled with its color; the agent's latest run, with when it started, its cap, how many items are done with a bar that has a colored segment per item, its to-do list with each item's status as it goes, and its summary, rendered as Markdown, once it finishes; and every claim with where it stands.
  - A claim: the story, the items, the documents, the agent's decision with its reason, section, sign-off and payment, in a panel filled with the decision's color (or Raspberry for a claim left for a handler), the agent's activity step by step with a colored dot for each kind of step (including each search and section it read, and any failure in the alert style), the policy with its limits and the claim history. A claim waiting for sign-off has a sign-off panel: the handler picks their name (there's no sign-in) and signs off, which pays the claim.
  - The instructions: the instructions for running the queue and for working a claim, and the contents of the two documents the agent looks up, read only.
  - The queue, the run and the claim page poll the backend every two seconds.
- `e2e/`: Playwright tests of the queue, a claim, the agent's steps, sign-off, the run's to-do list, a claim failing twice, the instructions page, the brand's backgrounds and the colors of the counts. They stand in for the agent through the API, in one run that a setup project starts before the tests, and run on their own backend (port 8001), database (`e2e/undercover-e2e.db`, rebuilt each run) and dashboard (port 5174), so they never touch the dev database.

## How to run it

- `npm run dev` starts the backend on port 8000 and the dashboard on http://localhost:5173.
- With the backend running, `uv run -m agent` works every waiting claim, `uv run -m agent --max 5` caps the run at five claims and leaves the rest waiting, and `uv run -m agent CLM-1001` works one claim in a run of its own. Each prints a line per claim as it goes, then the summary. Watch the run on the queue page, and a claim's steps on its page. For a trial with the real model, reseed first and cap the run at five claims; a trial of five takes about two and a half minutes.
- `npm run seed` (or `uv run -m backend.seed`) rebuilds the database from `data/`, to start over.
- `npm run check` runs every check: ruff, pyright, pytest, ESLint, Prettier, tsc, vitest and Playwright.

## Not built yet

As the spec says: sign-in, real payments and messages to customers. Handlers can sign off but can't change the agent's decision or act on a claim left for a handler. Claims are worked one at a time, and one run at a time. The agent hasn't been scored against `data/evals/`.
