from fastapi.testclient import TestClient

from backend import db, seed
from backend.main import app

CONTACT_DETAILS = {"email", "phone", "address", "date_of_birth"}


def test_seed_counts(capsys):
    seed.main()
    assert capsys.readouterr().out.endswith(
        "25 claims, 50 policies, 49 customers, 3 plans, 3 handlers\n"
    )


def test_startup_seeds_a_missing_database_and_keeps_an_existing_one(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "new.db"))
    with TestClient(app) as client:
        assert len(client.get("/api/claims").json()) == 25
        connection = db.connect()
        with connection:
            connection.execute("UPDATE claims SET status = 'decided'")
        connection.close()
    with TestClient(app) as client:
        assert {c["status"] for c in client.get("/api/claims").json()} == {"decided"}


def test_list_claims(client):
    claims = client.get("/api/claims").json()
    assert [c["claim_id"] for c in claims] == [f"CLM-{n}" for n in range(1001, 1026)]
    assert {c["status"] for c in claims} == {"waiting"}
    assert claims[0] == {
        "claim_id": "CLM-1001",
        "customer_name": "Maya Patel",
        "claim_type": "trip_delay",
        "summary": "Flight home canceled by the airline, rebooked the next morning",
        "amount_claimed": 420.0,
        "submitted_on": "2026-06-24",
        "status": "waiting",
        "decision": None,
        "payout": None,
    }


def test_get_claim(client):
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["story"].startswith("My flight home from Rome")
    assert len(claim["items"]) == 3
    assert len(claim["documents"]) == 4
    assert claim["status"] == "waiting"
    assert claim["decision"] is None
    assert claim["payment"] is None
    assert claim["customer_name"] == "Maya Patel"


def test_get_policy(client):
    policy = client.get("/api/policies/POL-2001").json()
    assert policy["plan"] == "premium"
    assert policy["plan_limits"]["name"] == "UnderCover Premium"
    assert policy["plan_limits"]["trip_delay_waiting_hours"] == 6
    assert policy["plan_limits"]["trip_delay_max"] == 800


def test_get_claim_history_leaves_out_contact_details(client):
    response = client.get("/api/customers/CUS-3002/claims")
    history = response.json()
    assert [c["claim_id"] for c in history] == ["CLM-0238", "CLM-0907"]
    assert not any(detail in response.text for detail in CONTACT_DETAILS)


def test_list_handlers(client):
    names = [h["name"] for h in client.get("/api/handlers").json()]
    assert names == ["Dana Whitfield", "Marcus Oyelaran", "Priya Raman"]


def test_unknown_ids(client):
    assert client.get("/api/claims/CLM-9999").json() == {
        "detail": "There is no claim CLM-9999."
    }
    assert client.get("/api/policies/POL-9999").status_code == 404
    assert client.get("/api/customers/CUS-9999/claims").status_code == 404
