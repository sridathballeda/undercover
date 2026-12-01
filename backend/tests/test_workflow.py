import json

import pytest

from backend import db


def start(client, claim_id, thread_id="thread-1"):
    """Start a claim in the latest run, starting a run of 25 if there is none."""
    run = client.get("/api/runs/latest").json() or (
        client.post("/api/runs", json={"max_claims": 25}).json()
    )
    return client.post(
        f"/api/claims/{claim_id}/start",
        json={"run_id": run["run_id"], "thread_id": thread_id},
    )


def decide(client, claim_id, decision="approve", payout=420.0):
    return client.post(
        f"/api/claims/{claim_id}/decision",
        json={
            "decision": decision,
            "payout": payout,
            "reason": "The delay is covered by the policy wording.",
            "policy_section": "Section 3, Trip Delay",
        },
    )


def pay(client, claim_id, amount):
    return client.post(f"/api/claims/{claim_id}/payment", json={"amount": amount})


def sign_off(client, claim_id, handler_id="HND-01"):
    return client.post(
        f"/api/claims/{claim_id}/sign-off", json={"handler_id": handler_id}
    )


def test_start_claim(client):
    claim = start(client, "CLM-1001").json()
    assert claim["status"] == "in_progress"
    assert claim["thread_id"] == "thread-1"
    assert claim["tries"] == 1
    response = start(client, "CLM-1001", "thread-2")
    assert response.status_code == 409
    assert response.json()["detail"] == (
        "CLM-1001 is in progress, so it can't be started."
    )
    decide(client, "CLM-1001")
    response = start(client, "CLM-1001")
    assert response.status_code == 409
    assert response.json()["detail"] == "CLM-1001 is decided, so it can't be started."


def test_steps(client):
    for label in ["Reads claim CLM-1001", "Reads policy POL-2001"]:
        client.post(
            "/api/claims/CLM-1001/steps",
            json={
                "thread_id": "thread-1",
                "kind": "tool_call",
                "label": label,
                "detail": "{}",
            },
        )
    steps = client.get("/api/claims/CLM-1001/steps").json()
    assert [s["label"] for s in steps] == [
        "Reads claim CLM-1001",
        "Reads policy POL-2001",
    ]
    assert steps[0]["thread_id"] == "thread-1"
    assert steps[0]["kind"] == "tool_call"
    assert steps[0]["detail"] == "{}"
    assert steps[0]["created_at"]
    assert client.get("/api/claims/CLM-9999/steps").status_code == 404


def test_record_decision(client):
    response = decide(client, "CLM-1001")
    assert response.status_code == 409
    assert "only a claim in progress can take a decision" in response.json()["detail"]
    start(client, "CLM-1001")
    claim = decide(client, "CLM-1001").json()
    assert claim["status"] == "decided"
    assert claim["decision"]["decision"] == "approve"
    assert claim["decision"]["payout"] == 420.0
    assert claim["decision"]["policy_section"] == "Section 3, Trip Delay"
    assert decide(client, "CLM-1001").status_code == 409
    summary = client.get("/api/claims").json()[0]
    assert (summary["decision"], summary["payout"]) == ("approve", 420.0)


@pytest.mark.parametrize(
    ("decision", "payout"),
    [("decline", 100.0), ("refer", 5.0), ("approve", 0.0), ("pay", 0.0)],
)
def test_invalid_decisions(client, decision, payout):
    start(client, "CLM-1001")
    assert decide(client, "CLM-1001", decision, payout).status_code == 422


@pytest.mark.parametrize("decision", ["decline", "refer"])
def test_decline_and_refer_are_decided(client, decision):
    start(client, "CLM-1001")
    assert decide(client, "CLM-1001", decision, 0).json()["status"] == "decided"


def test_pay_claim(client):
    start(client, "CLM-1001")
    decide(client, "CLM-1001")
    response = pay(client, "CLM-1001", 400.0)
    assert response.status_code == 409
    assert (
        response.json()["detail"]
        == "The approved payout on CLM-1001 is $420.00, not $400.00."
    )
    assert pay(client, "CLM-1001", 420.0).json()["amount"] == 420.0
    assert client.get("/api/claims/CLM-1001").json()["payment"]["amount"] == 420.0
    response = pay(client, "CLM-1001", 420.0)
    assert response.status_code == 409
    assert response.json()["detail"] == "CLM-1001 has already been paid."


def test_cannot_pay_a_declined_or_undecided_claim(client):
    assert pay(client, "CLM-1002", 100.0).status_code == 409
    start(client, "CLM-1002")
    decide(client, "CLM-1002", "decline", 0)
    response = pay(client, "CLM-1002", 100.0)
    assert response.status_code == 409
    assert response.json()["detail"] == "CLM-1002 has no approval to pay."


def test_payout_over_the_limit_waits_for_sign_off(client):
    start(client, "CLM-1003")
    assert decide(client, "CLM-1003", payout=3750.0).json()["status"] == (
        "waiting_for_sign_off"
    )
    response = pay(client, "CLM-1003", 3750.0)
    assert response.status_code == 409
    assert response.json()["detail"] == (
        "The payout of $3,750.00 on CLM-1003 is over the $1,000.00 limit "
        "and waits for a handler's sign-off."
    )
    assert client.get("/api/claims/CLM-1003").json()["payment"] is None


def test_payout_at_the_limit_needs_no_sign_off(client):
    start(client, "CLM-1002")
    assert decide(client, "CLM-1002", payout=1000.0).json()["status"] == "decided"
    assert pay(client, "CLM-1002", 1000.0).status_code == 200


def test_sign_off(client):
    start(client, "CLM-1003")
    decide(client, "CLM-1003", payout=3750.0)
    claim = sign_off(client, "CLM-1003").json()
    assert claim["status"] == "decided"
    assert claim["sign_off"]["handler_name"] == "Dana Whitfield"
    assert claim["sign_off"]["signed_off_at"]
    assert claim["payment"]["amount"] == 3750.0
    response = sign_off(client, "CLM-1003")
    assert response.status_code == 409
    assert response.json()["detail"] == (
        "CLM-1003 is decided, so there's nothing to sign off."
    )


def test_sign_off_needs_a_handler_who_can_approve_over_the_limit(client):
    start(client, "CLM-1003")
    decide(client, "CLM-1003", payout=3750.0)
    assert sign_off(client, "CLM-1003", "HND-99").status_code == 404
    connection = db.connect()
    with connection:
        record = json.loads(
            connection.execute(
                "SELECT record FROM handlers WHERE handler_id = 'HND-03'"
            ).fetchone()["record"]
        )
        record["can_approve_over_limit"] = False
        connection.execute(
            "UPDATE handlers SET record = ? WHERE handler_id = 'HND-03'",
            (json.dumps(record),),
        )
    connection.close()
    response = sign_off(client, "CLM-1003", "HND-03")
    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Priya Raman can't sign off payouts over the limit."
    )


def test_the_limit_comes_from_the_company_settings(client, tmp_path, monkeypatch):
    settings = db.company() | {"payout_approval_limit": 200.0}
    company = tmp_path / "company.json"
    company.write_text(json.dumps(settings))
    monkeypatch.setattr(db, "COMPANY", company)
    start(client, "CLM-1001")
    assert decide(client, "CLM-1001", payout=420.0).json()["status"] == (
        "waiting_for_sign_off"
    )


def test_money_is_exact(client):
    start(client, "CLM-1001")
    assert decide(client, "CLM-1001", payout=1234.56).json()["decision"]["payout"] == (
        1234.56
    )
