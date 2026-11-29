"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException

from backend import db
from backend.models import (
    Claim,
    ClaimSummary,
    Decision,
    Handler,
    Instructions,
    NewDecision,
    NewPayment,
    NewSignOff,
    NewStep,
    Payment,
    PlanLimits,
    Policy,
    PolicyWording,
    PreviousClaim,
    SignOff,
    StartClaim,
    Step,
)

INSTRUCTIONS = Path(__file__).parent / "instructions.md"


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


STATUS_LABELS = {
    "waiting": "waiting",
    "in_progress": "in progress",
    "waiting_for_sign_off": "waiting for sign-off",
    "decided": "decided",
}


def refuse(message: str) -> HTTPException:
    """Return a 409 that explains why the backend won't do something."""
    return HTTPException(409, message)


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str, start: StartClaim, connection: Db) -> Claim:
    """Start work on a claim, moving it to in progress."""
    status = find(connection, "claims", "claim_id", claim_id)["status"]
    if status not in {"waiting", "in_progress"}:
        raise refuse(f"{claim_id} is {STATUS_LABELS[status]}, so it can't be started.")
    with connection:
        connection.execute(
            """UPDATE claims SET status = 'in_progress', thread_id = ?
               WHERE claim_id = ?""",
            (start.thread_id, claim_id),
        )
    return load_claim(connection, claim_id)


@app.post("/api/claims/{claim_id}/steps", operation_id="record_step")
def record_step(claim_id: str, step: NewStep, connection: Db) -> Step:
    """Record a step the agent took on a claim."""
    find(connection, "claims", "claim_id", claim_id)
    with connection:
        row = connection.execute(
            """INSERT INTO steps (claim_id, thread_id, kind, label, detail, created_at)
               VALUES (?, ?, ?, ?, ?, ?) RETURNING *""",
            (claim_id, step.thread_id, step.kind, step.label, step.detail, db.now()),
        ).fetchone()
    return Step(**dict(row))


@app.get("/api/claims/{claim_id}/steps", operation_id="list_steps")
def list_steps(claim_id: str, connection: Db) -> list[Step]:
    """List the steps the agent took on a claim, in order."""
    find(connection, "claims", "claim_id", claim_id)
    rows = connection.execute(
        "SELECT * FROM steps WHERE claim_id = ? ORDER BY step_id", (claim_id,)
    ).fetchall()
    return [Step(**dict(row)) for row in rows]


@app.post("/api/claims/{claim_id}/decision", operation_id="record_decision")
def record_decision(claim_id: str, decision: NewDecision, connection: Db) -> Claim:
    """Record the agent's decision on a claim that's in progress."""
    status = find(connection, "claims", "claim_id", claim_id)["status"]
    if status != "in_progress":
        raise refuse(
            f"{claim_id} is {STATUS_LABELS[status]}, "
            "and only a claim in progress can take a decision."
        )
    payout = db.cents(decision.payout)
    over_limit = decision.decision == "approve" and payout > db.payout_limit_cents()
    with connection:
        connection.execute(
            """INSERT INTO decisions
               (claim_id, decision, payout_cents, reason, policy_section, decided_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                claim_id,
                decision.decision,
                payout,
                decision.reason,
                decision.policy_section,
                db.now(),
            ),
        )
        connection.execute(
            "UPDATE claims SET status = ? WHERE claim_id = ?",
            ("waiting_for_sign_off" if over_limit else "decided", claim_id),
        )
    return load_claim(connection, claim_id)


def pay(connection: sqlite3.Connection, claim_id: str, amount_cents: int) -> Payment:
    """Record a payment, inside the caller's transaction."""
    paid_at = db.now()
    connection.execute(
        "INSERT INTO payments VALUES (?, ?, ?)", (claim_id, amount_cents, paid_at)
    )
    return Payment(amount=db.dollars(amount_cents), paid_at=paid_at)


@app.post("/api/claims/{claim_id}/payment", operation_id="pay_claim")
def pay_claim(claim_id: str, payment: NewPayment, connection: Db) -> Payment:
    """Pay an approved claim its approved payout."""
    claim = load_claim(connection, claim_id)
    if claim.decision is None or claim.decision.decision != "approve":
        raise refuse(f"{claim_id} has no approval to pay.")
    payout = db.cents(claim.decision.payout)
    if claim.status == "waiting_for_sign_off":
        raise refuse(
            f"The payout of {db.money(payout)} on {claim_id} is over the "
            f"{db.money(db.payout_limit_cents())} limit "
            "and waits for a handler's sign-off."
        )
    if claim.payment:
        raise refuse(f"{claim_id} has already been paid.")
    if db.cents(payment.amount) != payout:
        raise refuse(
            f"The approved payout on {claim_id} is {db.money(payout)}, "
            f"not {db.money(db.cents(payment.amount))}."
        )
    with connection:
        return pay(connection, claim_id, payout)


@app.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off")
def sign_off(claim_id: str, request: NewSignOff, connection: Db) -> Claim:
    """Sign off an approval over the limit and pay it."""
    claim = load_claim(connection, claim_id)
    handler = Handler(
        **record_of(connection, "handlers", "handler_id", request.handler_id)
    )
    if not handler.can_approve_over_limit:
        raise refuse(f"{handler.name} can't sign off payouts over the limit.")
    if claim.status != "waiting_for_sign_off" or claim.decision is None:
        raise refuse(
            f"{claim_id} is {STATUS_LABELS[claim.status]}, "
            "so there's nothing to sign off."
        )
    with connection:
        connection.execute(
            """UPDATE decisions SET signed_off_by = ?, signed_off_at = ?
               WHERE claim_id = ?""",
            (handler.handler_id, db.now(), claim_id),
        )
        pay(connection, claim_id, db.cents(claim.decision.payout))
        connection.execute(
            "UPDATE claims SET status = 'decided' WHERE claim_id = ?", (claim_id,)
        )
    return load_claim(connection, claim_id)


@app.get("/api/instructions", operation_id="get_instructions")
def get_instructions() -> Instructions:
    """Get the agent's instructions."""
    return Instructions(text=INSTRUCTIONS.read_text(encoding="utf-8"))


@app.get("/api/policy-wording", operation_id="get_policy_wording")
def get_policy_wording() -> PolicyWording:
    """Get the policy wording the agent decides claims by."""
    return PolicyWording(
        version=db.company()["policy_wording_version"],
        text=db.POLICY_WORDING.read_text(encoding="utf-8"),
    )
