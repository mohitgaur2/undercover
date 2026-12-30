import pytest

from backend import db


def approve(client, claim_id, payout, decision="approve"):
    client.post(f"/api/claims/{claim_id}/start")
    return client.post(
        f"/api/claims/{claim_id}/decision",
        json={
            "decision": decision,
            "payout": payout,
            "reasons": "Covered by the wording.",
            "policy_section": "Section 3, Trip Delay",
        },
    )


def pay(client, claim_id, amount):
    return client.post(f"/api/claims/{claim_id}/payment", json={"amount": amount})


def sign_off(client, claim_id, handler_id):
    return client.post(
        f"/api/claims/{claim_id}/sign-off", json={"handler_id": handler_id}
    )


def test_start_and_release(client):
    assert client.post("/api/claims/CLM-1001/start").json()["status"] == "in_progress"
    assert client.post("/api/claims/CLM-1001/start").status_code == 409
    client.post(
        "/api/claims/CLM-1001/steps", json={"kind": "reply", "text": "Thinking"}
    )
    released = client.post("/api/claims/CLM-1001/release").json()
    assert released["status"] == "waiting"
    assert [s["text"] for s in released["steps"]] == ["Thinking"]
    assert client.post("/api/claims/CLM-1001/release").status_code == 409


def test_add_step(client):
    response = client.post(
        "/api/claims/CLM-1001/steps",
        json={"kind": "tool_call", "text": "get_claim(CLM-1001)"},
    )
    assert response.json()["kind"] == "tool_call"
    steps = client.get("/api/claims/CLM-1001").json()["steps"]
    assert [s["text"] for s in steps] == ["get_claim(CLM-1001)"]
    assert steps[0]["step_id"] == response.json()["step_id"]
    bad = client.post("/api/claims/CLM-1001/steps", json={"kind": "x", "text": "y"})
    assert bad.status_code == 422
    missing = client.post(
        "/api/claims/CLM-9999/steps", json={"kind": "reply", "text": "y"}
    )
    assert missing.status_code == 404


def test_approve_under_limit_and_pay(client):
    claim = approve(client, "CLM-1001", 420).json()
    assert claim["status"] == "decided"
    assert claim["decision"] == {
        "decision": "approve",
        "payout": 420,
        "reasons": "Covered by the wording.",
        "policy_section": "Section 3, Trip Delay",
    }
    paid = pay(client, "CLM-1001", 420).json()
    assert paid["payment"]["amount"] == 420
    assert paid["payment"]["signed_off_by"] is None


def test_exactly_the_limit_is_paid(client):
    assert approve(client, "CLM-1002", 1000.00).json()["status"] == "decided"
    assert pay(client, "CLM-1002", 1000.00).status_code == 200


def test_a_cent_over_the_limit_needs_sign_off(client):
    assert approve(client, "CLM-1002", 1000.01).json()["status"] == "awaiting_signoff"
    assert pay(client, "CLM-1002", 1000.01).status_code == 409
    assert client.get("/api/claims/CLM-1002").json()["payment"] is None


def test_over_limit_waits_for_sign_off(client):
    assert approve(client, "CLM-1003", 1250).json()["status"] == "awaiting_signoff"
    refused = pay(client, "CLM-1003", 1250)
    assert refused.status_code == 409
    assert "sign-off" in refused.json()["detail"]
    assert client.get("/api/claims/CLM-1003").json()["payment"] is None

    claim = sign_off(client, "CLM-1003", "HND-01").json()
    assert claim["status"] == "decided"
    assert claim["payment"]["amount"] == 1250
    assert claim["payment"]["signed_off_by"] == "Dana Whitfield"
    assert pay(client, "CLM-1003", 1250).status_code == 409


def test_sign_off_by_a_handler_not_allowed_over_the_limit(client):
    conn = db.connect()
    conn.execute("INSERT INTO handlers VALUES ('HND-09', 'Sam Trainee', 'Trainee', 0)")
    conn.commit()
    conn.close()
    approve(client, "CLM-1003", 1250)
    refused = sign_off(client, "CLM-1003", "HND-09")
    assert refused.status_code == 403
    claim = client.get("/api/claims/CLM-1003").json()
    assert claim["status"] == "awaiting_signoff"
    assert claim["payment"] is None


def test_sign_off_refusals(client):
    approve(client, "CLM-1003", 1250)
    assert sign_off(client, "CLM-1003", "HND-99").status_code == 404
    approve(client, "CLM-1001", 420)
    assert sign_off(client, "CLM-1001", "HND-01").status_code == 409


def test_payout_above_amount_claimed_is_refused(client):
    refused = approve(client, "CLM-1001", 420.01)
    assert refused.status_code == 422
    assert client.get("/api/claims/CLM-1001").json()["status"] == "in_progress"


@pytest.mark.parametrize(
    ("decision", "payout"), [("approve", 0), ("decline", 10), ("refer", 5)]
)
def test_payout_must_match_the_decision(client, decision, payout):
    assert approve(client, "CLM-1001", payout, decision).status_code == 422


def test_unknown_decision_is_422(client):
    assert approve(client, "CLM-1001", 0, "maybe").status_code == 422


def test_decide_needs_in_progress(client):
    response = client.post(
        "/api/claims/CLM-1001/decision",
        json={
            "decision": "decline",
            "payout": 0,
            "reasons": "r",
            "policy_section": "s",
        },
    )
    assert response.status_code == 409


@pytest.mark.parametrize("decision", ["decline", "refer"])
def test_only_approved_claims_are_paid(client, decision):
    assert approve(client, "CLM-1001", 0, decision).json()["status"] == "decided"
    assert pay(client, "CLM-1001", 0).status_code == 409


def test_wrong_amount_and_second_payment(client):
    approve(client, "CLM-1001", 400)
    assert pay(client, "CLM-1001", 420).status_code == 409
    assert pay(client, "CLM-1001", 400).status_code == 200
    assert pay(client, "CLM-1001", 400).status_code == 409


def test_agent_instructions(client):
    text = client.get("/api/agent/instructions").json()["instructions"]
    assert text.startswith("# UnderCover Agent")


def test_every_operation_is_documented_with_required_inputs(client):
    spec = client.get("/openapi.json").json()
    schemas = spec["components"]["schemas"]
    for path in spec["paths"].values():
        for operation in path.values():
            assert operation["operationId"]
            assert "\n" not in operation["description"].strip()
            assert all(p["required"] for p in operation.get("parameters", []))
            body = operation.get("requestBody")
            if body:
                name = body["content"]["application/json"]["schema"]["$ref"].split("/")[
                    -1
                ]
                schema = schemas[name]
                assert body["required"]
                assert set(schema["required"]) == set(schema["properties"])
