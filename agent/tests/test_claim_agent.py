import itertools

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

import agent.__main__ as cli
from agent import api, claim_agent
from agent.tests.stubs import FAILS, TIMEOUT, call, calls, decides, decision, stub


def steps(client, claim_id):
    return client.get(f"/api/claims/{claim_id}/steps").json()


def failures(client, claim_id):
    return [s for s in steps(client, claim_id) if s["kind"] == "failure"]


def reads_and_pays():
    """A claim agent that reads CLM-1001, looks up the wording, approves and pays."""
    return [
        calls(
            call("get_claim", claim_id="CLM-1001"),
            call("get_policy", policy_id="POL-2001"),
            call("get_claim_history", customer_id="CUS-3001"),
        ),
        calls(
            call("search_documents", query="trip delay meals"),
            call("read_section", document="policy_wording", number=3),
        ),
        calls(decision("CLM-1001"), text="The delay is covered."),
        calls(call("pay_claim", claim_id="CLM-1001", amount=420.0)),
        AIMessage(content="Approved CLM-1001 for $420.00 and paid it."),
    ]


def test_run_claim_reads_the_sections_it_needs_decides_and_pays(client):
    line = claim_agent.run_claim("CLM-1001", stub(*reads_and_pays()))
    assert line == "CLM-1001: approved, $420.00, paid."
    claim = client.get("/api/claims/CLM-1001").json()
    assert (claim["status"], claim["tries"]) == ("decided", 1)
    assert claim["payment"]["amount"] == 420.0
    found = steps(client, "CLM-1001")
    labels = [s["label"] for s in found]
    assert labels[0] == "Starts"
    assert found[0]["detail"].startswith("Try 1 in run ")
    assert labels[1:4] == [
        "Reads claim CLM-1001",
        "Reads policy POL-2001",
        "Reads the claim history of CUS-3001",
    ]
    assert 'Searches the documents for "trip delay meals"' in labels
    assert "Reads section 3 of the policy wording" in labels
    section = found[labels.index("Policy wording, section 3: Trip Delay")]
    assert "We pay when your carrier delays you" in section["detail"]
    search = found[labels.index("Search results")]
    assert "## Claims manual, section 10: Meals without receipts" in search["detail"]
    assert labels[-1] == "Finishes"
    assert {s["thread_id"] for s in found} == {claim["thread_id"]}
    run = client.get("/api/runs/latest").json()
    assert (run["max_claims"], run["summary"]) == (1, line)


def test_the_prompt_holds_the_instructions_and_the_contents_not_the_text(client):
    model = stub(AIMessage(content="Done."))
    claim_agent.run_claim("CLM-1001", model)
    system = model.seen[0][0].text
    instructions = client.get("/api/instructions").json()["claim"]
    assert system.startswith(instructions)
    assert "### UnderCover Claims Handling Manual, version 2026.2: `claims_manual`" in (
        system
    )
    assert "\n9. Repeat claims\n" in system
    assert "\n12. Definitions\n" in system
    assert "reasonable extra costs" not in system


def test_a_failed_model_call_is_retried(client):
    line = claim_agent.run_claim("CLM-1002", stub(TIMEOUT, *decides("CLM-1002")))
    assert line == "CLM-1002: declined."
    assert failures(client, "CLM-1002") == []


def test_a_claim_that_keeps_failing_goes_back_then_to_a_handler(client):
    run_id = api.start_run(5)
    line = claim_agent.work_claim(run_id, "CLM-1002", stub(*FAILS))
    assert line == (
        "CLM-1002: failed (TimeoutError: The model took too long to reply.), "
        "back in the queue to try again."
    )
    claim = client.get("/api/claims/CLM-1002").json()
    assert (claim["status"], claim["tries"]) == ("waiting", 1)
    [failure] = failures(client, "CLM-1002")
    assert failure["detail"] == "TimeoutError: The model took too long to reply."
    line = claim_agent.work_claim(run_id, "CLM-1002", stub(*FAILS))
    assert line.endswith("left for a handler.")
    assert client.get("/api/claims/CLM-1002").json()["status"] == "left_for_handler"


