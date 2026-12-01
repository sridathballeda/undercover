import pytest


def new_run(client, max_claims=2):
    return client.post("/api/runs", json={"max_claims": max_claims}).json()


def start(client, run, claim_id, thread_id="thread-1"):
    return client.post(
        f"/api/claims/{claim_id}/start",
        json={"run_id": run["run_id"], "thread_id": thread_id},
    )


def fail(client, claim_id, error="TimeoutError: the model took too long"):
    return client.post(
        f"/api/claims/{claim_id}/failure",
        json={"thread_id": "thread-1", "error": error},
    )


def get_run(client, run):
    return client.get(f"/api/runs/{run['run_id']}").json()


def failures(client, claim_id):
    steps = client.get(f"/api/claims/{claim_id}/steps").json()
    return [s for s in steps if s["kind"] == "failure"]


def test_start_run(client):
    run = new_run(client)
    assert run["run_id"]
    assert run["max_claims"] == 2
    assert run["started_at"]
    assert run["todos"] == []
    assert run["summary"] is None
    assert run["finished_at"] is None
    assert run["waiting_within_cap"][:2] == ["CLM-1001", "CLM-1002"]
    assert len(run["waiting_within_cap"]) == 25
    assert client.post("/api/runs", json={"max_claims": 0}).status_code == 422


def test_latest_run(client):
    assert client.get("/api/runs/latest").json() is None
    new_run(client)
    second = new_run(client)
    assert client.get("/api/runs/latest").json()["run_id"] == second["run_id"]
    assert client.get("/api/runs/unknown").status_code == 404


def test_start_claim_in_a_run(client):
    run = new_run(client)
    claim = start(client, run, "CLM-1001").json()
    assert (claim["status"], claim["run_id"], claim["tries"]) == (
        "in_progress",
        run["run_id"],
        1,
    )
    assert start(client, run, "CLM-1001").status_code == 409
    response = start(client, {"run_id": "unknown"}, "CLM-1002")
    assert response.status_code == 404
    assert response.json()["detail"] == "There is no run unknown."


def test_a_run_stops_at_its_cap(client):
    run = new_run(client)
    assert start(client, run, "CLM-1001").status_code == 200
    assert start(client, run, "CLM-1002").status_code == 200
    response = start(client, run, "CLM-1003")
    assert response.status_code == 409
    assert response.json()["detail"] == (
        "This run has taken its 2 claims, so CLM-1003 stays waiting."
    )
    assert client.get("/api/claims/CLM-1003").json()["status"] == "waiting"
    assert client.get("/api/claims/CLM-1003/steps").json() == []
    assert get_run(client, run)["waiting_within_cap"] == []
    response = start(client, new_run(client, 1), "CLM-1004")
    assert response.status_code == 200
    response = start(client, client.get("/api/runs/latest").json(), "CLM-1005")
    assert response.json()["detail"] == (
        "This run has taken its 1 claim, so CLM-1005 stays waiting."
    )


def test_a_claim_that_fails_goes_back_then_to_a_handler(client):
    run = new_run(client)
    start(client, run, "CLM-1001")
    start(client, run, "CLM-1002")
    claim = fail(client, "CLM-1001").json()
    assert claim["status"] == "waiting"
    [step] = failures(client, "CLM-1001")
    assert step["label"] == "Fails, back in the queue"
    assert step["detail"] == "TimeoutError: the model took too long"
    assert get_run(client, run)["waiting_within_cap"] == ["CLM-1001"]
    assert start(client, run, "CLM-1001").json()["tries"] == 2
    claim = fail(client, "CLM-1001", "The agent stopped without a decision.").json()
    assert claim["status"] == "left_for_handler"
    assert failures(client, "CLM-1001")[-1]["label"] == (
        "Fails twice, left for a handler"
    )
    assert get_run(client, run)["waiting_within_cap"] == []
    assert start(client, run, "CLM-1001").json()["detail"] == (
        "CLM-1001 is left for a handler, so it can't be started."
    )


def test_a_failure_after_the_decision_leaves_it_decided(client):
    run = new_run(client)
    start(client, run, "CLM-1001")
    client.post(
        "/api/claims/CLM-1001/decision",
        json={
            "decision": "approve",
            "payout": 420.0,
            "reason": "The delay is covered.",
            "policy_section": "Section 3, Trip Delay",
        },
    )
    client.post("/api/claims/CLM-1001/payment", json={"amount": 420.0})
    claim = fail(client, "CLM-1001").json()
    assert claim["status"] == "decided"
    assert claim["decision"]["payout"] == 420.0
    assert claim["payment"]["amount"] == 420.0
    assert failures(client, "CLM-1001")[0]["label"] == "Fails"
    assert start(client, run, "CLM-1001").status_code == 409
    assert fail(client, "CLM-9999").status_code == 404


def test_a_new_run_puts_back_claims_left_in_progress(client):
    run = new_run(client)
    start(client, run, "CLM-1001")
    start(client, run, "CLM-1002")
    fail(client, "CLM-1002")
    start(client, run, "CLM-1002")
    new_run(client)
    assert client.get("/api/claims/CLM-1001").json()["status"] == "waiting"
    assert client.get("/api/claims/CLM-1002").json()["status"] == "left_for_handler"
    for claim_id in ["CLM-1001", "CLM-1002"]:
        assert failures(client, claim_id)[-1]["detail"] == (
            "The run working on this claim stopped before it finished."
        )


def test_write_todos(client):
    run = new_run(client)
    todos = [
        {"content": "CLM-1001, trip delay in Rome", "status": "done"},
        {"content": "CLM-1002, lost suitcase", "status": "in_progress"},
        {"content": "CLM-1003, fall in Lisbon", "status": "left_for_handler"},
        {"content": "Check the queue and write the summary", "status": "to_do"},
    ]
    response = client.put(f"/api/runs/{run['run_id']}/todos", json={"todos": todos})
    assert response.json()["todos"] == todos
    assert get_run(client, run)["todos"] == todos
    assert client.get("/api/runs/latest").json()["todos"] == todos


@pytest.mark.parametrize(
    "todo",
    [{"content": "CLM-1001", "status": "pending"}, {"content": "", "status": "done"}],
)
def test_invalid_todos(client, todo):
    run = new_run(client)
    response = client.put(f"/api/runs/{run['run_id']}/todos", json={"todos": [todo]})
    assert response.status_code == 422


def test_finish_run(client):
    run = new_run(client)
    path = f"/api/runs/{run['run_id']}/finish"
    finished = client.post(path, json={"summary": "Two claims decided."}).json()
    assert finished["summary"] == "Two claims decided."
    assert finished["finished_at"]
    response = client.post(path, json={"summary": "Again."})
    assert response.status_code == 409
    assert response.json()["detail"] == "This run has already finished."
    assert client.post(path, json={"summary": ""}).status_code == 422
