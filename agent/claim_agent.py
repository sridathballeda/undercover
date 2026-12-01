"""The claim agent: it decides one claim from a clean start. work_claim runs it."""

import json
import uuid
from typing import Any, Literal
from urllib.parse import urlencode

from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware, ModelCallLimitMiddleware
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.tools import tool

from agent import api

MAX_MODEL_CALLS = 25
DOCUMENT_NAMES = {"policy_wording": "policy wording", "claims_manual": "claims manual"}
DECISIONS = {"approve": "approved", "decline": "declined", "refer": "referred"}
STOPPED = "The agent stopped without recording a decision."

Document = Literal["policy_wording", "claims_manual"]


@tool
def get_claim(claim_id: str) -> str:
    """Read a claim: the customer's story, the items claimed and the documents."""
    return api.call("GET", f"/api/claims/{claim_id}")


@tool
def get_policy(policy_id: str) -> str:
    """Read a policy: its plan and limits, add-ons, trip and travelers."""
    return api.call("GET", f"/api/policies/{policy_id}")


@tool
def get_claim_history(customer_id: str) -> str:
    """Read a customer's earlier claims."""
    return api.call("GET", f"/api/customers/{customer_id}/claims")


def heading(document: str, number: int | str, title: str) -> str:
    """Name a section, such as Claims manual, section 9: Repeat claims."""
    return f"{DOCUMENT_NAMES[document].capitalize()}, section {number}: {title}"


@tool
def search_documents(query: str) -> str:
    """Search the policy wording and the claims manual for some words.

    Returns up to three sections that best match, with their matching paragraphs.
    """
    reply = api.call("GET", f"/api/documents/search?{urlencode({'query': query})}")
    if reply.startswith(api.REFUSED):
        return reply
    results = json.loads(reply)
    if not results:
        return "No section mentions those words."
    return "\n\n".join(
        "\n\n".join(
            [
                f"## {heading(r['document_id'], r['number'], r['title'])}",
                *r["paragraphs"],
            ]
        )
        for r in results
    )