def test_stopping_without_a_decision_is_a_failure(client):
    line = claim_agent.run_claim("CLM-1002", stub(AIMessage(content="Not sure.")))
    assert line == (
        "CLM-1002: failed (The agent stopped without recording a decision.), "
        "back in the queue to try again."
    )


def test_an_agent_going_round_in_circles_is_stopped(client):
    readings = (
        calls(call("get_claim", claim_id="CLM-1002")) for _ in itertools.count()
    )
    model = stub()
    model.messages = readings
    line = claim_agent.run_claim("CLM-1002", model)
    assert line.startswith("CLM-1002: failed (ModelCallLimitExceededError")
    assert len(model.seen) == claim_agent.MAX_MODEL_CALLS
    assert client.get("/api/claims/CLM-1002").json()["status"] == "waiting"


def test_a_failure_after_the_decision_leaves_the_decision(client):
    run_id = api.start_run(5)
    model = stub(calls(decision("CLM-1001")), *FAILS)
    line = claim_agent.work_claim(run_id, "CLM-1001", model)
    assert line == (
        "CLM-1001: approved, $420.00, not paid. "
        "Then it failed: TimeoutError: The model took too long to reply."
    )
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "decided"
    assert claim["decision"]["payout"] == 420.0
    assert failures(client, "CLM-1001")[0]["label"] == "Fails"
    line = claim_agent.work_claim(run_id, "CLM-1001", stub())
    assert line == (
        "CLM-1001: not started. CLM-1001 is decided, so it can't be started."
    )


def test_a_blocked_payment_goes_back_to_the_model(client):
    model = stub(
        calls(decision("CLM-1003", payout=3750.0)),
        calls(call("pay_claim", claim_id="CLM-1003", amount=3750.0)),
        AIMessage(content="Approved CLM-1003. The payout waits for sign-off."),
    )
    line = claim_agent.run_claim("CLM-1003", model)
    assert line == "CLM-1003: approved, $3,750.00, waits for a handler's sign-off."
    assert client.get("/api/claims/CLM-1003").json()["payment"] is None
    result = model.seen[-1][-1]
    assert isinstance(result, ToolMessage)
    assert result.text == (
        "Refused: The payout of $3,750.00 on CLM-1003 is over the $1,000.00 limit "
        "and waits for a handler's sign-off."
    )
    assert steps(client, "CLM-1003")[-2]["label"] == "Refused"


def test_referrals_and_missing_sections(client):
    model = stub(
        calls(
            call("read_section", document="claims_manual", number=99),
            call("search_documents", query="submarine"),
        ),
        *decides("CLM-1004", "refer"),
    )
    assert claim_agent.run_claim("CLM-1004", model) == "CLM-1004: referred."
    results = [m.text for m in model.seen[1] if isinstance(m, ToolMessage)]
    assert results == [
        "Refused: There is no section 99 in the claims manual.",
        "No section mentions those words.",
    ]


def test_steps_from_other_messages():
    assert claim_agent.steps(HumanMessage(content="Hello")) == []
    assert claim_agent.describe("other_tool", {}) == "Calls other_tool"
    assert claim_agent.steps(ToolMessage(content="ok", tool_call_id="1")) == [
        ("tool_result", "Result", "ok")
    ]


def test_a_search_the_backend_refuses(monkeypatch):
    monkeypatch.setattr(api, "call", lambda *_: "Refused: No.")
    assert claim_agent.search_documents.invoke({"query": "x"}) == "Refused: No."


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    model = api.model()
    assert model.model_name == "deepseek/deepseek-v4.1-flash"
    assert model.reasoning_effort == "low"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert api.model().model_name == "openrouter/free"


def test_command_line_works_one_named_claim(monkeypatch, capsys):
    monkeypatch.setattr(cli, "run_claim", lambda claim_id: f"{claim_id}: declined.")
    cli.main(["CLM-1001"])
    assert capsys.readouterr().out == "CLM-1001: declined.\n"
