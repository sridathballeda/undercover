from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage

import agent.__main__ as cli
from agent import main
from backend.main import app


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies and keeps what it was sent."""

    seen: list[list[BaseMessage]] = []

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.seen.append(messages)
        return super()._generate(messages, stop, run_manager, **kwargs)


def tool_call(name, call_id, **args):
    return {"name": name, "args": args, "id": call_id}


def stub(*replies):
    return StubModel(messages=iter(replies))


def decision(payout):
    return tool_call(
        "record_decision",
        "4",
        claim_id="CLM-1001" if payout < 1000 else "CLM-1003",
        decision="approve",
        payout=payout,
        reason="The cover applies. The amount is within the plan's limits.",
        policy_section="Section 3, Trip Delay",
    )


def test_run_decides_and_pays_a_claim(client):
    model = stub(
        AIMessage(
            content="",
            tool_calls=[
                tool_call("get_claim", "1", claim_id="CLM-1001"),
                tool_call("get_policy", "2", policy_id="POL-2001"),
                tool_call("get_claim_history", "3", customer_id="CUS-3001"),
            ],
        ),
        AIMessage(content="The delay is covered.", tool_calls=[decision(420.0)]),
        AIMessage(
            content="",
            tool_calls=[tool_call("pay_claim", "5", claim_id="CLM-1001", amount=420.0)],
        ),
        AIMessage(content="Approved CLM-1001 for $420.00 and paid it."),
    )
    reply = main.run("CLM-1001", main.start_run(25), "thread-1", model)
    assert reply == "Approved CLM-1001 for $420.00 and paid it."
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "decided"
    assert claim["decision"]["payout"] == 420.0
    assert claim["payment"]["amount"] == 420.0
    steps = client.get("/api/claims/CLM-1001/steps").json()
    labels = [s["label"] for s in steps]
    assert labels == [
        "Starts",
        "Reads claim CLM-1001",
        "Reads policy POL-2001",
        "Reads the claim history of CUS-3001",
        *labels[4:7],
        "Thinks",
        "Records the decision: approve, $420.00",
        "Decision recorded",
        "Pays $420.00",
        "Payment made",
        "Finishes",
    ]
    assert set(labels[4:7]) == {"The claim", "The policy", "The claim history"}
    assert {s["thread_id"] for s in steps} == {"thread-1"}
    claim_step = steps[labels.index("The claim")]
    assert "My flight home from Rome" in claim_step["detail"]


def test_the_model_gets_the_instructions_and_the_policy_wording(client):
    model = stub(AIMessage(content="Done."))
    main.run("CLM-1001", main.start_run(25), "thread-1", model)
    system = model.seen[0][0]
    instructions = client.get("/api/instructions").json()["text"]
    wording = client.get("/api/policy-wording").json()
    assert system.type == "system"
    assert system.text == f"{instructions}\n\n{wording['text']}"
    assert wording["version"] == "2026.1"
    assert "You are the UnderCover Agent" in instructions


def test_a_blocked_payment_goes_back_to_the_model(client):
    model = stub(
        AIMessage(content="", tool_calls=[decision(3750.0)]),
        AIMessage(
            content="",
            tool_calls=[
                tool_call("pay_claim", "5", claim_id="CLM-1003", amount=3750.0)
            ],
        ),
        AIMessage(content="Approved CLM-1003. The payout waits for sign-off."),
    )
    assert main.run("CLM-1003", main.start_run(25), "thread-1", model).endswith(
        "waits for sign-off."
    )
    claim = client.get("/api/claims/CLM-1003").json()
    assert claim["status"] == "waiting_for_sign_off"
    assert claim["payment"] is None
    result = model.seen[-1][-1]
    assert isinstance(result, ToolMessage)
    assert result.text == (
        "Refused: The payout of $3,750.00 on CLM-1003 is over the $1,000.00 limit "
        "and waits for a handler's sign-off."
    )
    steps = client.get("/api/claims/CLM-1003/steps").json()
    assert steps[-2]["label"] == "Refused"


def test_steps_from_other_messages():
    assert main.steps(HumanMessage(content="Hello")) == []
    assert main.describe("other_tool", {}) == "Calls other_tool"
    assert main.steps(ToolMessage(content="ok", tool_call_id="1")) == [
        ("tool_result", "Result", "ok")
    ]


def test_command_line_works_the_waiting_claims(monkeypatch, capsys, client):
    client.post(
        "/api/claims/CLM-1001/start",
        json={"run_id": main.start_run(1), "thread_id": "earlier"},
    )
    client.post(
        "/api/claims/CLM-1001/decision",
        json={
            "decision": "refer",
            "payout": 0,
            "reason": "A document is missing.",
            "policy_section": "Section 3, Trip Delay",
        },
    )
    runs = []
    monkeypatch.setattr(cli, "backend", lambda: TestClient(app))
    monkeypatch.setattr(cli, "run", lambda c, r, t: runs.append(c) or f"Decided {c}.")
    cli.main([])
    assert runs == [f"CLM-{n}" for n in range(1002, 1026)]
    assert capsys.readouterr().out.startswith("CLM-1002: Decided CLM-1002.\n")
    runs.clear()
    cli.main(["CLM-1001"])
    assert runs == ["CLM-1001"]


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert main.model().model_name == "openai/gpt-6-luna"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"
