"""The UnderCover Agent."""

import json
import os
from typing import Any, Literal, NoReturn

import httpx
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

load_dotenv(override=True)

BACKEND_URL = "http://localhost:8000"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openai/gpt-6-luna"
MODEL_TIMEOUT_SECONDS = 120


class RunFailed(Exception):
    """The agent's run on a claim went wrong."""

    def __init__(self, reason: str, can_retry: bool) -> None:
        super().__init__(reason)
        self.can_retry = can_retry


def backend() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=30)


def call(method: str, path: str, body: dict[str, Any] | None = None) -> str:
    """Call the backend for a tool, returning a refusal as text for the model."""
    with backend() as client:
        response = client.request(method, path, json=body)
    if response.is_error:
        return f"Refused ({response.status_code}): {response.json()['detail']}"
    return response.text


@tool
def get_claim(claim_id: str) -> str:
    """Get a claim: the customer's story, the items claimed and the documents."""
    with backend() as client:
        response = client.get(f"/api/claims/{claim_id}")
    if response.is_error:
        return f"Refused ({response.status_code}): {response.json()['detail']}"
    claim = response.json()
    del claim["steps"]
    return json.dumps(claim)


@tool
def get_policy(policy_id: str) -> str:
    """Get a policy with its plan's limits, add-ons, trip dates and travelers."""
    return call("GET", f"/api/policies/{policy_id}")


@tool
def get_claim_history(customer_id: str) -> str:
    """Get a customer's earlier claims."""
    return call("GET", f"/api/customers/{customer_id}/history")


@tool
def get_policy_wording() -> str:
    """Get the policy wording that every decision follows."""
    return call("GET", "/api/policy-wording")


@tool
def decide_claim(
    claim_id: str,
    decision: Literal["approve", "decline", "refer"],
    payout: float,
    reasons: str,
    policy_section: str,
) -> str:
    """Record the decision on a claim, with the payout, reasons and policy section."""
    return call(
        "POST",
        f"/api/claims/{claim_id}/decision",
        {
            "decision": decision,
            "payout": payout,
            "reasons": reasons,
            "policy_section": policy_section,
        },
    )


@tool
def pay_claim(claim_id: str, amount: float) -> str:
    """Pay an approved claim its payout."""
    return call("POST", f"/api/claims/{claim_id}/payment", {"amount": amount})


TOOLS = [
    get_claim,
    get_policy,
    get_claim_history,
    get_policy_wording,
    decide_claim,
    pay_claim,
]


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or GPT-6 Luna by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
        timeout=MODEL_TIMEOUT_SECONDS,
    )


def steps_of(message: BaseMessage) -> list[dict[str, str]]:
    """Turn one message from the agent into the steps the dashboard shows."""
    if isinstance(message, ToolMessage):
        return [{"kind": "tool_result", "text": f"{message.name}: {message.text}"}]
    steps = []
    if isinstance(message, AIMessage):
        steps = [
            {"kind": "tool_call", "text": f"{c['name']} {json.dumps(c['args'])}"}
            for c in message.tool_calls
        ]
    if message.text:
        steps.append({"kind": "reply", "text": message.text})
    return steps


def record(client: httpx.Client, claim_id: str, update: dict[str, Any]) -> None:
    """Post the steps in one streamed update from the agent to the backend."""
    for node in update.values():
        for message in node["messages"]:
            for step in steps_of(message):
                client.post(
                    f"/api/claims/{claim_id}/steps", json=step
                ).raise_for_status()


def stop(client: httpx.Client, claim_id: str, reason: str) -> bool:
    """Record why a run went wrong, and put a claim with no decision back to waiting.

    Returns whether the claim can be run again.
    """
    client.post(
        f"/api/claims/{claim_id}/steps", json={"kind": "error", "text": reason}
    ).raise_for_status()
    status = client.get(f"/api/claims/{claim_id}").json()["status"]
    if status != "in_progress":
        return False
    client.post(f"/api/claims/{claim_id}/release").raise_for_status()
    return True


def fail(client: httpx.Client, claim_id: str, reason: str) -> NoReturn:
    """Stop the run on a claim and raise RunFailed."""
    if stop(client, claim_id, reason):
        raise RunFailed(reason, can_retry=True)
    raise RunFailed(f"{reason} The decision on {claim_id} stands.", can_retry=False)


def run(
    claim_id: str, thread_id: str, llm: BaseChatModel | None = None
) -> dict[str, Any]:
    """Run the agent on one waiting claim and return the claim as it ends."""
    with backend() as client:
        instructions = client.get("/api/agent/instructions").json()["instructions"]
        started = client.post(f"/api/claims/{claim_id}/start")
        if started.is_error:
            raise RunFailed(started.json()["detail"], can_retry=False)
        agent = create_agent(llm or model(), tools=TOOLS, system_prompt=instructions)
        try:
            for update in agent.stream(
                {"messages": [{"role": "user", "content": f"Work claim {claim_id}."}]},
                config={"configurable": {"thread_id": thread_id}},
                stream_mode="updates",
            ):
                record(client, claim_id, update)
        except KeyboardInterrupt:
            stop(client, claim_id, "The run was interrupted.")
            raise
        except Exception as error:
            fail(client, claim_id, f"The run stopped with an error: {error}")
        claim = client.get(f"/api/claims/{claim_id}").json()
        if claim["status"] == "in_progress":
            fail(client, claim_id, "The run stopped without a decision.")
    return claim
