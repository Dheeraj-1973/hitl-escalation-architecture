"""API, persistence, human review and export tests (run against the real app)."""
import csv
import io
import json

import pytest

from app import database
from app.models import Evaluation, Review
from tests.helpers import all_operations, critical_payload


def post_eval(client, payload, status=201):
    r = client.post("/api/evaluations", json=payload)
    assert r.status_code == status, r.text
    return r.json()


# ------------------------------------------------------------------ basics

def test_health_and_meta(client):
    h = client.get("/api/health").json()
    assert h["status"] == "ok"
    assert h["title"] == "Human-in-the-Loop Escalation Architecture for NLU Deployments"
    assert h["database"] in ("postgresql", "sqlite")
    domains = client.get("/api/domains").json()
    assert [d["id"] for d in domains] == ["travel", "food", "ecommerce", "appointments"]
    assert client.get("/api/domains/food").json()["name"] == "Pizza & Food Ordering"
    assert client.get("/api/domains/banking").status_code == 404
    p = client.get("/api/policy").json()
    assert p["threshold"] == 0.80 and p["default_threshold"] == 0.80


def test_dashboard_is_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "HITL Escalation" in r.text


def test_interpret_endpoint_labels_simulated_confidence(client):
    r = client.post("/api/interpret", json={"domain": "travel", "text": "Change booking ABC123 to November 20."})
    assert r.status_code == 200
    data = r.json()
    assert data["intent"] == "change_booking"
    assert data["confidence_source"] == "simulated"
    assert "SIMULATED" in data["disclaimer"]
    ref = next(e for e in data["entities"] if e["name"] == "booking_reference")
    assert ref["value"] == "ABC123" and ref["confidence"] == 0.90


# ------------------------------------------------------------------ evaluation per domain/operation

@pytest.mark.parametrize("domain_id,op_id", all_operations())
def test_each_operation_proceed_and_escalate_via_api(client, domain_id, op_id):
    ok = post_eval(client, critical_payload(domain_id, op_id))
    assert ok["decision"] == "PROCEED" and ok["review_status"] == "not_required"
    assert ok["final_outcome"] == "AUTO_PROCEEDED"
    low = post_eval(client, critical_payload(domain_id, op_id, conf=0.4))
    assert low["decision"] == "ESCALATE" and low["review_status"] == "pending"
    assert "LOW_ENTITY_CONFIDENCE" in low["reason_codes"]


def test_missing_entity_via_api(client):
    p = critical_payload("appointments", "cancel_appointment")
    p["entities"] = [{"name": "appointment_reference", "value": None, "confidence": None}]
    ev = post_eval(client, p)
    assert ev["decision"] == "ESCALATE" and ev["reason_codes"] == ["MISSING_CRITICAL_ENTITY"]


def test_threshold_boundary_via_api(client):
    at = post_eval(client, critical_payload("travel", "change_booking", conf=0.80, intent_conf=0.80))
    assert at["decision"] == "PROCEED"
    below = post_eval(client, critical_payload("travel", "change_booking", conf=0.80, intent_conf=0.79))
    assert below["decision"] == "ESCALATE" and below["reason_codes"] == ["INTENT_LOW_CONFIDENCE"]


# ------------------------------------------------------------------ validation and errors

@pytest.mark.parametrize("mutate,status,fragment", [
    (lambda p: p.update(text="   "), 422, "must not be empty"),
    (lambda p: p.update(text=""), 422, "must not be empty"),
    (lambda p: p.update(intent_confidence=1.5), 422, "intent_confidence"),
    (lambda p: p.update(intent_confidence=-0.1), 422, "intent_confidence"),
    (lambda p: p["entities"][0].update(confidence=2), 422, "confidence"),
    (lambda p: p.pop("intent"), 422, "intent"),
    (lambda p: p.update(domain="banking"), 404, "Unknown domain"),
    (lambda p: p["entities"].append({"name": "pizza_type", "value": "x", "confidence": 0.9}), 422, "does not belong"),
    (lambda p: p["entities"].append(dict(p["entities"][0])), 422, "more than once"),
    (lambda p: p.update(confidence_source="model"), 422, "confidence_source"),
])
def test_malformed_requests_are_rejected(client, mutate, status, fragment):
    p = critical_payload("travel", "change_booking")
    mutate(p)
    r = client.post("/api/evaluations", json=p)
    assert r.status_code == status, r.text
    assert fragment in r.json()["detail"]


