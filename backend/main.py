"""The UnderCover backend."""

import json
import sqlite3
import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Query

from backend import db, documents
from backend.models import (
    Claim,
    ClaimSummary,
    Decision,
    DocumentContents,
    Handler,
    Instructions,
    NewDecision,
    NewFailure,
    NewPayment,
    NewRun,
    NewSignOff,
    NewStep,
    NewSummary,
    NewTodos,
    Payment,
    PlanLimits,
    Policy,
    PolicyWording,
    PreviousClaim,
    Run,
    SearchResult,
    Section,
    SignOff,
    StartClaim,
    Step,
    Todo,
)

INSTRUCTIONS = Path(__file__).parent / "instructions.md"
MAX_TRIES = 2
STOPPED = "The run working on this claim stopped before it finished."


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
        run_id=row["run_id"],
        thread_id=row["thread_id"],
        tries=row["tries"],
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
    "left_for_handler": "left for a handler",
}


def refuse(message: str) -> HTTPException:
    """Return a 409 that explains why the backend won't do something."""
    return HTTPException(409, message)


def claims_in_run(connection: sqlite3.Connection, run_id: str) -> int:
    """Count the claims a run has started."""
    return connection.execute(
        "SELECT COUNT(*) FROM claims WHERE run_id = ?", (run_id,)
    ).fetchone()[0]


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str, start: StartClaim, connection: Db) -> Claim:
    """Start work on a waiting claim within its run's cap."""
    claim = find(connection, "claims", "claim_id", claim_id)
    run = find(connection, "runs", "run_id", start.run_id)
    if claim["status"] != "waiting":
        raise refuse(
            f"{claim_id} is {STATUS_LABELS[claim['status']]}, so it can't be started."
        )
    cap = run["max_claims"]
    if (
        claim["run_id"] != start.run_id
        and claims_in_run(connection, run["run_id"]) >= cap
    ):
        claims = "claim" if cap == 1 else "claims"
        raise refuse(
            f"This run has taken its {cap} {claims}, so {claim_id} stays waiting."
        )
    with connection:
        connection.execute(
            """UPDATE claims
               SET status = 'in_progress', run_id = ?, thread_id = ?, tries = tries + 1
               WHERE claim_id = ?""",
            (start.run_id, start.thread_id, claim_id),
        )
    return load_claim(connection, claim_id)


def add_step(connection: sqlite3.Connection, claim_id: str, step: NewStep) -> Step:
    """Record a step, inside the caller's transaction."""
    row = connection.execute(
        """INSERT INTO steps (claim_id, thread_id, kind, label, detail, created_at)
           VALUES (?, ?, ?, ?, ?, ?) RETURNING *""",
        (claim_id, step.thread_id, step.kind, step.label, step.detail, db.now()),
    ).fetchone()
    return Step(**dict(row))


@app.post("/api/claims/{claim_id}/steps", operation_id="record_step")
def record_step(claim_id: str, step: NewStep, connection: Db) -> Step:
    """Record a step the agent took on a claim."""
    find(connection, "claims", "claim_id", claim_id)
    with connection:
        return add_step(connection, claim_id, step)


def fail(
    connection: sqlite3.Connection, claim: sqlite3.Row, thread_id: str, error: str
) -> None:
    """Record a failure, inside the caller's transaction.

    A claim still in progress goes back in the queue, or to a handler on its last try.
    """
    label = "Fails"
    if claim["status"] == "in_progress":
        last_try = claim["tries"] >= MAX_TRIES
        label = (
            "Fails twice, left for a handler"
            if last_try
            else "Fails, back in the queue"
        )
        connection.execute(
            "UPDATE claims SET status = ? WHERE claim_id = ?",
            ("left_for_handler" if last_try else "waiting", claim["claim_id"]),
        )
    step = NewStep(thread_id=thread_id, kind="failure", label=label, detail=error)
    add_step(connection, claim["claim_id"], step)


