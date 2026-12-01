"""The queue agent: it works the queue from a to-do list, a claim agent per claim."""

import json
from collections.abc import Callable
from typing import Any, Literal

from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    AgentState,
    Runtime,
    hook_config,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import BaseTool, tool
from pydantic import BaseModel

from agent import api, claim_agent

MAX_REMINDERS = 3
QUEUE_FIELDS = ["claim_id", "claim_type", "summary", "amount_claimed", "submitted_on"]
NO_SUMMARY = "The run finished without a summary."


class Todo(BaseModel):
    content: str
    status: Literal["to_do", "in_progress", "done", "left_for_handler"]


def queue_tools(run_id: str, claim_llm: BaseChatModel | None) -> list[BaseTool]:
    """Return the queue agent's tools for one run."""

    @tool
    def list_waiting_claims() -> str:
        """List the waiting claims with their type, summary, amount and date."""
        claims = api.get("/api/claims")
        return json.dumps(
            [
                {field: claim[field] for field in QUEUE_FIELDS}
                for claim in claims
                if claim["status"] == "waiting"
            ]
        )

    @tool
    def write_todos(todos: list[Todo]) -> str:
        """Write your whole to-do list for this run, replacing the last one.

        Each item's status is to_do, in_progress, done or left_for_handler.
        """
        body = {"todos": [todo.model_dump() for todo in todos]}
        reply = api.call("PUT", f"/api/runs/{run_id}/todos", body)
        return reply if reply.startswith(api.REFUSED) else "Saved the to-do list."

    @tool
    def work_claim(claim_id: str) -> str:
        """Hand a claim to a new claim agent, which works it from a clean start.

        Returns one line saying what happened to the claim.
        """
        return claim_agent.work_claim(run_id, claim_id, claim_llm)

    return [list_waiting_claims, write_todos, work_claim]


def reminder(missed: list[str]) -> str:
    """Tell the queue agent which waiting claims it missed."""
    return (
        "Before you finish: these waiting claims are still within this run's cap: "
        f"{', '.join(missed)}. Work them as far as the run allows, keep your to-do "
        "list up to date, then finish with your summary."
    )


class FinishCheck(AgentMiddleware):
    """Send the queue agent back to work if it tries to finish with claims it missed."""

    def __init__(self, run_id: str) -> None:
        super().__init__()
        self.run_id = run_id
        self.reminders = 0

    @hook_config(can_jump_to=["model"])
    def after_model(self, state: AgentState, runtime: Runtime) -> dict[str, Any] | None:
        """Check the run when the model replies without calling a tool."""
        last = state["messages"][-1]
        if not isinstance(last, AIMessage) or last.tool_calls:
            return None
        if self.reminders == MAX_REMINDERS:
            return None
        missed = api.get(f"/api/runs/{self.run_id}")["waiting_within_cap"]
        if not missed:
            return None
        self.reminders += 1
        return {"messages": [HumanMessage(reminder(missed))], "jump_to": "model"}


def run_queue(
    max_claims: int,
    llm: BaseChatModel | None = None,
    claim_llm: BaseChatModel | None = None,
    on_line: Callable[[str], None] | None = None,
) -> str:
    """Work the queue in a run capped at max_claims claims, and return the summary.

    on_line is called with each claim's line as the run goes.
    """
    run_id = api.start_run(max_claims)
    middleware: list[AgentMiddleware[Any, Any, Any]] = [
        *api.retries(),
        FinishCheck(run_id),
    ]
    agent = create_agent(
        llm or api.model(),
        tools=queue_tools(run_id, claim_llm),
        system_prompt=api.get("/api/instructions")["queue"],
        middleware=middleware,
    )
    claims = "claim" if max_claims == 1 else "claims"
    request = f"Please work the queue. This run can take up to {max_claims} {claims}."
    summary = ""
    for update in agent.stream(
        {"messages": [{"role": "user", "content": request}]},
        config={"configurable": {"thread_id": run_id}},
        stream_mode="updates",
    ):
        for node in update.values():
            for message in (node or {}).get("messages", []):
                if isinstance(message, ToolMessage) and message.name == "work_claim":
                    if on_line:
                        on_line(message.text)
                elif isinstance(message, AIMessage) and not message.tool_calls:
                    summary = message.text
    api.post(f"/api/runs/{run_id}/finish", {"summary": summary or NO_SUMMARY})
    return summary or NO_SUMMARY