def test_invalid_json_and_unknown_records(client):
    r = client.post("/api/evaluations", content="not json", headers={"Content-Type": "application/json"})
    assert r.status_code == 422
    assert client.get("/api/evaluations/99999").status_code == 404
    assert client.get("/api/evaluations?decision=MAYBE").status_code == 422
    assert client.post("/api/scenarios/NOPE/run").status_code == 404
    assert client.delete("/api/evaluations").status_code == 400
    assert client.put("/api/policy", json={"threshold": 1.2}).status_code == 422


def test_unsupported_intent_is_stored_as_escalation(client):
    p = critical_payload("travel", "change_booking")
    p["intent"] = "order_pizza"
    ev = post_eval(client, p)
    assert ev["decision"] == "ESCALATE" and ev["reason_codes"] == ["INTENT_UNSUPPORTED"]


# ------------------------------------------------------------------ persistence and history

def test_evaluation_is_persisted_with_all_fields(client):
    p = critical_payload("food", "cancel_order", text="Cancel order PZ4821.")
    p["confidence_source"] = "user-provided"
    ev = post_eval(client, p)
    with database.SessionLocal() as db:
        row = db.get(Evaluation, ev["id"])
        assert row.domain == "food" and row.operation == "cancel_order"
        assert row.request_text == "Cancel order PZ4821."
        assert row.decision == "PROCEED" and row.threshold == 0.80
        assert row.entities[0]["name"] == "order_reference" and row.entities[0]["confidence"] == 0.95
        assert row.confidence_source == "user-provided"
        assert row.created_at is not None and row.explanation


def test_history_filters_and_pagination(client):
    for _ in range(3):
        post_eval(client, critical_payload("travel", "cancel_ticket", text="cancel ABC123"))
    post_eval(client, critical_payload("food", "cancel_order", conf=0.1, text="cancel pizza"))
    page = client.get("/api/evaluations").json()
    assert page["total"] == 4
    assert page["items"][0]["id"] > page["items"][-1]["id"]  # newest first
    assert client.get("/api/evaluations?domain=food").json()["total"] == 1
    assert client.get("/api/evaluations?decision=ESCALATE").json()["total"] == 1
    assert client.get("/api/evaluations?review_status=pending").json()["total"] == 1
    assert client.get("/api/evaluations?search=PIZZA").json()["total"] == 1
    p2 = client.get("/api/evaluations?limit=2&offset=2").json()
    assert p2["total"] == 4 and len(p2["items"]) == 2


def test_policy_change_applies_to_new_evaluations_only(client):
    first = post_eval(client, critical_payload("travel", "change_booking", conf=0.85))
    assert first["decision"] == "PROCEED"
    assert client.put("/api/policy", json={"threshold": 0.9}).json()["threshold"] == 0.9
    second = post_eval(client, critical_payload("travel", "change_booking", conf=0.85, intent_conf=0.95))
    assert second["decision"] == "ESCALATE" and second["threshold"] == 0.9
    assert client.get(f"/api/evaluations/{first['id']}").json()["threshold"] == 0.80


# ------------------------------------------------------------------ human review

def test_review_approve_with_correction_resumes_workflow(client):
    ev = client.post("/api/scenarios/TRV-03/run").json()
    assert ev["decision"] == "ESCALATE"
    queue = client.get("/api/reviews/queue").json()
    assert [e["id"] for e in queue["items"]] == [ev["id"]]
    r = client.post(f"/api/evaluations/{ev['id']}/review", json={
        "reviewer": "Agent A", "resolution": "approve", "notes": "Confirmed by phone",
        "corrected_entities": {"booking_reference": "abc124"},
    })
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["review_status"] == "resolved" and out["final_outcome"] == "RESUMED_AFTER_REVIEW"
    assert out["review"]["corrected_entities"]["booking_reference"] == "ABC124"
    assert out["review"]["changed_entities"] == ["booking_reference"]
    assert out["review"]["reviewer"] == "Agent A"
    assert all(c["passed"] for c in out["review"]["revalidation_checks"])
    assert out["decision"] == "ESCALATE"  # original decision is preserved
    assert client.get("/api/reviews/queue").json()["total"] == 0
    with database.SessionLocal() as db:
        assert db.query(Review).filter_by(evaluation_id=ev["id"]).one().resolution == "approve"


def test_review_fills_missing_information(client):
    ev = client.post("/api/scenarios/TRV-04/run").json()
    bad = client.post(f"/api/evaluations/{ev['id']}/review",
                      json={"reviewer": "Agent A", "resolution": "approve", "corrected_entities": {"booking_reference": "XYZ789"}})
    assert bad.status_code == 422 and "Passenger name" in bad.json()["detail"]
    malformed = client.post(f"/api/evaluations/{ev['id']}/review", json={
        "reviewer": "Agent A", "resolution": "approve",
        "corrected_entities": {"booking_reference": "XY", "passenger_name": "Priya Sharma"}})
    assert malformed.status_code == 422
    good = client.post(f"/api/evaluations/{ev['id']}/review", json={
        "reviewer": "Agent A", "resolution": "approve",
        "corrected_entities": {"booking_reference": "XYZ789", "passenger_name": "Priya Sharma"}})
    assert good.status_code == 200 and good.json()["final_outcome"] == "RESUMED_AFTER_REVIEW"


