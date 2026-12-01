"""What both agents share: the backend's API, the model and the retries."""

import os
from typing import Any

import httpx
from dotenv import load_dotenv
from langchain.agents.middleware import (
    AgentMiddleware,
    ModelRetryMiddleware,
    ToolRetryMiddleware,
)
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

load_dotenv(override=True)

BACKEND_URL = "http://127.0.0.1:8000"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash"
MODEL_TIMEOUT = 120
RETRIES = 2
RETRY_DELAY = 1.0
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


def get(path: str) -> Any:
    """Read from the backend."""
    with backend() as client:
        return client.get(path).raise_for_status().json()


def post(path: str, body: dict[str, Any]) -> Any:
    """Write to the backend."""
    with backend() as client:
        return client.post(path, json=body).raise_for_status().json()


def start_run(max_claims: int) -> str:
    """Start a run that can take up to max_claims claims, and return its id."""
    return post("/api/runs", {"max_claims": max_claims})["run_id"]


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or DeepSeek V4.1 Flash by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
        timeout=MODEL_TIMEOUT,
    )


def retries() -> list[AgentMiddleware]:
    """Retry a failed model call or tool call twice with backoff, then raise."""
    return [
        ModelRetryMiddleware(
            max_retries=RETRIES, on_failure="error", initial_delay=RETRY_DELAY
        ),
        ToolRetryMiddleware(
            max_retries=RETRIES, on_failure="error", initial_delay=RETRY_DELAY
        ),
    ]
