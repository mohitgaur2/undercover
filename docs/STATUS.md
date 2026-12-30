# Status

The claims pilot from `docs/PLAN.md`, built phase by phase.

## Built so far

- `backend/`: FastAPI on SQLite. `backend/db.py` creates `backend/undercover.db` from `data/` on first use (never `data/evals/`). Read routes: `list_claims`, `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `list_handlers` and `health`
- `agent/`: the skeleton's entry point `run(claim_id, thread_id)`, not yet working claims
- `dashboard/`: the skeleton's page that shows whether the backend is up
- `e2e/`: one test of that page

## Commands

- `npm run dev`: the backend on port 8000 and the dashboard on port 5173
- `uv run -m backend.seed`: rebuild the database from `data/`, putting every claim back to waiting
- `npm run check`: every check
