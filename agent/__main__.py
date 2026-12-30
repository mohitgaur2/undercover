"""Work claims from the command line.

uv run -m agent             works every waiting claim in queue order
uv run -m agent CLM-1001    works one claim
"""

import sys
from typing import Any
from uuid import uuid4

from agent.main import RunFailed, backend, run

STATES = {
    "decided": "decided",
    "awaiting_signoff": "waiting for sign-off",
}


def waiting_claims() -> list[str]:
    """Return the ids of the waiting claims, in queue order."""
    with backend() as client:
        claims = client.get("/api/claims").json()
    return [c["claim_id"] for c in claims if c["status"] == "waiting"]


def describe(claim: dict[str, Any]) -> str:
    """Describe how a claim ended, in one line."""
    decision = claim["decision"]
    paid = " and paid" if claim["payment"] else ""
    return (
        f"{claim['claim_id']}: {decision['decision']}, ${decision['payout']:,.2f}"
        f"{paid}, {STATES[claim['status']]}"
    )


def main(claim_ids: list[str]) -> int:
    """Work the claims given, or every waiting claim, and report each one."""
    failed = []
    for claim_id in claim_ids or waiting_claims():
        try:
            print(describe(run(claim_id, str(uuid4()))), flush=True)
        except RunFailed as failure:
            retry = f" Run it again with: uv run -m agent {claim_id}"
            print(
                f"{claim_id}: failed. {failure}{retry if failure.can_retry else ''}",
                flush=True,
            )
            failed.append(claim_id)
    if failed:
        print(f"{len(failed)} failed: {', '.join(failed)}")
        return 1
    print("Every claim worked.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
