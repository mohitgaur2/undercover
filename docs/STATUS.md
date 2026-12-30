# Status

The claims pilot from `docs/PLAN.md`, built phase by phase.

## Built so far

- `backend/`: FastAPI on SQLite. `backend/db.py` creates `backend/undercover.db` from `data/` on first use (never `data/evals/`). Read routes: `list_claims`, `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `list_handlers`, `get_agent_instructions` and `health`. Write routes: `start_claim`, `release_claim`, `add_step`, `decide_claim`, `pay_claim` and `sign_off_claim`, which enforce the rules: a payout no more than the amount claimed, and a payout over $1,000.00 paid only after a handler allowed over the limit signs off
- `backend/agent_instructions.md`: the agent's instructions, served read-only
- `agent/`: the UnderCover Agent, LangChain's `create_agent` on OpenRouter. `run(claim_id, thread_id)` loads its instructions from the backend, starts the claim, and records each tool call, tool result and reply as a step. Its six tools (`get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `decide_claim`, `pay_claim`) only call the backend's API. A run that ends without a decision, or fails before one, puts the claim back to waiting
- `dashboard/`: React, Vite and TypeScript, to the brand in light and dark mode. The queue (`#/`) with a count for each state, each claim in full (`#/claims/CLM-1001`) with its policy, claim history, the agent's decision and its steps as they happen, sign-off for a payout over $1,000.00, and the agent's instructions read only (`#/instructions`). Both screens poll every two seconds while claims are waiting or in progress
- `e2e/`: one test that the queue loads

## Commands

- `npm run dev`: the backend on port 8000 and the dashboard on port 5173
- `uv run -m backend.seed`: rebuild the database from `data/`, putting every claim back to waiting
- `uv run -m agent`: work every waiting claim in queue order (needs the backend running)
- `uv run -m agent CLM-1001`: work one claim. A failed claim is reported, with the command to run it again
- `npm run check`: every check

The agent uses `openai/gpt-6-luna` with low reasoning effort, or the model in `MODEL_NAME`, such as `openrouter/free`. It needs `OPENROUTER_API_KEY` in `.env`
