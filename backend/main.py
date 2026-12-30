"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from backend import db

app = FastAPI(title="UnderCover")
INSTRUCTIONS = Path(__file__).parent / "agent_instructions.md"


def get_db() -> Iterator[sqlite3.Connection]:
    conn = db.connect()
    try:
        yield conn
    finally:
        conn.close()


Database = Annotated[sqlite3.Connection, Depends(get_db)]


def find(conn: sqlite3.Connection, table: str, key: str, value: str) -> sqlite3.Row:
    row = conn.execute(
        f"SELECT * FROM {table} WHERE {key} = ?",  # noqa: S608
        (value,),
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"No {table[:-1]} {value}")
    return row


def customer_name(conn: sqlite3.Connection, customer_id: str) -> str:
    row = find(conn, "customers", "customer_id", customer_id)
    return json.loads(row["details"])["name"]


def decision_of(row: sqlite3.Row) -> dict[str, Any] | None:
    if row["decision"] is None:
        return None
    return {
        "decision": row["decision"],
        "payout": row["payout"],
        "reasons": row["reasons"],
        "policy_section": row["policy_section"],
    }


def payment_of(conn: sqlite3.Connection, claim_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT p.amount, p.paid_at, h.name AS signed_off_by FROM payments p"
        " LEFT JOIN handlers h ON h.handler_id = p.signed_off_by"
        " WHERE p.claim_id = ?",
        (claim_id,),
    ).fetchone()
    return None if row is None else dict(row)


def claim_view(conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
    steps = conn.execute(
        "SELECT step_id, kind, text, created_at FROM steps"
        " WHERE claim_id = ? ORDER BY step_id",
        (row["claim_id"],),
    ).fetchall()
    return {
        **json.loads(row["details"]),
        "customer_name": customer_name(conn, row["customer_id"]),
        "status": row["status"],
        "decision": decision_of(row),
        "payment": payment_of(conn, row["claim_id"]),
        "steps": [dict(step) for step in steps],
    }


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims(conn: Database) -> list[dict[str, Any]]:
    """List the claims in queue order, with where each one stands."""
    rows = conn.execute("SELECT * FROM claims ORDER BY position").fetchall()
    claims = []
    for row in rows:
        details = json.loads(row["details"])
        claims.append(
            {
                "claim_id": row["claim_id"],
                "customer_name": customer_name(conn, row["customer_id"]),
                "claim_type": details["claim_type"],
                "submitted_on": details["submitted_on"],
                "amount_claimed": details["amount_claimed"],
                "status": row["status"],
                "decision": row["decision"],
                "payout": row["payout"],
            }
        )
    return claims


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str, conn: Database) -> dict[str, Any]:
    """Get one claim in full, with its decision, payment and the agent's steps."""
    return claim_view(conn, find(conn, "claims", "claim_id", claim_id))


@app.get("/api/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str, conn: Database) -> dict[str, Any]:
    """Get a policy with its plan's limits and the add-ons it includes."""
    policy = json.loads(find(conn, "policies", "policy_id", policy_id)["details"])
    catalog = db.plans()
    return {
        **policy,
        "plan_details": next(
            p for p in catalog["plans"] if p["plan"] == policy["plan"]
        ),
        "add_on_details": [
            a for a in catalog["add_ons"] if a["add_on"] in policy["add_ons"]
        ],
        "deductible_applies_to": catalog["deductible_applies_to"],
    }


@app.get("/api/customers/{customer_id}/history", operation_id="get_claim_history")
def get_claim_history(customer_id: str, conn: Database) -> dict[str, Any]:
    """Get a customer's earlier claims, without their contact details."""
    customer = json.loads(
        find(conn, "customers", "customer_id", customer_id)["details"]
    )
    return {
        "customer_id": customer_id,
        "name": customer["name"],
        "customer_since": customer["customer_since"],
        "previous_claims": customer["previous_claims"],
    }


@app.get("/api/policy-wording", operation_id="get_policy_wording")
def get_policy_wording() -> dict[str, str]:
    """Get the policy wording that every decision follows."""
    return {
        "version": db.company()["policy_wording_version"],
        "text": db.policy_wording(),
    }


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers(conn: Database) -> list[dict[str, Any]]:
    """List the claims handlers and whether each can sign off large payouts."""
    rows = conn.execute("SELECT * FROM handlers ORDER BY handler_id").fetchall()
    return [
        {**dict(row), "can_approve_over_limit": bool(row["can_approve_over_limit"])}
        for row in rows
    ]


class Step(BaseModel):
    kind: Literal["tool_call", "tool_result", "reply", "error"]
    text: str


class Decision(BaseModel):
    decision: Literal["approve", "decline", "refer"]
    payout: float = Field(ge=0)
    reasons: str
    policy_section: str


class Payment(BaseModel):
    amount: float


class SignOff(BaseModel):
    handler_id: str


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def move(conn: sqlite3.Connection, claim_id: str, start: str, end: str) -> None:
    row = find(conn, "claims", "claim_id", claim_id)
    if row["status"] != start:
        raise HTTPException(409, f"{claim_id} is {row['status']}, not {start}")
    conn.execute("UPDATE claims SET status = ? WHERE claim_id = ?", (end, claim_id))
    conn.commit()


def record_payment(
    conn: sqlite3.Connection, claim_id: str, amount: float, signed_off_by: str | None
) -> None:
    conn.execute(
        "INSERT INTO payments VALUES (?, ?, ?, ?)",
        (claim_id, amount, signed_off_by, now()),
    )


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str, conn: Database) -> dict[str, Any]:
    """Mark a waiting claim as in progress, as the agent starts on it."""
    move(conn, claim_id, "waiting", "in_progress")
    return get_claim(claim_id, conn)


