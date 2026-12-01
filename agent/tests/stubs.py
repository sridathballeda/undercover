"""A stub model that plays an agent from a script, so tests never call a model."""

import itertools

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult

TIMEOUT = TimeoutError("The model took too long to reply.")
FAILS = [TIMEOUT] * 3
IDS = itertools.count()


class StubModel(GenericFakeChatModel):
    """Gives scripted replies, raises scripted errors, and keeps what it was sent."""

    seen: list[list[BaseMessage]] = []

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.seen.append(messages)
        reply = next(self.messages)
        if isinstance(reply, Exception):
            raise reply
        assert isinstance(reply, AIMessage)
        return ChatResult(generations=[ChatGeneration(message=reply)])


def stub(*replies):
    return StubModel(messages=iter(replies))


def call(name, **args):
    return {"name": name, "args": args, "id": f"call-{next(IDS)}"}


def calls(*tool_calls, text=""):
    return AIMessage(content=text, tool_calls=list(tool_calls))


def decision(claim_id, decision="approve", payout=420.0):
    return call(
        "record_decision",
        claim_id=claim_id,
        decision=decision,
        payout=payout,
        reason="The cover applies. The amount is within the plan's limits.",
        policy_section="Policy wording, section 3, Trip Delay",
    )


def decides(claim_id, decision_kind="decline"):
    """The replies of a claim agent that decides a claim without paying."""
    return [
        calls(decision(claim_id, decision_kind, 0.0)),
        AIMessage(content=f"Decided {claim_id}."),
    ]