def test_review_safety_rule_is_acknowledged(client):
    ev = client.post("/api/scenarios/FOOD-04/run").json()
    assert ev["reason_codes"] == ["SAFETY_RULE"]
    r = client.post(f"/api/evaluations/{ev['id']}/review", json={"reviewer": "Manager", "resolution": "approve"})
    assert r.status_code == 200
    assert "acknowledged" in r.json()["review"]["notes"]


def test_review_reject_and_conflicts(client):
    ev = client.post("/api/scenarios/TRV-06/run").json()
    r = client.post(f"/api/evaluations/{ev['id']}/review", json={"reviewer": "Agent B", "resolution": "reject", "notes": "Unclear"})
    assert r.json()["final_outcome"] == "REJECTED_BY_REVIEWER"
    again = client.post(f"/api/evaluations/{ev['id']}/review", json={"reviewer": "Agent B", "resolution": "approve"})
    assert again.status_code == 409
    proceeded = post_eval(client, critical_payload("food", "cancel_order"))
    assert client.post(f"/api/evaluations/{proceeded['id']}/review",
                       json={"reviewer": "x", "resolution": "approve"}).status_code == 409
    assert client.post("/api/evaluations/99999/review", json={"reviewer": "x", "resolution": "reject"}).status_code == 404


def test_review_validation(client):
    ev = client.post("/api/scenarios/APPT-03/run").json()
    url = f"/api/evaluations/{ev['id']}/review"
    assert client.post(url, json={"reviewer": "  ", "resolution": "approve"}).status_code == 422
    assert client.post(url, json={"reviewer": "A", "resolution": "maybe"}).status_code == 422
    assert client.post(url, json={"reviewer": "A", "resolution": "approve", "corrected_intent": "fly"}).status_code == 422
    assert client.post(url, json={"reviewer": "A", "resolution": "approve",
                                  "corrected_entities": {"pizza_type": "x"}}).status_code == 422


# ------------------------------------------------------------------ scenarios, stats, export

def test_run_all_scenarios_match_documentation(client):
    res = client.post("/api/scenarios/run-all").json()
    assert res["count"] == 23 and res["matching_expected"] == 23
    stats = client.get("/api/stats").json()
    assert stats["total"] == 23 and stats["proceed"] + stats["escalate"] == 23
    assert stats["labeled"]["records"] == 23
    assert stats["labeled"]["unsafe_automation"] == 2  # TRV-08 and SHOP-05 by design
    assert stats["scenario_agreement"] == {"records": 23, "matching_expected": 23}
    sweep = client.get("/api/research/threshold-sweep").json()
    pts = {p["threshold"]: p for p in sweep["points"]}
    assert pts[0.8]["automated_coverage"] == stats["automated_coverage"]
    assert pts[0.5]["automated_coverage"] >= pts[0.95]["automated_coverage"]


def test_export_csv_and_json(client):
    client.post("/api/scenarios/TRV-01/run")
    ev = client.post("/api/scenarios/SHOP-02/run").json()
    client.post(f"/api/evaluations/{ev['id']}/review", json={
        "reviewer": "Agent C", "resolution": "approve", "corrected_entities": {"order_reference": "ORD132"}})

    r = client.get("/api/export?format=csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(r.text)))
    assert len(rows) == 2
    assert rows[0]["scenario_id"] == "TRV-01" and rows[0]["decision"] == "PROCEED"
    assert rows[1]["reviewer"] == "Agent C" and rows[1]["changed_entities"] == "order_reference"
    assert rows[1]["reason_codes"] == "LOW_ENTITY_CONFIDENCE"
    assert json.loads(rows[1]["entities_json"])[0]["confidence"] == 0.62

    j = client.get("/api/export?format=json&domain=ecommerce").json()
    assert j["count"] == 1 and j["records"][0]["review"]["reviewer"] == "Agent C"
    assert j["records"][0]["labels"]["prediction_correct"] is False
    assert client.get("/api/export?format=xml").status_code == 422
    assert client.get("/api/export?domain=banking").status_code == 404


def test_delete_all_records(client):
    client.post("/api/scenarios/run-all?domain=food")
    assert client.delete("/api/evaluations?confirm=true").json()["deleted"] == 5
    assert client.get("/api/evaluations").json()["total"] == 0
