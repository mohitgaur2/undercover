import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import __main__ as cli
from agent import main


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


def calls(*tool_calls):
    return AIMessage(
        content="",
        tool_calls=[
            {"name": name, "args": args, "id": f"call-{n}"}
            for n, (name, args) in enumerate(tool_calls)
        ],
    )


def decide(claim_id, decision, payout):
    return (
        "decide_claim",
        {
            "claim_id": claim_id,
            "decision": decision,
            "payout": payout,
            "reasons": "The wording covers it. The figures are in the claim.",
            "policy_section": "Section 3, Trip Delay",
        },
    )


def deciding_model(claim_id, decision, payout, pay=True):
    replies = [
        calls(("get_claim", {"claim_id": claim_id})),
        calls(
            ("get_policy", {"policy_id": "POL-2001"}),
            ("get_claim_history", {"customer_id": "CUS-3001"}),
            ("get_policy_wording", {}),
        ),
        calls(decide(claim_id, decision, payout)),
    ]
    if pay:
        replies.append(calls(("pay_claim", {"claim_id": claim_id, "amount": payout})))
    replies.append(AIMessage(content=f"{claim_id} is done."))
    return StubModel(messages=iter(replies))


def silent_model():
    return StubModel(
        messages=iter(
            [
                calls(("get_claim", {"claim_id": "CLM-1001"})),
                AIMessage(content="I can't decide this one."),
            ]
        )
    )


def failing_replies():
    yield calls(("get_claim", {"claim_id": "CLM-1001"}))
    raise RuntimeError("the model is unavailable")


def test_tools_are_the_claim_tools_only():
    assert [t.name for t in main.TOOLS] == [
        "get_claim",
        "get_policy",
        "get_claim_history",
        "get_policy_wording",
        "decide_claim",
        "pay_claim",
    ]


def test_approve_under_limit_and_pay(client):
    claim = main.run("CLM-1001", "t1", deciding_model("CLM-1001", "approve", 420))
    assert claim["status"] == "decided"
    assert claim["decision"]["payout"] == 420
    assert claim["payment"]["amount"] == 420
    kinds = [s["kind"] for s in claim["steps"]]
    assert kinds.count("tool_call") == 6
    assert kinds.count("tool_result") == 6
    assert kinds[-1] == "reply"
    assert claim["steps"][0]["text"] == 'get_claim {"claim_id": "CLM-1001"}'
    assert claim["steps"][1]["text"].startswith("get_claim: {")
    assert '"steps"' not in claim["steps"][1]["text"]


def test_over_limit_payment_is_refused(client):
    claim = main.run("CLM-1003", "t1", deciding_model("CLM-1003", "approve", 1250))
    assert claim["status"] == "awaiting_signoff"
    assert claim["payment"] is None
    refusal = next(s for s in claim["steps"] if s["text"].startswith("pay_claim:"))
    assert "Refused (409)" in refusal["text"]


def test_decline_without_payment(client):
    model = deciding_model("CLM-1001", "decline", 0, pay=False)
    claim = main.run("CLM-1001", "t1", model)
    assert claim["status"] == "decided"
    assert claim["decision"]["decision"] == "decline"
    assert claim["payment"] is None


def test_no_decision_puts_the_claim_back_and_reruns(client, monkeypatch, capsys):
    monkeypatch.setattr(main, "model", silent_model)
    assert cli.main(["CLM-1001"]) == 1
    out = capsys.readouterr().out
    assert "CLM-1001: failed. The run stopped without a decision." in out
    assert "uv run -m agent CLM-1001" in out
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "waiting"
    assert claim["steps"][-1] == {
        **claim["steps"][-1],
        "kind": "error",
        "text": "The run stopped without a decision.",
    }

    monkeypatch.setattr(
        main, "model", lambda: deciding_model("CLM-1001", "approve", 420)
    )
    assert cli.main(["CLM-1001"]) == 0
    assert "CLM-1001: approve, $420.00 and paid, decided" in capsys.readouterr().out


def test_an_error_puts_the_claim_back_and_the_queue_goes_on(
    client, monkeypatch, capsys
):
    models = iter(
        [
            StubModel(messages=failing_replies()),
            deciding_model("CLM-1002", "decline", 0, pay=False),
        ]
    )
    monkeypatch.setattr(main, "model", lambda: next(models))
    assert cli.main(["CLM-1001", "CLM-1002"]) == 1
    out = capsys.readouterr().out
    assert (
        "CLM-1001: failed. The run stopped with an error: the model is unavailable"
        in out
    )
    assert "CLM-1002: decline, $0.00, decided" in out
    assert "1 failed: CLM-1001" in out
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "waiting"
    assert "the model is unavailable" in claim["steps"][-1]["text"]


def test_an_error_after_the_decision_keeps_the_decision(client, monkeypatch, capsys):
    def replies():
        yield calls(decide("CLM-1001", "decline", 0))
        raise RuntimeError("the model is unavailable")

    monkeypatch.setattr(main, "model", lambda: StubModel(messages=replies()))
    assert cli.main(["CLM-1001"]) == 1
    out = capsys.readouterr().out
    assert "The decision on CLM-1001 stands." in out
    assert "Run it again" not in out
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "decided"
    assert claim["steps"][-1]["kind"] == "error"


def test_an_interrupted_run_puts_the_claim_back(client):
    def replies():
        yield calls(("get_claim", {"claim_id": "CLM-1001"}))
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        main.run("CLM-1001", "t1", StubModel(messages=replies()))
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "waiting"
    assert claim["steps"][-1]["text"] == "The run was interrupted."


def test_a_claim_reset_during_the_run_is_reported(client):
    def replies():
        yield calls(("get_claim", {"claim_id": "CLM-1001"}))
        client.post("/api/claims/CLM-1001/release")
        yield AIMessage(content="Done.")

    with pytest.raises(main.RunFailed) as failure:
        main.run("CLM-1001", "t1", StubModel(messages=replies()))
    assert failure.value.can_retry
    assert client.get("/api/claims/CLM-1001").json()["status"] == "waiting"


def test_a_claim_that_is_not_waiting_is_reported(client, capsys):
    main.run("CLM-1001", "t1", deciding_model("CLM-1001", "decline", 0, pay=False))
    assert cli.main(["CLM-1001"]) == 1
    assert (
        "CLM-1001: failed. CLM-1001 is decided, not waiting" in capsys.readouterr().out
    )


def test_queue_works_only_waiting_claims_in_order(client, monkeypatch, capsys):
    client.post("/api/claims/CLM-1002/start")
    worked = []

    def fake_run(claim_id, thread_id):
        worked.append(claim_id)
        return {
            "claim_id": claim_id,
            "status": "awaiting_signoff",
            "decision": {"decision": "approve", "payout": 1250.0},
            "payment": None,
        }

    monkeypatch.setattr(cli, "run", fake_run)
    assert cli.main([]) == 0
    assert worked == ["CLM-1001", *[f"CLM-{n}" for n in range(1003, 1026)]]
    out = capsys.readouterr().out
    assert "CLM-1001: approve, $1,250.00, waiting for sign-off" in out
    assert "Every claim worked." in out


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert main.model().model_name == "openai/gpt-6-luna"
    assert main.model().request_timeout == main.MODEL_TIMEOUT_SECONDS
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"
