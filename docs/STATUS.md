# Status

The claims pilot is being built from `docs/PLAN.md`. Done so far: Phases 1 to 5.

## What's built

- `backend/`: FastAPI and SQLite. The database is `backend/undercover.db`, created from `data/` on first start. Read operations for the claims queue, a claim in full, a policy with its plan's limits, a customer's claim history (no contact details) and the handlers. The claim workflow: starting a claim, recording the agent's steps, recording a decision, paying and signing off. A payout over the limit in `data/company.json` ($1,000) waits for a handler's sign-off, and the payment operation refuses it until then.
- `agent/`: the UnderCover Agent, LangChain's `create_agent` on OpenRouter. `run(claim_id, thread_id)` fetches the instructions (`backend/instructions.md`) and the policy wording from the API, starts the claim, and records every message, tool call and tool result as a step. Its five tools each make one API call: `get_claim`, `get_policy`, `get_claim_history`, `record_decision` and `pay_claim`. The backend's refusals go back to the model as text.
- `dashboard/`: React, Vite and TypeScript with react-router, in the UnderCover brand, light and dark. The queue page shows a count for each status and every claim with where it stands. The claim page shows the story, the items, the documents, the agent's decision with its reason, section, sign-off and payment, the policy with its limits, and the claim history. The agent activity panel shows each step as it happens, and a refused step stands out. A claim waiting for sign-off has a sign-off panel: the handler picks their name and signs off, which pays the claim. The instructions page shows the agent's instructions and the policy wording, read only. The queue and the claim page poll the backend every two seconds.
- `e2e/`: Playwright tests of the queue, a claim, the agent's steps, sign-off, the instructions page and the brand's backgrounds. The tests stand in for the agent through the API. They run on their own backend (port 8001), database (`e2e/undercover-e2e.db`, rebuilt each run) and dashboard (port 5174), so they never touch the dev database.

## How to run it

- `npm run dev` starts the backend on port 8000 and the dashboard on http://localhost:5173.
- `uv run -m agent CLM-1001` runs the agent on one claim, and `uv run -m agent` works through every waiting claim. The backend must be running.
- `npm run seed` (or `uv run -m backend.seed`) rebuilds the database from `data/`, to start the pilot over.
- `npm run check` runs every check.
