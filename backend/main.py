"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import Iterator
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException

from backend import db

app = FastAPI(title="UnderCover")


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
        "SELECT kind, text, created_at FROM steps WHERE claim_id = ? ORDER BY step_id",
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
