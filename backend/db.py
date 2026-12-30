"""The UnderCover database: SQLite, seeded from the business data in data/."""

import json
import os
import sqlite3
from functools import cache
from pathlib import Path
from typing import Any

DATA = Path(__file__).parent.parent / "data"
DEFAULT_DATABASE = Path(__file__).parent / "undercover.db"

SCHEMA = """
CREATE TABLE claims (
    claim_id TEXT PRIMARY KEY,
    position INTEGER NOT NULL,
    policy_id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    status TEXT NOT NULL,
    details TEXT NOT NULL,
    decision TEXT,
    payout REAL,
    reasons TEXT,
    policy_section TEXT
);
CREATE TABLE policies (policy_id TEXT PRIMARY KEY, details TEXT NOT NULL);
CREATE TABLE customers (customer_id TEXT PRIMARY KEY, details TEXT NOT NULL);
CREATE TABLE handlers (
    handler_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    role TEXT NOT NULL,
    can_approve_over_limit INTEGER NOT NULL
);
CREATE TABLE steps (
    step_id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE payments (
    claim_id TEXT PRIMARY KEY,
    amount REAL NOT NULL,
    signed_off_by TEXT,
    paid_at TEXT NOT NULL
);
"""


def load_json(name: str) -> Any:
    """Read one JSON file from data/."""
    return json.loads((DATA / name).read_text(encoding="utf-8"))


@cache
def company() -> dict[str, Any]:
    """Return the company settings, including the payout approval limit."""
    return load_json("company.json")


@cache
def plans() -> dict[str, Any]:
    """Return the plans, the add-ons and where the deductible applies."""
    return load_json("plans.json")


@cache
def policy_wording() -> str:
    """Return the policy wording."""
    return (DATA / "policy_wording.md").read_text(encoding="utf-8")


def database_path() -> Path:
    """Return the database file, from UNDERCOVER_DB or the default."""
    return Path(os.getenv("UNDERCOVER_DB", str(DEFAULT_DATABASE)))


def seed(path: Path) -> None:
    """Create the database at path from data/, replacing any that is there."""
    path.unlink(missing_ok=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as conn:
        conn.executescript(SCHEMA)
        for position, claim in enumerate(load_json("claims.json")):
            details = {k: v for k, v in claim.items() if k != "status"}
            conn.execute(
                "INSERT INTO claims (claim_id, position, policy_id, customer_id,"
                " status, details) VALUES (?, ?, ?, ?, 'waiting', ?)",
                (
                    claim["claim_id"],
                    position,
                    claim["policy_id"],
                    claim["customer_id"],
                    json.dumps(details),
                ),
            )
        conn.executemany(
            "INSERT INTO policies VALUES (?, ?)",
            [(p["policy_id"], json.dumps(p)) for p in load_json("policies.json")],
        )
        conn.executemany(
            "INSERT INTO customers VALUES (?, ?)",
            [(c["customer_id"], json.dumps(c)) for c in load_json("customers.json")],
        )
        conn.executemany(
            "INSERT INTO handlers VALUES (?, ?, ?, ?)",
            [
                (h["handler_id"], h["name"], h["role"], h["can_approve_over_limit"])
                for h in load_json("handlers.json")
            ],
        )
    conn.close()


def connect() -> sqlite3.Connection:
    """Open the database, creating and seeding it on first use."""
    path = database_path()
    if not path.exists():
        seed(path)
    conn = sqlite3.connect(path, check_same_thread=False, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn
