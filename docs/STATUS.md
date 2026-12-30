# Status

The claims pilot from `docs/PLAN.md` is built: all six phases. Waiting: a full run of the queue on the default model, which needs OpenRouter credit (see Phase 6 in `docs/PLAN.md`).

## What's built

- `backend/`: FastAPI on SQLite.
  - `backend/db.py` creates `backend/undercover.db` from `data/` on first use. It never reads `data/evals/`.
  - Read routes: `list_claims`, `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `list_handlers`, `get_agent_instructions` and `health`.
  - Write routes: `start_claim`, `release_claim`, `add_step`, `decide_claim`, `pay_claim` and `sign_off_claim`. They enforce the rules: a payout no more than the amount claimed, and a payout over $1,000.00 paid only after a handler who is allowed over the limit signs off.
- `backend/agent_instructions.md`: the agent's instructions, served read only.
- `agent/`: the UnderCover Agent, LangChain's `create_agent` on OpenRouter.
  - `run(claim_id, thread_id)` loads its instructions from the backend, starts the claim, and records each tool call, tool result and reply as a step.
  - Its six tools (`get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `decide_claim`, `pay_claim`) only call the backend's API.
  - A run that ends without a decision, or fails before one, puts the claim back to waiting. A failure after a decision keeps the decision.
- `dashboard/`: React, Vite and TypeScript, to the brand in light and dark mode.
  - The queue (`#/`), with a count for each state.
  - Each claim in full (`#/claims/CLM-1001`): its policy, claim history, the agent's decision, and the agent's steps as they happen.
  - Sign-off for a payout over $1,000.00.
  - The agent's instructions, read only (`#/instructions`).
  - Both screens poll every two seconds while claims are waiting or in progress.
- `e2e/`: Playwright tests of the queue, live steps and decisions, sign-off and the instructions. They run on their own backend (port 8001, database `e2e/e2e.db`) and dashboard (port 5174), so they never touch the database behind `npm run dev`.

## Commands

- `npm run dev`: the backend on port 8000 and the dashboard on http://localhost:5173.
- `uv run -m agent`: work every waiting claim in queue order. It needs the backend running.
- `uv run -m agent CLM-1001`: work one claim. A failed claim is reported, with the command to run it again, and the command exits with an error.
- `uv run -m backend.seed`: rebuild the database from `data/`, putting every claim back to waiting.
- `npm run check`: every check. `npm run e2e` runs only the Playwright tests.

The agent uses `openai/gpt-6-luna` with low reasoning effort, or the model in `MODEL_NAME`, such as `openrouter/free`. It needs `OPENROUTER_API_KEY` in `.env`.

## Not built

As the spec sets out: the claims manual, sign-in, real payments and messages to customers. Scoring the agent against `data/evals/` is for a later day.
