"""The UnderCover Agent."""

import json
import os
from typing import Any, Literal

import httpx
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

load_dotenv(override=True)

BACKEND_URL = "http://127.0.0.1:8000"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openai/gpt-6-luna"
REFUSED = "Refused: "


def backend() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=30)


def call(method: str, path: str, body: dict[str, Any] | None = None) -> str:
    """Call the backend and return its reply, or why it refused, as text."""
    with backend() as client:
        response = client.request(method, path, json=body)
    if response.is_client_error:
        return f"{REFUSED}{response.json()['detail']}"
    response.raise_for_status()
    return response.text


@tool
def get_claim(claim_id: str) -> str:
    """Read a claim: the customer's story, the items claimed and the documents."""
    return call("GET", f"/api/claims/{claim_id}")


@tool
def get_policy(policy_id: str) -> str:
    """Read a policy: its plan and limits, add-ons, trip and travelers."""
    return call("GET", f"/api/policies/{policy_id}")


@tool
def get_claim_history(customer_id: str) -> str:
    """Read a customer's earlier claims."""
    return call("GET", f"/api/customers/{customer_id}/claims")


@tool
def record_decision(
    claim_id: str,
    decision: Literal["approve", "decline", "refer"],
    payout: float,
    reason: str,
    policy_section: str,
) -> str:
    """Record the decision on a claim: approve, decline or refer.

    The payout is in US dollars, and $0 unless approving. The reason is two or
    three sentences, and the policy section is the one the decision rests on.
    """
    return call(
        "POST",
        f"/api/claims/{claim_id}/decision",
        {
            "decision": decision,
            "payout": payout,
            "reason": reason,
            "policy_section": policy_section,
        },
    )


@tool
def pay_claim(claim_id: str, amount: float) -> str:
    """Pay an approved claim its approved payout, in US dollars."""
    return call("POST", f"/api/claims/{claim_id}/payment", {"amount": amount})


TOOLS = [get_claim, get_policy, get_claim_history, record_decision, pay_claim]
RESULTS = {
    "get_claim": "The claim",
    "get_policy": "The policy",
    "get_claim_history": "The claim history",
    "record_decision": "Decision recorded",
    "pay_claim": "Payment made",
}


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or GPT-6 Luna by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
    )


def system_prompt() -> str:
    """Return the agent's instructions followed by the policy wording."""
    with backend() as client:
        instructions = client.get("/api/instructions").raise_for_status().json()
        wording = client.get("/api/policy-wording").raise_for_status().json()
    return f"{instructions['text']}\n\n{wording['text']}"


def describe(name: str, args: dict[str, Any]) -> str:
    """Say in plain words what a tool call does."""
    match name:
        case "get_claim":
            return f"Reads claim {args['claim_id']}"
        case "get_policy":
            return f"Reads policy {args['policy_id']}"
        case "get_claim_history":
            return f"Reads the claim history of {args['customer_id']}"
        case "record_decision":
            return f"Records the decision: {args['decision']}, ${args['payout']:,.2f}"
        case "pay_claim":
            return f"Pays ${args['amount']:,.2f}"
        case _:
            return f"Calls {name}"


def steps(message: BaseMessage) -> list[tuple[str, str, str]]:
    """Turn one of the agent's messages into steps of kind, label and detail."""
    if isinstance(message, ToolMessage):
        refused = message.text.startswith(REFUSED)
        label = "Refused" if refused else RESULTS.get(message.name or "", "Result")
        return [("tool_result", label, message.text)]
    found = []
    if isinstance(message, AIMessage):
        if message.text:
            label = "Thinks" if message.tool_calls else "Finishes"
            found.append(("message", label, message.text))
        found += [
            ("tool_call", describe(c["name"], c["args"]), json.dumps(c["args"]))
            for c in message.tool_calls
        ]
    return found


def record_step(
    claim_id: str, thread_id: str, kind: str, label: str, detail: str
) -> None:
    """Post one step to the backend so the dashboard can show it."""
    with backend() as client:
        client.post(
            f"/api/claims/{claim_id}/steps",
            json={
                "thread_id": thread_id,
                "kind": kind,
                "label": label,
                "detail": detail,
            },
        ).raise_for_status()


def start_run(max_claims: int) -> str:
    """Start a run that may take up to max_claims claims, and return its id."""
    with backend() as client:
        response = client.post("/api/runs", json={"max_claims": max_claims})
    return response.raise_for_status().json()["run_id"]


def run(
    claim_id: str, run_id: str, thread_id: str, llm: BaseChatModel | None = None
) -> str:
    """Run the agent on one claim, recording each step, and return its final reply."""
    prompt = system_prompt()
    with backend() as client:
        client.post(
            f"/api/claims/{claim_id}/start",
            json={"run_id": run_id, "thread_id": thread_id},
        ).raise_for_status()
    record_step(claim_id, thread_id, "message", "Starts", f"Thread {thread_id}")
    agent = create_agent(llm or model(), tools=TOOLS, system_prompt=prompt)
    reply = ""
    for update in agent.stream(
        {"messages": [{"role": "user", "content": f"Please decide claim {claim_id}."}]},
        config={"configurable": {"thread_id": thread_id}},
        stream_mode="updates",
    ):
        for state in update.values():
            for message in state["messages"]:
                for step in steps(message):
                    record_step(claim_id, thread_id, *step)
                if isinstance(message, AIMessage) and not message.tool_calls:
                    reply = message.text
    return reply
