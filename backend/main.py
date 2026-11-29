"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException

from backend import db
from backend.models import (
    Claim,
    ClaimSummary,
    Decision,
    Handler,
    Payment,
    PlanLimits,
    Policy,
    PreviousClaim,
    SignOff,
)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    db.ensure()
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)


def database() -> Iterator[sqlite3.Connection]:
    connection = db.connect()
    try:
        yield connection
    finally:
        connection.close()


Db = Annotated[sqlite3.Connection, Depends(database)]


def find(
    connection: sqlite3.Connection, table: str, key: str, value: str
) -> sqlite3.Row:
    """Return one row by its id, or raise a 404."""
    row = connection.execute(
        f"SELECT * FROM {table} WHERE {key} = ?",  # noqa: S608
        (value,),
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"There is no {key.removesuffix('_id')} {value}.")
    return row


def record_of(
    connection: sqlite3.Connection, table: str, key: str, value: str
) -> dict[str, Any]:
    """Return the JSON record from data/ for one row, or raise a 404."""
    return json.loads(find(connection, table, key, value)["record"])


def load_claim(connection: sqlite3.Connection, claim_id: str) -> Claim:
    """Return a claim in full, with its decision, sign-off and payment."""
    row = find(connection, "claims", "claim_id", claim_id)
    customer = record_of(connection, "customers", "customer_id", row["customer_id"])
    claim = Claim(
        **json.loads(row["record"]),
        customer_name=customer["name"],
        status=row["status"],
        thread_id=row["thread_id"],
        decision=None,
        sign_off=None,
        payment=None,
    )
    decision = connection.execute(
        "SELECT * FROM decisions WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if decision:
        claim.decision = Decision(
            decision=decision["decision"],
            payout=db.dollars(decision["payout_cents"]),
            reason=decision["reason"],
            policy_section=decision["policy_section"],
            decided_at=decision["decided_at"],
        )
        if decision["signed_off_by"]:
            handler = record_of(
                connection, "handlers", "handler_id", decision["signed_off_by"]
            )
            claim.sign_off = SignOff(
                handler_id=handler["handler_id"],
                handler_name=handler["name"],
                signed_off_at=decision["signed_off_at"],
            )
    payment = connection.execute(
        "SELECT * FROM payments WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if payment:
        claim.payment = Payment(
            amount=db.dollars(payment["amount_cents"]), paid_at=payment["paid_at"]
        )
    return claim


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims(connection: Db) -> list[ClaimSummary]:
    """List the claims in the queue with where each one stands."""
    rows = connection.execute(
        """SELECT claims.record, claims.status, customers.record AS customer,
                  decisions.decision, decisions.payout_cents
           FROM claims
           JOIN customers USING (customer_id)
           LEFT JOIN decisions USING (claim_id)
           ORDER BY claims.claim_id"""
    ).fetchall()
    summaries = []
    for row in rows:
        record = json.loads(row["record"])
        summaries.append(
            ClaimSummary(
                claim_id=record["claim_id"],
                customer_name=json.loads(row["customer"])["name"],
                claim_type=record["claim_type"],
                summary=record["summary"],
                amount_claimed=record["amount_claimed"],
                submitted_on=record["submitted_on"],
                status=row["status"],
                decision=row["decision"],
                payout=None
                if row["payout_cents"] is None
                else db.dollars(row["payout_cents"]),
            )
        )
    return summaries


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str, connection: Db) -> Claim:
    """Get a claim in full, with its decision, sign-off and payment."""
    return load_claim(connection, claim_id)


@app.get("/api/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str, connection: Db) -> Policy:
    """Get a policy with its plan's limits."""
    policy = record_of(connection, "policies", "policy_id", policy_id)
    plan = record_of(connection, "plans", "plan", policy["plan"])
    return Policy(**policy, plan_limits=PlanLimits(**plan))


@app.get("/api/customers/{customer_id}/claims", operation_id="get_claim_history")
def get_claim_history(customer_id: str, connection: Db) -> list[PreviousClaim]:
    """Get a customer's earlier claims."""
    customer = record_of(connection, "customers", "customer_id", customer_id)
    return [PreviousClaim(**claim) for claim in customer["previous_claims"]]


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers(connection: Db) -> list[Handler]:
    """List the claims handlers."""
    rows = connection.execute(
        "SELECT record FROM handlers ORDER BY handler_id"
    ).fetchall()
    return [Handler(**json.loads(row["record"])) for row in rows]