@app.post("/api/claims/{claim_id}/release", operation_id="release_claim")
def release_claim(claim_id: str, conn: Database) -> dict[str, Any]:
    """Put an in-progress claim back to waiting, after a run without a decision."""
    move(conn, claim_id, "in_progress", "waiting")
    return get_claim(claim_id, conn)


@app.post("/api/claims/{claim_id}/steps", operation_id="add_step")
def add_step(claim_id: str, step: Step, conn: Database) -> dict[str, Any]:
    """Record one step the agent took on a claim."""
    find(conn, "claims", "claim_id", claim_id)
    created_at = now()
    cursor = conn.execute(
        "INSERT INTO steps (claim_id, kind, text, created_at) VALUES (?, ?, ?, ?)",
        (claim_id, step.kind, step.text, created_at),
    )
    conn.commit()
    return {
        "step_id": cursor.lastrowid,
        "kind": step.kind,
        "text": step.text,
        "created_at": created_at,
    }


@app.post("/api/claims/{claim_id}/decision", operation_id="decide_claim")
def decide_claim(claim_id: str, decision: Decision, conn: Database) -> dict[str, Any]:
    """Approve, decline or refer an in-progress claim, with the payout and reasons."""
    row = find(conn, "claims", "claim_id", claim_id)
    if row["status"] != "in_progress":
        raise HTTPException(409, f"{claim_id} is {row['status']}, not in_progress")
    claimed = json.loads(row["details"])["amount_claimed"]
    if decision.decision == "approve" and decision.payout <= 0:
        raise HTTPException(422, "An approval needs a payout above $0.00")
    if decision.decision != "approve" and decision.payout != 0:
        raise HTTPException(422, f"A {decision.decision} pays $0.00")
    if decision.payout > claimed:
        raise HTTPException(422, f"The payout is more than the ${claimed:,.2f} claimed")
    over_limit = decision.payout > db.company()["payout_approval_limit"]
    conn.execute(
        "UPDATE claims SET status = ?, decision = ?, payout = ?, reasons = ?,"
        " policy_section = ? WHERE claim_id = ?",
        (
            "awaiting_signoff" if over_limit else "decided",
            decision.decision,
            decision.payout,
            decision.reasons,
            decision.policy_section,
            claim_id,
        ),
    )
    conn.commit()
    return get_claim(claim_id, conn)


@app.post("/api/claims/{claim_id}/payment", operation_id="pay_claim")
def pay_claim(claim_id: str, payment: Payment, conn: Database) -> dict[str, Any]:
    """Pay an approved claim its payout, once any sign-off it needs is given."""
    row = find(conn, "claims", "claim_id", claim_id)
    if row["decision"] != "approve":
        raise HTTPException(409, f"{claim_id} is not approved, so it can't be paid")
    if payment_of(conn, claim_id) is not None:
        raise HTTPException(409, f"{claim_id} has already been paid")
    if row["status"] == "awaiting_signoff":
        raise HTTPException(
            409,
            f"The payout of ${row['payout']:,.2f} is over the approval limit,"
            " so it waits for a handler's sign-off",
        )
    if payment.amount != row["payout"]:
        raise HTTPException(
            409, f"The amount must be the approved payout, ${row['payout']:,.2f}"
        )
    record_payment(conn, claim_id, payment.amount, None)
    conn.commit()
    return get_claim(claim_id, conn)


@app.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off_claim")
def sign_off_claim(claim_id: str, sign_off: SignOff, conn: Database) -> dict[str, Any]:
    """Sign off a payout over the approval limit as a handler, which pays it."""
    row = find(conn, "claims", "claim_id", claim_id)
    handler = find(conn, "handlers", "handler_id", sign_off.handler_id)
    if row["status"] != "awaiting_signoff":
        raise HTTPException(409, f"{claim_id} is {row['status']}, not awaiting_signoff")
    if not handler["can_approve_over_limit"]:
        raise HTTPException(
            403, f"{handler['name']} can't sign off payouts over the approval limit"
        )
    record_payment(conn, claim_id, row["payout"], sign_off.handler_id)
    conn.execute("UPDATE claims SET status = 'decided' WHERE claim_id = ?", (claim_id,))
    conn.commit()
    return get_claim(claim_id, conn)


@app.get("/api/agent/instructions", operation_id="get_agent_instructions")
def get_agent_instructions() -> dict[str, str]:
    """Get the UnderCover Agent's instructions."""
    return {"instructions": INSTRUCTIONS.read_text(encoding="utf-8")}
