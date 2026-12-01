"""The UnderCover database: SQLite, seeded from data/."""

import json
import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

DATA = Path(__file__).parent.parent / "data"
COMPANY = DATA / "company.json"
POLICY_WORDING = DATA / "policy_wording.md"
DEFAULT_PATH = Path(__file__).parent / "undercover.db"

SCHEMA = """
CREATE TABLE runs (
    run_id TEXT PRIMARY KEY,
    max_claims INTEGER NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    summary TEXT,
    todos TEXT NOT NULL
);
CREATE TABLE claims (
    claim_id TEXT PRIMARY KEY,
    policy_id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    status TEXT NOT NULL,
    run_id TEXT REFERENCES runs,
    thread_id TEXT,
    tries INTEGER NOT NULL,
    record TEXT NOT NULL
);
CREATE TABLE policies (policy_id TEXT PRIMARY KEY, record TEXT NOT NULL);
CREATE TABLE customers (customer_id TEXT PRIMARY KEY, record TEXT NOT NULL);
CREATE TABLE plans (plan TEXT PRIMARY KEY, record TEXT NOT NULL);
CREATE TABLE handlers (handler_id TEXT PRIMARY KEY, record TEXT NOT NULL);
CREATE TABLE decisions (
    claim_id TEXT PRIMARY KEY REFERENCES claims,
    decision TEXT NOT NULL,
    payout_cents INTEGER NOT NULL,
    reason TEXT NOT NULL,
    policy_section TEXT NOT NULL,
    decided_at TEXT NOT NULL,
    signed_off_by TEXT REFERENCES handlers,
    signed_off_at TEXT
);
CREATE TABLE payments (
    claim_id TEXT PRIMARY KEY REFERENCES claims,
    amount_cents INTEGER NOT NULL,
    paid_at TEXT NOT NULL
);
CREATE TABLE steps (
    step_id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL REFERENCES claims,
    thread_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    label TEXT NOT NULL,
    detail TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def path() -> Path:
    """Return the database file, from UNDERCOVER_DB or the default."""
    return Path(os.getenv("UNDERCOVER_DB", str(DEFAULT_PATH)))


def connect() -> sqlite3.Connection:
    """Open the database with rows that read like dictionaries."""
    db = sqlite3.connect(path(), check_same_thread=False)
    db.row_factory = sqlite3.Row
    return db


def load(name: str) -> Any:
    """Read one of the JSON files in data/."""
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def seed() -> dict[str, int]:
    """Rebuild the database from data/ and return the number of rows in each table."""
    path().unlink(missing_ok=True)
    claims = []
    for claim in load("claims.json"):
        del claim["status"]
        claims.append(
            (
                claim["claim_id"],
                claim["policy_id"],
                claim["customer_id"],
                json.dumps(claim),
            )
        )
    records = {
        "policies": [(p["policy_id"], json.dumps(p)) for p in load("policies.json")],
        "customers": [
            (c["customer_id"], json.dumps(c)) for c in load("customers.json")
        ],
        "plans": [(p["plan"], json.dumps(p)) for p in load("plans.json")["plans"]],
        "handlers": [(h["handler_id"], json.dumps(h)) for h in load("handlers.json")],
    }
    db = connect()
    with db:
        db.executescript(SCHEMA)
        db.executemany(
            "INSERT INTO claims VALUES (?, ?, ?, 'waiting', NULL, NULL, 0, ?)", claims
        )
        for table, rows in records.items():
            db.executemany(f"INSERT INTO {table} VALUES (?, ?)", rows)  # noqa: S608
    db.close()
    return {"claims": len(claims)} | {
        table: len(rows) for table, rows in records.items()
    }


def ensure() -> None:
    """Seed the database if it doesn't exist yet."""
    if not path().exists():
        seed()


def company() -> dict[str, Any]:
    """Read the company settings."""
    return json.loads(COMPANY.read_text(encoding="utf-8"))


def payout_limit_cents() -> int:
    """Return the payout above which a handler must sign off, in cents."""
    return cents(company()["payout_approval_limit"])


def cents(dollars: float) -> int:
    """Convert dollars to whole cents."""
    return round(dollars * 100)


def dollars(amount_cents: int) -> float:
    """Convert whole cents to dollars."""
    return amount_cents / 100


def money(amount_cents: int) -> str:
    """Format cents as US dollars, such as $1,250.00."""
    return f"${amount_cents / 100:,.2f}"


def now() -> str:
    """Return the current time in UTC as an ISO 8601 string."""
    return datetime.now(UTC).isoformat(timespec="seconds")