@app.post("/api/claims/{claim_id}/failure", operation_id="fail_claim")
def fail_claim(claim_id: str, failure: NewFailure, connection: Db) -> Claim:
    """Record that the agent failed on a claim, and put it back or leave it."""
    claim = find(connection, "claims", "claim_id", claim_id)
    with connection:
        fail(connection, claim, failure.thread_id, failure.error)
    return load_claim(connection, claim_id)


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


def load_run(connection: sqlite3.Connection, run_id: str) -> Run:
    """Return a run, with its waiting claims still within its cap."""
    run = find(connection, "runs", "run_id", run_id)
    room = run["max_claims"] > claims_in_run(connection, run_id)
    waiting = connection.execute(
        "SELECT claim_id, run_id FROM claims WHERE status = 'waiting' ORDER BY claim_id"
    ).fetchall()
    return Run(
        run_id=run_id,
        max_claims=run["max_claims"],
        started_at=run["started_at"],
        finished_at=run["finished_at"],
        summary=run["summary"],
        todos=[Todo(**todo) for todo in json.loads(run["todos"])],
        waiting_within_cap=[
            claim["claim_id"] for claim in waiting if room or claim["run_id"] == run_id
        ],
    )


@app.post("/api/runs", operation_id="start_run")
def start_run(new_run: NewRun, connection: Db) -> Run:
    """Start a run, first putting back any claim an earlier run left in progress."""
    run_id = str(uuid.uuid4())
    with connection:
        stuck = connection.execute(
            "SELECT * FROM claims WHERE status = 'in_progress'"
        ).fetchall()
        for claim in stuck:
            fail(connection, claim, claim["thread_id"], STOPPED)
        connection.execute(
            "INSERT INTO runs VALUES (?, ?, ?, NULL, NULL, '[]')",
            (run_id, new_run.max_claims, db.now()),
        )
    return load_run(connection, run_id)


@app.get("/api/runs/latest", operation_id="get_latest_run")
def get_latest_run(connection: Db) -> Run | None:
    """Get the most recent run, or nothing before the first."""
    row = connection.execute(
        "SELECT run_id FROM runs ORDER BY rowid DESC LIMIT 1"
    ).fetchone()
    return load_run(connection, row["run_id"]) if row else None


@app.get("/api/runs/{run_id}", operation_id="get_run")
def get_run(run_id: str, connection: Db) -> Run:
    """Get a run, with its waiting claims still within its cap."""
    return load_run(connection, run_id)


@app.put("/api/runs/{run_id}/todos", operation_id="write_todos")
def write_todos(run_id: str, new_todos: NewTodos, connection: Db) -> Run:
    """Replace a run's to-do list with the whole new list."""
    find(connection, "runs", "run_id", run_id)
    todos = [todo.model_dump() for todo in new_todos.todos]
    with connection:
        connection.execute(
            "UPDATE runs SET todos = ? WHERE run_id = ?", (json.dumps(todos), run_id)
        )
    return load_run(connection, run_id)


@app.post("/api/runs/{run_id}/finish", operation_id="finish_run")
def finish_run(run_id: str, finish: NewSummary, connection: Db) -> Run:
    """Finish a run with its summary for the handlers."""
    if find(connection, "runs", "run_id", run_id)["finished_at"]:
        raise refuse("This run has already finished.")
    with connection:
        connection.execute(
            "UPDATE runs SET finished_at = ?, summary = ? WHERE run_id = ?",
            (db.now(), finish.summary, run_id),
        )
    return load_run(connection, run_id)


@app.get("/api/documents", operation_id="list_documents")
def list_documents() -> list[DocumentContents]:
    """List the policy wording and the claims manual with their contents."""
    return [documents.contents(document_id) for document_id in documents.DOCUMENTS]


@app.get("/api/documents/search", operation_id="search_documents")
def search_documents(query: Annotated[str, Query(min_length=1)]) -> list[SearchResult]:
    """Find the sections of the documents that best match some words."""
    return documents.search(query)


@app.get("/api/documents/{document_id}/sections/{number}", operation_id="read_section")
def read_section(document_id: str, number: str) -> Section:
    """Read one section of the policy wording or the claims manual."""
    return documents.section(document_id, number)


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