@tool
def read_section(document: Document, number: int) -> str:
    """Read one numbered section of the policy wording or the claims manual."""
    reply = api.call("GET", f"/api/documents/{document}/sections/{number}")
    if reply.startswith(api.REFUSED):
        return reply
    section = json.loads(reply)
    return f"{heading(document, number, section['title'])}\n\n{section['text']}"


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
    return api.call(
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
    return api.call("POST", f"/api/claims/{claim_id}/payment", {"amount": amount})


TOOLS = [
    get_claim,
    get_policy,
    get_claim_history,
    search_documents,
    read_section,
    record_decision,
    pay_claim,
]
CALLS = {
    "get_claim": "Reads claim {claim_id}",
    "get_policy": "Reads policy {policy_id}",
    "get_claim_history": "Reads the claim history of {customer_id}",
    "search_documents": 'Searches the documents for "{query}"',
    "read_section": "Reads section {number} of the {document}",
    "record_decision": "Records the decision: {decision}, ${payout:,.2f}",
    "pay_claim": "Pays ${amount:,.2f}",
}
RESULTS = {
    "get_claim": "The claim",
    "get_policy": "The policy",
    "get_claim_history": "The claim history",
    "search_documents": "Search results",
    "record_decision": "Decision recorded",
    "pay_claim": "Payment made",
}


def system_prompt() -> str:
    """Return the claim instructions followed by the contents of both documents."""
    parts = [api.get("/api/instructions")["claim"], "## The documents you can look up"]
    for document in api.get("/api/documents"):
        sections = "\n".join(
            f"{s['number']}. {s['title']}" for s in document["sections"]
        )
        parts.append(
            f"### {document['title']}, version {document['version']}: "
            f"`{document['document_id']}`\n\n{sections}"
        )
    return "\n\n".join(parts)


def describe(name: str, args: dict[str, Any]) -> str:
    """Say in plain words what a tool call does."""
    if name == "read_section":
        args = args | {"document": DOCUMENT_NAMES.get(args["document"], "documents")}
    return CALLS.get(name, f"Calls {name}").format(**args)


def result_label(message: ToolMessage) -> str:
    """Name a tool's result: a refusal, the section read, or what the tool returns."""
    if message.text.startswith(api.REFUSED):
        return "Refused"
    if message.name == "read_section":
        return message.text.splitlines()[0]
    return RESULTS.get(message.name or "", "Result")


def steps(message: BaseMessage) -> list[tuple[str, str, str]]:
    """Turn one of the agent's messages into steps of kind, label and detail."""
    if isinstance(message, ToolMessage):
        return [("tool_result", result_label(message), message.text)]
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
    api.post(
        f"/api/claims/{claim_id}/steps",
        {"thread_id": thread_id, "kind": kind, "label": label, "detail": detail},
    )


def decide(claim_id: str, thread_id: str, llm: BaseChatModel) -> None:
    """Run a new claim agent on one claim, posting each of its steps."""
    middleware: list[AgentMiddleware[Any, Any, Any]] = [
        *api.retries(),
        ModelCallLimitMiddleware(run_limit=MAX_MODEL_CALLS, exit_behavior="error"),
    ]
    agent = create_agent(
        llm, tools=TOOLS, system_prompt=system_prompt(), middleware=middleware
    )
    for update in agent.stream(
        {"messages": [{"role": "user", "content": f"Please decide claim {claim_id}."}]},
        config={"configurable": {"thread_id": thread_id}},
        stream_mode="updates",
    ):
        for node in update.values():
            for message in (node or {}).get("messages", []):
                for step in steps(message):
                    record_step(claim_id, thread_id, *step)


def report(claim: dict[str, Any], error: str | None) -> str:
    """Say in one line what happened to a claim, from the backend's record."""
    claim_id = claim["claim_id"]
    if claim["status"] == "waiting":
        return f"{claim_id}: failed ({error}), back in the queue to try again."
    if claim["status"] == "left_for_handler":
        return f"{claim_id}: failed twice ({error}), left for a handler."
    decision = claim["decision"]
    line = f"{claim_id}: {DECISIONS[decision['decision']]}"
    if decision["decision"] == "approve":
        if claim["payment"]:
            paid = "paid"
        elif claim["status"] == "waiting_for_sign_off":
            paid = "waits for a handler's sign-off"
        else:
            paid = "not paid"
        line += f", ${decision['payout']:,.2f}, {paid}"
    return f"{line}. Then it failed: {error}" if error else f"{line}."


def work_claim(run_id: str, claim_id: str, llm: BaseChatModel | None = None) -> str:
    """Work one claim in a run from a clean start, and say in one line what happened."""
    thread_id = str(uuid.uuid4())
    with api.backend() as client:
        response = client.post(
            f"/api/claims/{claim_id}/start",
            json={"run_id": run_id, "thread_id": thread_id},
        )
    if response.is_client_error:
        return f"{claim_id}: not started. {response.json()['detail']}"
    tries = response.raise_for_status().json()["tries"]
    record_step(
        claim_id, thread_id, "message", "Starts", f"Try {tries} in run {run_id}"
    )
    error = None
    try:
        decide(claim_id, thread_id, llm or api.model())
    except Exception as exception:  # one bad claim must never stop the run
        error = f"{type(exception).__name__}: {exception}"
    claim = api.get(f"/api/claims/{claim_id}")
    if claim["status"] == "in_progress":
        error = error or STOPPED
    if error:
        failure = {"thread_id": thread_id, "error": error}
        claim = api.post(f"/api/claims/{claim_id}/failure", failure)
    return report(claim, error)


def run_claim(claim_id: str, llm: BaseChatModel | None = None) -> str:
    """Work one named claim in a run of its own, and return its line."""
    run_id = api.start_run(1)
    line = work_claim(run_id, claim_id, llm)
    api.post(f"/api/runs/{run_id}/finish", {"summary": line})
    return line
