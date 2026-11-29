# Status

The claims pilot is being built from `docs/PLAN.md`. Done so far: Phases 1 to 3.

## What's built

- `backend/`: FastAPI and SQLite. The database is `backend/undercover.db`, created from `data/` on first start. Read operations for the claims queue, a claim in full, a policy with its plan's limits, a customer's claim history (no contact details) and the handlers. The claim workflow: starting a claim, recording the agent's steps, recording a decision, paying and signing off. A payout over the limit in `data/company.json` ($1,000) waits for a handler's sign-off, and the payment operation refuses it until then.
- `agent/`: the UnderCover Agent, LangChain's `create_agent` on OpenRouter. `run(claim_id, thread_id)` fetches the instructions (`backend/instructions.md`) and the policy wording from the API, starts the claim, and records every message, tool call and tool result as a step. Its five tools each make one API call: `get_claim`, `get_policy`, `get_claim_history`, `record_decision` and `pay_claim`. The backend's refusals go back to the model as text.
- `dashboard/`: one page that shows whether the backend is up.
- `e2e/`: one test of that page.

## How to run it

- `npm run dev` starts the backend on port 8000 and the dashboard on http://localhost:5173.
- `uv run -m agent CLM-1001` runs the agent on one claim, and `uv run -m agent` works through every waiting claim. The backend must be running.
- `uv run -m backend.seed` rebuilds the database from `data/`, to start the pilot over.
- `npm run check` runs every check.
