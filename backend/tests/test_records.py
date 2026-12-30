import json

from backend import db

# Fields only the handlers' decisions in data/evals/ carry, per data/README.md
EVAL_FIELDS = {"calculation", "difficulty", "failure_class", "tone", "tiny", "needs"}


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_seed_counts(tmp_path):
    path = tmp_path / "seeded.db"
    db.seed(path)
    conn = db.sqlite3.connect(path)
    counts = {
        table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]  # noqa: S608
        for table in ("claims", "policies", "customers", "handlers")
    }
    conn.close()
    assert counts == {"claims": 25, "policies": 50, "customers": 49, "handlers": 3}


def test_seed_replaces_existing_database(tmp_path):
    path = tmp_path / "seeded.db"
    db.seed(path)
    db.seed(path)
    assert path.exists()


def test_list_claims_in_queue_order(client):
    claims = client.get("/api/claims").json()
    assert [c["claim_id"] for c in claims] == [f"CLM-{n}" for n in range(1001, 1026)]
    assert {c["status"] for c in claims} == {"waiting"}
    assert claims[0] == {
        "claim_id": "CLM-1001",
        "customer_name": "Maya Patel",
        "claim_type": "trip_delay",
        "submitted_on": "2026-06-24",
        "amount_claimed": 420.0,
        "status": "waiting",
        "decision": None,
        "payout": None,
    }


def test_get_claim(client):
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["customer_name"] == "Maya Patel"
    assert claim["status"] == "waiting"
    assert len(claim["items"]) == 3
    assert len(claim["documents"]) == 4
    assert claim["decision"] is None
    assert claim["payment"] is None
    assert claim["steps"] == []


def test_unknown_ids_are_404(client):
    assert client.get("/api/claims/CLM-9999").status_code == 404
    assert client.get("/api/policies/POL-9999").status_code == 404
    assert client.get("/api/customers/CUS-9999/history").status_code == 404


def test_get_policy_with_plan(client):
    policy = client.get("/api/policies/POL-2001").json()
    assert policy["plan"] == "premium"
    assert policy["plan_details"]["trip_delay_max"] == 800
    assert policy["plan_details"]["deductible"] == 50
    assert policy["add_on_details"] == []
    assert policy["deductible_applies_to"] == ["baggage", "emergency_medical"]


def test_claim_history_has_no_contact_details(client):
    history = client.get("/api/customers/CUS-3001/history").json()
    assert [c["claim_id"] for c in history["previous_claims"]] == ["CLM-0412"]
    assert not {"email", "phone", "address", "date_of_birth"} & history.keys()


def test_policy_wording(client):
    wording = client.get("/api/policy-wording").json()
    assert wording["version"] == "2026.1"
    assert wording["text"].startswith("# UnderCover Travel Insurance: Policy Wording")


def test_list_handlers(client):
    handlers = client.get("/api/handlers").json()
    assert [h["name"] for h in handlers] == [
        "Dana Whitfield",
        "Marcus Oyelaran",
        "Priya Raman",
    ]
    assert all(h["can_approve_over_limit"] is True for h in handlers)


def test_nothing_reads_the_evaluation_set(client, monkeypatch):
    read = []
    original = db.load_json

    def recording_load_json(name):
        read.append(name)
        return original(name)

    monkeypatch.setattr(db, "load_json", recording_load_json)
    db.company.cache_clear()
    db.plans.cache_clear()
    db.policy_wording.cache_clear()
    responses = [
        client.get(path).json()
        for path in (
            "/api/claims",
            "/api/claims/CLM-1001",
            "/api/policies/POL-2001",
            "/api/customers/CUS-3001/history",
            "/api/policy-wording",
            "/api/handlers",
        )
    ]
    assert read
    assert not any("evals" in name for name in read)
    text = json.dumps(responses)
    assert not any(f'"{field}"' in text for field in EVAL_FIELDS)
